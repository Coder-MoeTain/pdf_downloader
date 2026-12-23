import base64
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import create_local_user
from app.database.connection import session_scope
from app.database.models import User
from app.web import app
from tests.conftest import TEST_ADMIN_EMAIL, patch_web

SECRET = "pytest-elibrary-sso-secret-32bytes"
ELIBRARY_ORIGIN = "http://127.0.0.1:3000"


def _ticket(**overrides):
    now = int(time.time())
    payload = {
        "iss": "msa-elibrary",
        "aud": "cyber-scholar",
        "sub": "12",
        "email": "member@example.com",
        "name": "Member",
        "role": "member",
        "iat": now,
        "exp": now + 60,
        "jti": "ticket-one",
    }
    payload.update(overrides)
    body = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    signature = hmac.new(SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    sig = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return f"{body}.{sig}"


def _client(monkeypatch, *, secret: str | None = SECRET):
    if secret is None:
        monkeypatch.delenv("ELIBRARY_SSO_SECRET", raising=False)
        monkeypatch.setenv("ELIBRARY_SSO_SECRET", "")
    else:
        monkeypatch.setenv("ELIBRARY_SSO_SECRET", secret)
    monkeypatch.setenv("ELIBRARY_SSO_MAX_AGE", "60")
    from app.config import load_config

    load_config.cache_clear()
    patch_web(monkeypatch, "auth_required", lambda: True)
    patch_web(monkeypatch, "setup_required", lambda: False)
    from app.elibrary_sso import reset_sso_attempts

    reset_sso_attempts()
    client = TestClient(app, follow_redirects=False)
    client.headers["Origin"] = ELIBRARY_ORIGIN
    return client


def _post(client, ticket: str):
    return client.post("/auth/elibrary-sso", data={"ticket": ticket})


def test_elibrary_sso_opens_reader_session(tmp_db, monkeypatch):
    client = _client(monkeypatch)
    response = _post(client, _ticket())
    assert response.status_code == 302
    assert response.headers["location"] == "/"
    home = client.get("/")
    assert home.status_code == 200
    with session_scope() as session:
        row = session.scalar(select(User).where(User.email == "member@example.com"))
        assert row is not None
        assert row.role == "user"
        assert row.is_admin is False
        assert row.name == "Member"


def test_elibrary_sso_reuses_existing_reader(tmp_db, monkeypatch):
    client = _client(monkeypatch)
    first = _post(client, _ticket(jti="ticket-existing"))
    assert first.status_code == 302
    assert first.headers["location"] == "/"
    second = _post(client, _ticket(jti="ticket-existing-again"))
    assert second.status_code == 302
    assert second.headers["location"] == "/"
    with session_scope() as session:
        rows = list(session.scalars(select(User).where(User.email == "member@example.com")))
        assert len(rows) == 1
        assert rows[0].role == "user"
        assert rows[0].is_admin is False
        assert str(rows[0].google_id).startswith("elibrary:")


def test_elibrary_sso_does_not_take_over_existing_account(tmp_db, monkeypatch):
    with session_scope() as session:
        create_local_user(
            session,
            email="member@example.com",
            password="ReaderPass1!",
            name="Existing Reader",
            role="user",
        )
    client = _client(monkeypatch)
    response = _post(client, _ticket(jti="ticket-takeover"))
    assert response.status_code == 302
    assert "/login" in response.headers["location"]
    home = client.get("/")
    assert home.status_code == 302


def test_elibrary_sso_rejects_replay_and_admin_email(tmp_db, monkeypatch):
    client = _client(monkeypatch)
    ticket = _ticket(jti="ticket-replay")
    first = _post(client, ticket)
    assert first.status_code == 302
    assert first.headers["location"] == "/"
    replay = _post(client, ticket)
    assert replay.status_code == 302
    assert "/login" in replay.headers["location"]

    denied = _post(client, _ticket(email=TEST_ADMIN_EMAIL, jti="ticket-admin"))
    assert denied.status_code == 302
    assert "/login" in denied.headers["location"]
    home = client.get("/")
    assert home.status_code == 200
    settings = client.get("/settings", follow_redirects=False)
    assert settings.status_code == 302


def test_elibrary_sso_does_not_promote_google_admin_email(tmp_db, monkeypatch):
    monkeypatch.setenv("GOOGLE_ADMIN_EMAILS", "member@example.com")
    client = _client(monkeypatch)
    response = _post(client, _ticket(jti="ticket-gmail-admin"))
    assert response.status_code == 302
    assert response.headers["location"] == "/"
    with session_scope() as session:
        row = session.scalar(select(User).where(User.email == "member@example.com"))
        assert row is not None
        assert row.role == "user"
        assert row.is_admin is False
    settings = client.get("/settings", follow_redirects=False)
    assert settings.status_code == 302


def test_elibrary_sso_rejects_expired_forged_and_missing_ticket(tmp_db, monkeypatch):
    client = _client(monkeypatch)
    now = int(time.time())
    expired = _post(client, _ticket(iat=now - 120, exp=now - 60, jti="ticket-expired"))
    assert expired.status_code == 302
    assert "/login" in expired.headers["location"]

    too_long = _post(client, _ticket(iat=now, exp=now + 180, jti="ticket-long"))
    assert too_long.status_code == 302
    assert "/login" in too_long.headers["location"]

    forged = _ticket(jti="ticket-forged")
    body, _sig = forged.split(".", 1)
    bad = _post(client, f"{body}.aaaa")
    assert bad.status_code == 302
    assert "/login" in bad.headers["location"]

    missing = _post(client, "")
    assert missing.status_code == 302
    assert "/login" in missing.headers["location"]

    home = client.get("/")
    assert home.status_code == 302
    assert "/login" in home.headers["location"]


def test_elibrary_sso_rejects_query_ticket_and_foreign_origin(tmp_db, monkeypatch):
    client = _client(monkeypatch)
    leaked = client.get("/auth/elibrary-sso", params={"ticket": _ticket(jti="ticket-query")})
    assert leaked.status_code == 302
    assert "/login" in leaked.headers["location"]
    home = client.get("/")
    assert home.status_code == 302

    client.headers.pop("Origin", None)
    missing = _post(client, _ticket(jti="ticket-noorigin"))
    assert missing.status_code == 302
    assert "/login" in missing.headers["location"]

    foreign = client.post(
        "/auth/elibrary-sso",
        data={"ticket": _ticket(jti="ticket-foreign")},
        headers={"Origin": "https://evil.example"},
    )
    assert foreign.status_code == 302
    assert "/login" in foreign.headers["location"]
    assert foreign.headers["cache-control"] == "no-store"
    assert foreign.headers["referrer-policy"] == "no-referrer"


def test_elibrary_sso_requires_secret(tmp_db, monkeypatch):
    client = _client(monkeypatch, secret=None)
    response = _post(client, _ticket(jti="ticket-nosecret"))
    assert response.status_code == 302
    assert "/login" in response.headers["location"]
