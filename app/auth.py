from __future__ import annotations

import hashlib
import base64
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.cost_limit import LIMIT_REACHED_MESSAGE
from app.repository import ConflictError, UsageLimitError
from app.schemas import DevLoginRequest, SessionResponse
from app.security import (
    establish_session,
    repository_from_request,
    require_csrf,
    serialize_user,
    settings_from_request,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])


def _authorization_url(request: Request) -> str:
    settings = settings_from_request(request)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge_b64 = (
        base64.urlsafe_b64encode(challenge)
        .decode("ascii")
        .rstrip("=")
        .replace("+", "-")
        .replace("/", "_")
    )
    request.session["oauth_state"] = state
    request.session["oauth_verifier"] = verifier
    query = urlencode(
        {
            "client_id": settings.microsoft_client_id,
            "response_type": "code",
            "redirect_uri": settings.redirect_uri,
            "response_mode": "query",
            "scope": "openid profile email User.Read",
            "state": state,
            "code_challenge": challenge_b64,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return (
        "https://login.microsoftonline.com/"
        f"{settings.microsoft_tenant_id}/oauth2/v2.0/authorize?{query}"
    )


@router.get("/session", response_model=SessionResponse)
def session_status(request: Request) -> dict[str, object]:
    settings = settings_from_request(request)
    user_id = request.session.get("user_id")
    user = repository_from_request(request).get_user(str(user_id)) if user_id else None
    if user_id and user is None:
        request.session.clear()
    if user is None:
        return {
            "authenticated": False,
            "user": None,
            "csrf_token": None,
            "dev_auth_enabled": settings.dev_auth_enabled,
            "limit_reached": settings.usage_limit_reached,
            "limit_message": LIMIT_REACHED_MESSAGE,
        }
    csrf_token = request.session.get("csrf_token")
    if not csrf_token:
        csrf_token = establish_session(request, str(user["id"]))
        user = repository_from_request(request).get_user(str(user["id"]))
    return {
        "authenticated": True,
        "user": serialize_user(user),
        "csrf_token": csrf_token,
        "dev_auth_enabled": settings.dev_auth_enabled,
        "limit_reached": settings.usage_limit_reached,
        "limit_message": LIMIT_REACHED_MESSAGE,
    }


@router.post("/dev-login")
def dev_login(
    request: Request,
    payload: DevLoginRequest,
) -> dict[str, object]:
    settings = settings_from_request(request)
    if not settings.dev_auth_enabled or settings.production:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found.",
        )
    try:
        user = repository_from_request(request).dev_user(
            payload.username,
            allow_new=not settings.usage_limit_reached,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except UsageLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=LIMIT_REACHED_MESSAGE,
        ) from exc
    csrf_token = establish_session(request, str(user["id"]))
    return {
        "authenticated": True,
        "user": serialize_user(user),
        "csrf_token": csrf_token,
        "dev_auth_enabled": True,
        "limit_reached": settings.usage_limit_reached,
        "limit_message": LIMIT_REACHED_MESSAGE,
    }


@router.get("/microsoft")
def microsoft_login(request: Request) -> RedirectResponse:
    settings = settings_from_request(request)
    if not settings.microsoft_client_id or not settings.microsoft_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Microsoft sign-in is not configured on this deployment.",
        )
    return RedirectResponse(_authorization_url(request), status_code=302)


@router.get("/microsoft/callback")
async def microsoft_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    settings = settings_from_request(request)
    failure_url = f"{settings.app_base_url}/?auth=failed"
    expected_state = request.session.pop("oauth_state", None)
    verifier = request.session.pop("oauth_verifier", None)
    if (
        error
        or not code
        or not state
        or not expected_state
        or not verifier
        or not secrets.compare_digest(str(state), str(expected_state))
    ):
        return RedirectResponse(failure_url, status_code=302)

    token_url = (
        "https://login.microsoftonline.com/"
        f"{settings.microsoft_tenant_id}/oauth2/v2.0/token"
    )
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            token_response = await client.post(
                token_url,
                data={
                    "client_id": settings.microsoft_client_id,
                    "client_secret": settings.microsoft_client_secret,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.redirect_uri,
                    "code_verifier": str(verifier),
                },
            )
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
            if not access_token:
                return RedirectResponse(failure_url, status_code=302)
            profile_response = await client.get(
                "https://graph.microsoft.com/v1.0/me"
                "?$select=id,displayName,mail,userPrincipalName",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            profile_response.raise_for_status()
            profile = profile_response.json()
    except (httpx.HTTPError, ValueError):
        return RedirectResponse(failure_url, status_code=302)

    microsoft_id = profile.get("id")
    if not microsoft_id:
        return RedirectResponse(failure_url, status_code=302)
    display_name = (
        profile.get("displayName")
        or profile.get("mail")
        or profile.get("userPrincipalName")
        or "Festive Player"
    )
    try:
        user = repository_from_request(request).create_or_get_user(
            f"microsoft:{microsoft_id}",
            str(display_name),
            allow_new=not settings.usage_limit_reached,
        )
    except UsageLimitError:
        return RedirectResponse(
            f"{settings.app_base_url}/?limit=reached&auth=blocked",
            status_code=302,
        )
    establish_session(request, str(user["id"]))
    return RedirectResponse(
        f"{settings.app_base_url}/?auth=success",
        status_code=302,
    )


@router.post("/logout")
def logout(request: Request) -> dict[str, bool]:
    require_csrf(request)
    request.session.clear()
    return {"signed_out": True}
