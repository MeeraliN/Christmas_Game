from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DevLoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=24)


class GameStartRequest(BaseModel):
    pass


class GameActionRequest(BaseModel):
    run_id: str = Field(min_length=20, max_length=80)
    round_number: int = Field(ge=1, le=21)
    lift_index: int = Field(ge=0, le=2)


class ProfileUpdateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=24)


class CurrentUser(BaseModel):
    id: str
    username: str
    display_name: str
    avatar_url: str | None
    lifetime_jumps: int
    created_at: str


class SessionResponse(BaseModel):
    authenticated: bool
    user: CurrentUser | None = None
    csrf_token: str | None = None
    dev_auth_enabled: bool
    limit_reached: bool
    limit_message: str


class LiftResponse(BaseModel):
    index: int
    symbol: str
    age_group: Literal["teenager", "youngster"]
    trio_id: int


class RoundResponse(BaseModel):
    round_number: int
    level: Literal[1, 2]
    gift: str
    lifts: list[LiftResponse]


class GameRoundResponse(BaseModel):
    run_id: str
    score: int
    jumps: int
    finished: bool
    matched: bool | None = None
    points_awarded: int | None = None
    selected_symbol: str | None = None
    milestones: list[int] = Field(default_factory=list)
    round: RoundResponse | None
    total_rounds: int = 21


class LeaderboardEntry(BaseModel):
    rank: int
    username: str
    best_score: int
    achieved_at: str


class LeaderboardResponse(BaseModel):
    leaders: list[LeaderboardEntry]
    current_user: LeaderboardEntry | None
    total_players: int


class RunHistoryEntry(BaseModel):
    id: str
    status: str
    score: int
    jumps: int
    started_at: str
    completed_at: str | None
