from __future__ import annotations

import pytest

from app.config import Settings


def test_production_rejects_local_auth() -> None:
    settings = Settings(
        environment="production",
        session_secret="secret",
        app_base_url="https://example.test",
        microsoft_client_id="client",
        microsoft_client_secret="secret",
        dev_auth_enabled=True,
    )
    with pytest.raises(RuntimeError, match="DEV_AUTH_ENABLED"):
        settings.validate()


def test_production_requires_secure_oauth_configuration() -> None:
    with pytest.raises(RuntimeError):
        Settings(
            environment="production",
            session_secret="secret",
            app_base_url="http://example.test",
            dev_auth_enabled=False,
        ).validate()

    Settings(
        environment="production",
        session_secret="secret",
        app_base_url="https://example.test",
        microsoft_client_id="client",
        microsoft_client_secret="secret",
        dev_auth_enabled=False,
    ).validate()


def test_microsoft_login_reports_missing_configuration(client) -> None:
    assert client.get("/api/auth/microsoft").status_code == 503
