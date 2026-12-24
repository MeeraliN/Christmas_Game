from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response

from app.schemas import LeaderboardResponse
from app.security import current_user, repository_from_request
from app.share_card import create_share_card

router = APIRouter(prefix="/api", tags=["social"])


@router.get("/leaderboard", response_model=LeaderboardResponse)
def leaderboard(request: Request) -> dict[str, object]:
    user = current_user(request)
    return repository_from_request(request).leaderboard(str(user["id"]))


@router.get("/share-card")
def share_card(request: Request) -> Response:
    user = current_user(request)
    best = repository_from_request(request).best_score(str(user["id"]))
    if best is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Finish one game before sharing a score.",
        )
    score, rank, achieved_at = best
    content = create_share_card(
        username=str(user["username"]),
        best_score=score,
        rank=rank,
        achieved_at=achieved_at,
    )
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={
            "Content-Disposition": (
                f"attachment; filename=christmas-microsoft-{score}.svg"
            ),
            "Cache-Control": "private, no-store",
        },
    )
