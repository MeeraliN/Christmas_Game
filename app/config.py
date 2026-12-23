from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str = "development"
    database_path: Path = Path("data") / "game.db"
    avatar_directory: Path = Path("data") / "avatars"
    session_secret: str = ""
    app_base_url: str = "http://localhost:8000"
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"
    microsoft_redirect_uri: str = ""
    azure_storage_account_url: str = ""
    azure_avatar_container: str = "santa-avatars"
    dev_auth_enabled: bool = True
    max_avatar_bytes: int = 2 * 1024 * 1024
    min_jump_interval_ms: int = 550

    @classmethod
    def from_environment(cls) -> "Settings":
        environment = os.getenv("APP_ENVIRONMENT", "development").strip().lower()
        dev_auth_enabled = _as_bool(
            os.getenv("DEV_AUTH_ENABLED"),
            default=environment in {"development", "test"},
        )
        secret = os.getenv("SESSION_SECRET", "")
        if environment in {"development", "test"} and not secret:
            secret = secrets.token_urlsafe(48)

        settings = cls(
            environment=environment,
            database_path=Path(os.getenv("GAME_DATABASE_PATH", "data/game.db")),
            avatar_directory=Path(os.getenv("AVATAR_DIRECTORY", "data/avatars")),
            session_secret=secret,
            app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/"),
            microsoft_client_id=os.getenv("MICROSOFT_CLIENT_ID", ""),
            microsoft_client_secret=os.getenv("MICROSOFT_CLIENT_SECRET", ""),
            microsoft_tenant_id=os.getenv("MICROSOFT_TENANT_ID", "common"),
            microsoft_redirect_uri=os.getenv(
                "MICROSOFT_REDIRECT_URI",
                "",
            ),
            azure_storage_account_url=os.getenv("AZURE_STORAGE_ACCOUNT_URL", ""),
            azure_avatar_container=os.getenv(
                "AZURE_AVATAR_CONTAINER",
                "santa-avatars",
            ),
            dev_auth_enabled=dev_auth_enabled,
            max_avatar_bytes=int(os.getenv("MAX_AVATAR_BYTES", str(2 * 1024 * 1024))),
            min_jump_interval_ms=int(os.getenv("MIN_JUMP_INTERVAL_MS", "550")),
        )
        settings.validate()
        return settings

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.production or self.app_base_url.startswith("https://")

    @property
    def redirect_uri(self) -> str:
        return self.microsoft_redirect_uri or (
            f"{self.app_base_url}/api/auth/microsoft/callback"
        )

    def validate(self) -> None:
        if self.production and not self.session_secret:
            raise RuntimeError("SESSION_SECRET is required in production.")
        if self.production and self.dev_auth_enabled:
            raise RuntimeError("DEV_AUTH_ENABLED must be false in production.")
        if self.production and (
            not self.microsoft_client_id
            or not self.microsoft_client_secret
            or self.app_base_url.startswith("http://")
        ):
            raise RuntimeError(
                "Microsoft OAuth and an HTTPS APP_BASE_URL are required in production."
            )
        if self.azure_storage_account_url:
            if not self.azure_storage_account_url.startswith("https://"):
                raise RuntimeError("AZURE_STORAGE_ACCOUNT_URL must use HTTPS.")
