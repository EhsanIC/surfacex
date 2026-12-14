"""Security response headers for every API response (pure ASGI wrapper)."""

from __future__ import annotations

from db.settings import setting

_DOCS_ENABLED = setting("API_DOCS_ENABLED").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

# The API speaks JSON only. When the interactive docs are explicitly enabled
# (local development), Swagger UI loads its assets from the jsDelivr CDN and
# needs a matching CSP; otherwise scripts/styles are denied entirely.
_CSP_STRICT = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
_CSP_DOCS = (
    "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
    "script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
    "img-src 'self' https://cdn.jsdelivr.net data:; "
    "font-src 'self' https://cdn.jsdelivr.net data:"
)

_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (
        b"content-security-policy",
        (_CSP_DOCS if _DOCS_ENABLED else _CSP_STRICT).encode("latin-1"),
    ),
]


class SecurityHeadersMiddleware:
    """Append the standard hardening headers to every HTTP response."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message) -> None:
            if message.get("type") == "http.response.start":
                headers = message.setdefault("headers", [])
                present = {key.lower() for key, _value in headers}
                for key, value in _HEADERS:
                    if key not in present:
                        headers.append((key, value))
            await send(message)

        await self.app(scope, receive, send_with_headers)
