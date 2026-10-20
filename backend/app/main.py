from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.auth.router import router as auth_router
from app.datasets.router import router as datasets_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.middleware import SecurityHeadersMiddleware, UploadSizeLimitMiddleware
from app.core.ratelimit import limiter, rate_limit_handler


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="AI Analytics Platform")
    app.add_middleware(UploadSizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_ORIGIN],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if settings.TRUST_PROXY_HEADERS:
        # Outermost: makes request.client.host the forwarded client IP (rate limits, audit log).
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")
    register_error_handlers(app)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.include_router(auth_router)
    app.include_router(datasets_router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
