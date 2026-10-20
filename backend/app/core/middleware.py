from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import get_settings

_MULTIPART_OVERHEAD = 1024 * 1024


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response


class UploadSizeLimitMiddleware:
    """Reject oversized dataset uploads before (or while) the body is read, ahead of auth/multipart parsing."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"].rstrip("/") != "/api/datasets":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        limit = settings.MAX_UPLOAD_MB * 1024 * 1024 + _MULTIPART_OVERHEAD
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = False
            if too_big:
                await self._reject(scope, receive, send, settings.MAX_UPLOAD_MB)
                return

        received = 0
        exceeded = False

        async def counting_receive():
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # Stop feeding the app; the framework may map the abort to its own error,
                    # so the app's response is discarded below and replaced with the 413.
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            if not exceeded:
                await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded:
            await self._reject(scope, receive, send, settings.MAX_UPLOAD_MB)

    @staticmethod
    async def _reject(scope, receive, send, max_mb: int) -> None:
        response = JSONResponse(
            {"code": "file_too_large", "message": f"File exceeds the {max_mb} MB limit.", "details": None},
            status_code=413,
            headers={"Connection": "close"},
        )
        await response(scope, receive, send)
