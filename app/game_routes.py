from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.domain import SYMBOLS
from app.cost_limit import LIMIT_REACHED_MESSAGE
from app.repository import (
    CooldownError,
    ConflictError,
    NotFoundError,
    UsageLimitError,
)
from app.schemas import (
    GameActionRequest,
    GameRoundResponse,
    RunHistoryEntry,
)
from app.security import (
    current_user,
    repository_from_request,
    require_csrf,
    settings_from_request,
)

router = APIRouter(prefix="/api/game", tags=["game"])


@router.get("/symbols")
def supported_symbols() -> dict[str, object]:
    return {
        "symbols": list(SYMBOLS),
        "points_per_match": 5,
        "rounds_per_run": 21,
    }


@router.get("/active", response_model=GameRoundResponse | None)
def active_run(request: Request) -> dict[str, object] | None:
    user = current_user(request)
    return repository_from_request(request).get_active_run(str(user["id"]))


@router.post("/start", response_model=GameRoundResponse)
def start_run(request: Request) -> dict[str, object]:
    user = current_user(request)
    require_csrf(request)
    settings = settings_from_request(request)
    try:
        return repository_from_request(request).start_run(
            str(user["id"]),
            allow_new=not settings.usage_limit_reached,
        )
    except UsageLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=LIMIT_REACHED_MESSAGE,
        ) from exc


@router.post("/jump", response_model=GameRoundResponse)
def jump(request: Request, payload: GameActionRequest) -> dict[str, object]:
    user = current_user(request)
    require_csrf(request)
    settings = settings_from_request(request)
    try:
        result = repository_from_request(request).deliver_gift(
            user_id=str(user["id"]),
            run_id=payload.run_id,
            round_number=payload.round_number,
            lift_index=payload.lift_index,
            min_jump_interval_ms=settings.min_jump_interval_ms,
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
    except CooldownError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "run_id": result.run_id,
        "score": result.score,
        "jumps": result.jumps,
        "finished": result.finished,
        "matched": result.matched,
        "points_awarded": result.points_awarded,
        "selected_symbol": result.selected_symbol,
        "milestones": list(result.new_milestones),
        "round": result.next_round.public_dict() if result.next_round else None,
        "total_rounds": 21,
    }


@router.get("/history", response_model=list[RunHistoryEntry])
def run_history(request: Request) -> list[dict[str, object]]:
    user = current_user(request)
    return [
        {
            "id": item["id"],
            "status": item["status"],
            "score": item["score"],
            "jumps": item["jumps"],
            "started_at": item["created_at"],
            "completed_at": item["completed_at"],
        }
        for item in repository_from_request(request).run_history(str(user["id"]))
    ]
