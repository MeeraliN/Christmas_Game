from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_path=tmp_path / "game.db",
        avatar_directory=tmp_path / "avatars",
        session_secret="test-session-secret-only",
        app_base_url="http://testserver",
        dev_auth_enabled=True,
        min_jump_interval_ms=0,
    )


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def login(client: TestClient, username: str = "festive_player") -> dict:
    response = client.post(
        "/api/auth/dev-login",
        json={"username": username},
    )
    assert response.status_code == 200, response.text
    return response.json()


def csrf_headers(session: dict) -> dict[str, str]:
    return {"X-CSRF-Token": session["csrf_token"]}
