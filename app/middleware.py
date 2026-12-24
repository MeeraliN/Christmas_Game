from __future__ import annotations

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class UploadTooLargeError(Exception):
    pass


class AvatarUploadLimitMiddleware:
    def __init__(self, app: ASGIApp, max_request_bytes: int) -> None:
        self.app = app
        self.max_request_bytes = max_request_bytes

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/api/profile/avatar"
        ):
            await self.app(scope, receive, send)
            return

        content_length = next(
            (
                value
                for name, value in scope.get("headers", [])
                if name.lower() == b"content-length"
            ),
            None,
        )
        if content_length and int(content_length) > self.max_request_bytes:
            await JSONResponse(
                status_code=413,
                content={"detail": "Avatar upload is too large."},
            )(scope, receive, send)
            return

        received_bytes = 0

        async def bounded_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_request_bytes:
                    raise UploadTooLargeError
            return message

        try:
            await self.app(scope, bounded_receive, send)
        except UploadTooLargeError:
            await JSONResponse(
                status_code=413,
                content={"detail": "Avatar upload is too large."},
            )(scope, receive, send)
