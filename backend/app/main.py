from contextlib import asynccontextmanager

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
from app.chat.router import router as chat_router
from app.runs import executor
from app.runs.router import router as runs_router
from app.simulate.router import router as simulate_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    executor.recover_interrupted_runs()
    yield
    executor.shutdown()


def create_app(use_lifespan: bool = True) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="AI Analytics Platform", lifespan=lifespan if use_lifespan else None)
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
    app.include_router(runs_router)
    app.include_router(simulate_router)
    app.include_router(chat_router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
