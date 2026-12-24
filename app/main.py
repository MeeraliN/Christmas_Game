from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from app.auth import router as auth_router
from app.avatar_cleanup import retry_pending_avatar_cleanup
from app.config import Settings
from app.cost_limit import LIMIT_REACHED_MESSAGE
from app.database import Database
from app.game_routes import router as game_router
from app.middleware import AvatarUploadLimitMiddleware
from app.profile import router as profile_router
from app.repository import Repository
from app.social import router as social_router
from app.storage import avatar_storage

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_ROOT = PROJECT_ROOT / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_environment()
    resolved_settings.validate()
    database = Database(resolved_settings.database_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        database.initialize()
        application.state.database = database
        application.state.repository = Repository(database)
        application.state.avatar_storage = await run_in_threadpool(
            avatar_storage,
            resolved_settings,
        )
        await run_in_threadpool(
            retry_pending_avatar_cleanup,
            application.state.repository,
            application.state.avatar_storage,
        )

        async def cleanup_loop() -> None:
            while True:
                await asyncio.sleep(300)
                await run_in_threadpool(
                    retry_pending_avatar_cleanup,
                    application.state.repository,
                    application.state.avatar_storage,
                )

        cleanup_task = asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task

    application = FastAPI(
        title="Christmas Game",
        description="A privacy-first browser camera gift-sharing game.",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.add_middleware(
        SessionMiddleware,
        secret_key=resolved_settings.session_secret,
        same_site="lax",
        https_only=resolved_settings.cookie_secure,
        session_cookie="christmas_session",
    )
    application.add_middleware(
        AvatarUploadLimitMiddleware,
        max_request_bytes=resolved_settings.max_avatar_bytes + 512 * 1024,
    )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(self), microphone=(), geolocation=()"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'wasm-unsafe-eval' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self' https://cdn.jsdelivr.net "
            "https://storage.googleapis.com; "
            "worker-src 'self' blob:; "
            "media-src 'self' blob:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        if resolved_settings.production:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    application.include_router(auth_router)
    application.include_router(game_router)
    application.include_router(profile_router)
    application.include_router(social_router)
    application.mount(
        "/assets",
        StaticFiles(directory=STATIC_ROOT / "assets"),
        name="assets",
    )
    application.mount(
        "/static",
        StaticFiles(directory=STATIC_ROOT),
        name="static",
    )

    @application.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "limit_reached": resolved_settings.usage_limit_reached,
            "limit_message": LIMIT_REACHED_MESSAGE,
            "cost_limit_usd": resolved_settings.cost_limit_usd,
            "cost_limit_state_month": resolved_settings.cost_limit_state_month,
        }

    @application.get("/api/config")
    def public_config() -> dict[str, object]:
        return {
            "dev_auth_enabled": resolved_settings.dev_auth_enabled,
            "microsoft_login_enabled": bool(
                resolved_settings.microsoft_client_id
                and resolved_settings.microsoft_client_secret
            ),
            "camera_requires_https": True,
            "max_avatar_bytes": resolved_settings.max_avatar_bytes,
            "cost_limit_usd": resolved_settings.cost_limit_usd,
            "cost_limit_reached": resolved_settings.usage_limit_reached,
            "cost_limit_state_month": resolved_settings.cost_limit_state_month,
            "limit_message": LIMIT_REACHED_MESSAGE,
        }

    @application.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_ROOT / "index.html")

    @application.exception_handler(Exception)
    async def unhandled_error(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        if resolved_settings.production:
            return JSONResponse(
                status_code=500,
                content={"detail": "The game could not complete that request."},
            )
        raise exc

    return application


app = create_app()
