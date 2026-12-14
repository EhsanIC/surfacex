"""Request-body size limit (pure ASGI wrapper).

Buffers the request body while counting bytes and rejects anything over
``MAX_REQUEST_BODY_BYTES`` with 413 before the application ever runs, so a
buggy or hostile client cannot exhaust memory with one giant payload. The
buffer is bounded by the limit itself. Responses (including streamed CSV
exports) are never buffered.
"""

from __future__ import annotations

from db.settings import MAX_REQUEST_BODY_BYTES

_BODY_TOO_LARGE = (
    b'{"detail":"request body too large"}',
)


class BodyLimitMiddleware:
    """Reject HTTP requests whose body exceeds the configured byte cap."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        limit = MAX_REQUEST_BODY_BYTES
        # Fast path: a truthful Content-Length over the cap needs no reads.
        for key, value in scope.get("headers", []):
            if key.lower() == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > limit:
                    await self._reject(send)
                    return
                break

        messages = []
        total = 0
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                # Client disconnect or other event: hand it through untouched
                # with whatever body arrived before it.
                messages.append(message)
                break
            body = message.get("body", b"")
            total += len(body)
            if total > limit:
                await self._reject(send)
                return
            messages.append(message)
            if not message.get("more_body"):
                break

        pending = list(messages)

        async def buffered_receive():
            if pending:
                return pending.pop(0)
            return await receive()

        await self.app(scope, buffered_receive, send)

    @staticmethod
    async def _reject(send) -> None:
        body = _BODY_TOO_LARGE[0]
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("latin-1")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
