from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, UploadFile, status
from fastapi.responses import Response

from app.avatar_cleanup import retry_avatar_cleanup
from app.repository import ConflictError, NotFoundError
from app.schemas import ProfileUpdateRequest
from app.security import (
    current_user,
    repository_from_request,
    require_csrf,
    serialize_user,
    settings_from_request,
)
from app.storage import prepare_avatar

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.patch("")
def update_profile(
    request: Request,
    payload: ProfileUpdateRequest,
) -> dict[str, object]:
    user = current_user(request)
    require_csrf(request)
    try:
        updated = repository_from_request(request).update_username(
            str(user["id"]),
            payload.username,
        )
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    return {"user": serialize_user(updated)}


@router.post("/avatar")
def upload_avatar(
    request: Request,
    file: UploadFile,
) -> dict[str, object]:
    user = current_user(request)
    require_csrf(request)
    settings = settings_from_request(request)
    content = file.file.read(settings.max_avatar_bytes + 1)
    try:
        prepared, content_type = prepare_avatar(
            content,
            file.content_type or "",
            settings.max_avatar_bytes,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    storage = request.app.state.avatar_storage
    repository = repository_from_request(request)
    object_name = storage.save(str(user["id"]), prepared, content_type)
    try:
        old_object_name = repository.update_avatar(
            str(user["id"]),
            object_name,
            content_type,
        )
    except Exception:
        repository.queue_avatar_cleanup(object_name)
        retry_avatar_cleanup(repository, storage, object_name)
        raise
    cleanup_pending = False
    if old_object_name and old_object_name != object_name:
        cleanup_pending = not retry_avatar_cleanup(
            repository,
            storage,
            old_object_name,
        )
    updated = repository.get_user(str(user["id"]))
    if updated is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return {
        "user": serialize_user(updated),
        "cleanup_pending": cleanup_pending,
    }


@router.get("/avatar")
def get_avatar(request: Request) -> Response:
    user = current_user(request)
    if not user["avatar_object_name"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No profile photo is saved.",
        )
    try:
        content = request.app.state.avatar_storage.read(
            str(user["avatar_object_name"]),
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The saved photo is unavailable.",
        ) from exc
    return Response(
        content=content,
        media_type=user["avatar_content_type"] or "image/jpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.delete("")
def delete_profile(request: Request) -> dict[str, bool]:
    user = current_user(request)
    require_csrf(request)
    repository = repository_from_request(request)
    avatar_object_name = user["avatar_object_name"]
    try:
        repository.delete_user(str(user["id"]))
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    cleanup_pending = False
    if avatar_object_name:
        cleanup_pending = not retry_avatar_cleanup(
            repository,
            request.app.state.avatar_storage,
            str(avatar_object_name),
        )
    request.session.clear()
    return {"deleted": True, "cleanup_pending": cleanup_pending}
