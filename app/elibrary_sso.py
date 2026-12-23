"""Verify one-time e-library member tickets and open a reader session."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import threading
import time
from collections import defaultdict
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import ROLE_ADMIN, ROLE_USER, apply_role, normalize_role
from app.config import load_config
from app.database.models import ElibrarySsoTicket, User
from app.utils.time import utc_now

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ELIBRARY_ACCOUNT_PREFIX = "elibrary:"
MIN_SSO_SECRET_LENGTH = 32
MAX_TICKET_AGE_SECONDS = 60
_SSO_ATTEMPT_LIMIT = 20
_SSO_ATTEMPT_WINDOW = 300
_sso_attempts: dict[str, list[float]] = defaultdict(list)
_sso_attempt_lock = threading.Lock()


class ElibrarySsoError(ValueError):
    """Ticket could not be accepted."""


def elibrary_sso_secret() -> str:
    secret = (load_config().env.elibrary_sso_secret or "").strip()
    if len(secret) < MIN_SSO_SECRET_LENGTH:
        return ""
    return secret


def _signatures_match(expected: bytes, given: bytes) -> bool:
    if len(expected) != len(given):
        return False
    return hmac.compare_digest(expected, given)


def origin_is_elibrary(origin: str = "") -> bool:
    """Browser form posts must name an allowed e-library origin."""
    offered = (origin or "").strip().rstrip("/")
    if not offered or offered == "null":
        return False
    return request_came_from_elibrary(offered, "")


def request_came_from_elibrary(origin: str = "", referer: str = "") -> bool:
    """SSO may start only from an allowed e-library page."""
    from app.security.headers import allowed_frame_origins

    allowed = set(allowed_frame_origins(load_config().env.elibrary_frame_origins))
    offered = (origin or "").strip().rstrip("/")
    if offered:
        return offered in allowed
    raw = (referer or "").strip()
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    return f"{parsed.scheme}://{parsed.netloc}" in allowed


def reset_sso_attempts() -> None:
    with _sso_attempt_lock:
        _sso_attempts.clear()


def sso_attempt_allowed(client_ip: str) -> bool:
    now = time.time()
    key = (client_ip or "unknown").strip() or "unknown"
    with _sso_attempt_lock:
        recent = [stamp for stamp in _sso_attempts[key] if now - stamp < _SSO_ATTEMPT_WINDOW]
        if len(recent) >= _SSO_ATTEMPT_LIMIT:
            _sso_attempts[key] = recent
            return False
        recent.append(now)
        _sso_attempts[key] = recent
        return True


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def verify_elibrary_ticket(ticket: str) -> dict[str, Any]:
    secret = elibrary_sso_secret()
    if not secret:
        raise ElibrarySsoError("Library sign-in is not configured.")
    raw = (ticket or "").strip()
    parts = raw.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ElibrarySsoError("This library sign-in link is not valid.")
    body, signature = parts
    expected = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    try:
        given = _b64decode(signature)
    except (ValueError, OSError) as exc:
        raise ElibrarySsoError("This library sign-in link is not valid.") from exc
    if not _signatures_match(expected, given):
        raise ElibrarySsoError("This library sign-in link is not valid.")
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ElibrarySsoError("This library sign-in link is not valid.") from exc
    if not isinstance(payload, dict):
        raise ElibrarySsoError("This library sign-in link is not valid.")

    now = int(time.time())
    max_age = min(MAX_TICKET_AGE_SECONDS, max(1, int(load_config().env.elibrary_sso_max_age or 60)))
    try:
        issued = int(payload.get("iat"))
        expires = int(payload.get("exp"))
    except (TypeError, ValueError) as exc:
        raise ElibrarySsoError("This library sign-in link is not valid.") from exc

    email = str(payload.get("email") or "").strip().lower()
    jti = str(payload.get("jti") or "").strip()
    subject = str(payload.get("sub") or "").strip()
    if (
        payload.get("iss") != "msa-elibrary"
        or payload.get("aud") != "cyber-scholar"
        or payload.get("role") != "member"
        or not subject
        or not EMAIL_RE.match(email)
        or not jti
        or len(jti) > 64
        or issued > now + 30
        or expires <= now
        or expires <= issued
        or expires - issued > max_age
    ):
        raise ElibrarySsoError("This library sign-in link has expired or is not valid.")

    return {
        "sub": subject,
        "email": email,
        "name": str(payload.get("name") or email).strip()[:255],
        "jti": jti,
        "exp": expires,
    }


def consume_elibrary_ticket(session: Session, ticket: dict[str, Any]) -> None:
    session.execute(delete(ElibrarySsoTicket).where(ElibrarySsoTicket.expires_at < utc_now()))
    expires_at = utc_now() + timedelta(seconds=max(15, int(ticket["exp"]) - int(time.time()) + 30))
    session.add(ElibrarySsoTicket(jti=ticket["jti"], expires_at=expires_at))
    try:
        session.flush()
    except IntegrityError as exc:
        raise ElibrarySsoError("This library sign-in link was already used.") from exc


def upsert_elibrary_reader(session: Session, *, email: str, name: str) -> User:
    """Create or reuse a reader. Never grant or open an administrator account."""
    email = (email or "").strip().lower()
    row = session.scalar(select(User).where(func.lower(User.email) == email))
    if row is not None and normalize_role(getattr(row, "role", None), admin=bool(row.is_admin)) == ROLE_ADMIN:
        raise ElibrarySsoError("This library account cannot open a Cyber Scholar administrator session.")
    if row is not None and not str(row.google_id or "").startswith(ELIBRARY_ACCOUNT_PREFIX):
        raise ElibrarySsoError("This email already has a Cyber Scholar account. Sign in with that account instead.")
    if row is None:
        digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:40]
        row = User(
            google_id=f"elibrary:{digest}",
            email=email,
            name=name or email,
            is_admin=False,
            role=ROLE_USER,
        )
        session.add(row)
    else:
        if name and not (row.name or "").strip():
            row.name = name
        apply_role(row, ROLE_USER)
    row.last_login_at = utc_now()
    session.flush()
    return row
