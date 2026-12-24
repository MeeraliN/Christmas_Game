from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException, Request, status

from app.config import Settings
from app.repository import Repository


def settings_from_request(request: Request) -> Settings:
    return request.app.state.settings


def repository_from_request(request: Request) -> Repository:
    return request.app.state.repository


def establish_session(request: Request, user_id: str) -> str:
    csrf_token = secrets.token_urlsafe(32)
    request.session.clear()
    request.session["user_id"] = user_id
    request.session["csrf_token"] = csrf_token
    return csrf_token


def current_user(request: Request) -> dict[str, Any]:
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
        )
    user = repository_from_request(request).get_user(str(user_id))
    if user is None:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in again to continue.",
        )
    return user


def require_csrf(request: Request) -> None:
    expected = request.session.get("csrf_token")
    supplied = request.headers.get("X-CSRF-Token")
    if (
        not expected
        or not supplied
        or not secrets.compare_digest(str(expected), str(supplied))
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The page token expired. Refresh and try again.",
        )


def serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["id"]),
        "username": str(user["username"]),
        "display_name": str(user["display_name"]),
        "avatar_url": (
            "/api/profile/avatar" if user["avatar_object_name"] else None
        ),
        "lifetime_jumps": int(user["lifetime_jumps"]),
        "created_at": str(user["created_at"]),
    }
