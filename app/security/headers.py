"""Security response headers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from urllib.parse import urlparse

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

def _default_frame_origins() -> tuple[str, ...]:
    from app.config import app_env

    origins = ["https://elib.msa.gov.mm"]
    if app_env() != "production":
        origins.extend(["http://127.0.0.1:3000", "http://localhost:3000"])
    return tuple(origins)


def allowed_frame_origins(raw: str = "") -> list[str]:
    """Origins that may embed Cyber Scholar, such as the e-library."""
    values = [item.strip() for item in str(raw or "").split(",") if item.strip()]
    if not values:
        values = list(_default_frame_origins())
    origins: list[str] = []
    for value in values:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
            continue
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in origins:
            origins.append(origin)
    return origins


def security_headers(*, production: bool, https: bool, frame_origins: list[str] | None = None) -> dict[str, str]:
    ancestors = ["'self'", *(frame_origins if frame_origins is not None else allowed_frame_origins())]
    csp = (
        "default-src 'self'; "
        "img-src 'self' data: https:; "
        "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
        "script-src 'self' https://cdn.jsdelivr.net https://static.cloudflareinsights.com; "
        "connect-src 'self' https://cdn.jsdelivr.net https://static.cloudflareinsights.com https://cloudflareinsights.com; "
        "frame-src 'self'; "
        f"frame-ancestors {' '.join(ancestors)}; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "object-src 'none'"
    )
    headers = {
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
        "X-DNS-Prefetch-Control": "off",
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    # X-Frame-Options cannot list the e-library origin. CSP frame-ancestors does that.
    if len(ancestors) == 1:
        headers["X-Frame-Options"] = "SAMEORIGIN"
    if production and https:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        from app.config import app_env, https_assumed, load_config

        production = app_env() == "production"
        frame_origins = allowed_frame_origins(load_config().env.elibrary_frame_origins)
        for key, value in security_headers(
            production=production,
            https=https_assumed(request),
            frame_origins=frame_origins,
        ).items():
            response.headers.setdefault(key, value)
        return response
