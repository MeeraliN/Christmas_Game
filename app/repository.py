from __future__ import annotations

import json
import random
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.database import Database
from app.domain import (
    MILESTONE_INTERVAL,
    ROUND_COUNT,
    Round,
    balanced_deck,
    create_round,
    points_for_delivery,
)

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,24}$")


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class CooldownError(Exception):
    pass


class AuthenticationError(Exception):
    pass


class UsageLimitError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00",
        "Z",
    )


def valid_username(username: str) -> str:
    normalized = username.strip()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Use 3–24 letters, numbers, dots, hyphens, or underscores."
        )
    return normalized


def suggested_username(display_name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", display_name).strip("_.-")
    base = base[:20] or "player"
    if len(base) < 3:
        base = f"{base}_x"
    return base


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    run_id: str
    score: int
    jumps: int
    finished: bool
    matched: bool
    points_awarded: int
    selected_symbol: str
    new_milestones: tuple[int, ...]
    next_round: Round | None


class Repository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_subject(self, subject: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE microsoft_subject = ?",
                (subject,),
            ).fetchone()
            return dict(row) if row else None

    def create_or_get_user(
        self,
        subject: str,
        display_name: str,
        *,
        allow_new: bool = True,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.database.connection(immediate=True) as connection:
            existing = connection.execute(
                "SELECT * FROM users WHERE microsoft_subject = ?",
                (subject,),
            ).fetchone()
            if existing:
                return dict(existing)
            if not allow_new:
                raise UsageLimitError("Limit reached")

            base = suggested_username(display_name)
            candidate = base
            suffix = 1
            while connection.execute(
                "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE",
                (candidate,),
            ).fetchone():
                candidate = f"{base[: 23 - len(str(suffix))]}{suffix}"
                suffix += 1

            user_id = str(uuid.uuid4())
            connection.execute(
                """
                INSERT INTO users (
                    id, microsoft_subject, username, display_name,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, subject, candidate, display_name[:120], now, now),
            )
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError("The user record was not created.")
            return dict(row)

    def dev_user(
        self,
        username: str,
        *,
        allow_new: bool = True,
    ) -> dict[str, Any]:
        normalized = valid_username(username)
        with self.database.connection(immediate=True) as connection:
            subject = f"dev:{normalized.casefold()}"
            existing = connection.execute(
                "SELECT * FROM users WHERE microsoft_subject = ?",
                (subject,),
            ).fetchone()
            if existing:
                return dict(existing)
            if not allow_new:
                raise UsageLimitError("Limit reached")

            if connection.execute(
                "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE",
                (normalized,),
            ).fetchone():
                raise ConflictError("That username is already in use.")

            user_id = str(uuid.uuid4())
            now = utc_now()
            connection.execute(
                """
                INSERT INTO users (
                    id, microsoft_subject, username, display_name,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, subject, normalized, normalized, now, now),
            )
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError("The local user record was not created.")
            return dict(row)

    def update_username(self, user_id: str, username: str) -> dict[str, Any]:
        normalized = valid_username(username)
        with self.database.connection(immediate=True) as connection:
            exists = connection.execute(
                """
                SELECT 1 FROM users
                WHERE username = ? COLLATE NOCASE AND id != ?
                """,
                (normalized, user_id),
            ).fetchone()
            if exists:
                raise ConflictError("That username is already in use.")
            cursor = connection.execute(
                "UPDATE users SET username = ?, updated_at = ? WHERE id = ?",
                (normalized, utc_now(), user_id),
            )
            if cursor.rowcount != 1:
                raise NotFoundError("Account not found.")
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row)  # type: ignore[arg-type]

    def update_avatar(
        self,
        user_id: str,
        object_name: str,
        content_type: str,
    ) -> str | None:
        with self.database.connection(immediate=True) as connection:
            row = connection.execute(
                "SELECT avatar_object_name FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Account not found.")
            old_object_name = row["avatar_object_name"]
            if old_object_name:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO avatar_cleanup_jobs (
                        object_name, created_at
                    ) VALUES (?, ?)
                    """,
                    (old_object_name, utc_now()),
                )
            connection.execute(
                """
                UPDATE users
                SET avatar_object_name = ?, avatar_content_type = ?, updated_at = ?
                WHERE id = ?
                """,
                (object_name, content_type, utc_now(), user_id),
            )
            return old_object_name

    def delete_user(self, user_id: str) -> str | None:
        with self.database.connection(immediate=True) as connection:
            row = connection.execute(
                "SELECT avatar_object_name FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Account not found.")
            object_name = row["avatar_object_name"]
            if object_name:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO avatar_cleanup_jobs (
                        object_name, created_at
                    ) VALUES (?, ?)
                    """,
                    (object_name, utc_now()),
                )
            connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
            return object_name

    def queue_avatar_cleanup(self, object_name: str) -> None:
        with self.database.connection(immediate=True) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO avatar_cleanup_jobs (
                    object_name, created_at
                ) VALUES (?, ?)
                """,
                (object_name, utc_now()),
            )

    def pending_avatar_cleanups(self) -> list[str]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT object_name
                FROM avatar_cleanup_jobs
                ORDER BY attempts ASC, created_at ASC
                LIMIT 100
                """
            ).fetchall()
        return [str(row["object_name"]) for row in rows]

    def complete_avatar_cleanup(self, object_name: str) -> None:
        with self.database.connection(immediate=True) as connection:
            connection.execute(
                "DELETE FROM avatar_cleanup_jobs WHERE object_name = ?",
                (object_name,),
            )

    def fail_avatar_cleanup(self, object_name: str, message: str) -> None:
        with self.database.connection(immediate=True) as connection:
            connection.execute(
                """
                UPDATE avatar_cleanup_jobs
                SET attempts = attempts + 1,
                    last_attempt_at = ?,
                    last_error = ?
                WHERE object_name = ?
                """,
                (utc_now(), message[:500], object_name),
            )

    def start_run(
        self,
        user_id: str,
        *,
        allow_new: bool = True,
    ) -> dict[str, Any]:
        deck = balanced_deck(random.SystemRandom())
        current_round = create_round(1, deck[0])
        now = utc_now()
        run_id = str(uuid.uuid4())
        with self.database.connection(immediate=True) as connection:
            user = connection.execute(
                "SELECT 1 FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if user is None:
                raise NotFoundError("Account not found.")
            if not allow_new:
                raise UsageLimitError("Limit reached")
            connection.execute(
                """
                UPDATE game_runs
                SET status = 'abandoned', updated_at = ?
                WHERE user_id = ? AND status = 'active'
                """,
                (now, user_id),
            )
            connection.execute(
                """
                INSERT INTO game_runs (
                    id, user_id, status, score, jumps, deck_json,
                    current_round_json, created_at, updated_at
                ) VALUES (?, ?, 'active', 0, 0, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    user_id,
                    json.dumps(deck, separators=(",", ":")),
                    json.dumps(
                        current_round.public_dict(),
                        separators=(",", ":"),
                    ),
                    now,
                    now,
                ),
            )
        return {
            "run_id": run_id,
            "score": 0,
            "jumps": 0,
            "finished": False,
            "matched": None,
            "points_awarded": None,
            "selected_symbol": None,
            "milestones": [],
            "round": current_round.public_dict(),
            "total_rounds": ROUND_COUNT,
        }

    def get_active_run(self, user_id: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT * FROM game_runs
                WHERE user_id = ? AND status = 'active'
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row["id"],
            "score": row["score"],
            "jumps": row["jumps"],
            "finished": False,
            "matched": None,
            "points_awarded": None,
            "selected_symbol": None,
            "milestones": [],
            "round": json.loads(row["current_round_json"]),
            "total_rounds": ROUND_COUNT,
        }

    def deliver_gift(
        self,
        user_id: str,
        run_id: str,
        round_number: int,
        lift_index: int,
        min_jump_interval_ms: int,
    ) -> DeliveryResult:
        now_epoch = time.time()
        now = utc_now()
        with self.database.connection(immediate=True) as connection:
            run = connection.execute(
                """
                SELECT * FROM game_runs
                WHERE id = ? AND user_id = ?
                """,
                (run_id, user_id),
            ).fetchone()
            if run is None:
                raise NotFoundError("Game run not found.")
            existing_action = connection.execute(
                """
                SELECT * FROM game_actions
                WHERE run_id = ? AND jump_number = ?
                """,
                (run_id, round_number),
            ).fetchone()
            if (
                existing_action is not None
                and run["status"] in {"active", "completed"}
                and int(run["jumps"]) == round_number
                and int(existing_action["lift_index"]) == lift_index
            ):
                next_round = (
                    Round.from_dict(json.loads(run["current_round_json"]))
                    if run["current_round_json"]
                    else None
                )
                milestone = connection.execute(
                    """
                    SELECT jump_count
                    FROM milestones
                    WHERE user_id = ? AND reached_at = ?
                    """,
                    (user_id, existing_action["created_at"]),
                ).fetchone()
                return DeliveryResult(
                    run_id=run_id,
                    score=int(run["score"]),
                    jumps=int(run["jumps"]),
                    finished=run["status"] == "completed",
                    matched=bool(existing_action["matched"]),
                    points_awarded=int(existing_action["points_awarded"]),
                    selected_symbol=str(existing_action["selected_symbol"]),
                    new_milestones=(
                        (int(milestone["jump_count"]),) if milestone else ()
                    ),
                    next_round=next_round,
                )
            if run["status"] != "active":
                raise ConflictError("This game run has already ended.")

            expected_round = int(run["jumps"]) + 1
            if round_number != expected_round:
                raise ConflictError("This lift belongs to an earlier round.")
            last_action = run["last_action_epoch"]
            interval_ms = min_jump_interval_ms / 1000
            if last_action is not None and now_epoch - float(last_action) < interval_ms:
                raise CooldownError("Take a breath before the next jump.")

            current_round = Round.from_dict(json.loads(run["current_round_json"]))
            points = points_for_delivery(current_round, lift_index)
            selected_symbol = current_round.lifts[lift_index].symbol
            jumps = int(run["jumps"]) + 1
            score = int(run["score"]) + points
            action_id = str(uuid.uuid4())
            connection.execute(
                """
                INSERT INTO game_actions (
                    id, run_id, user_id, jump_number, gift, selected_symbol,
                    lift_index, matched, points_awarded, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action_id,
                    run_id,
                    user_id,
                    jumps,
                    current_round.gift,
                    selected_symbol,
                    lift_index,
                    int(points > 0),
                    points,
                    now,
                ),
            )

            connection.execute(
                """
                UPDATE users
                SET lifetime_jumps = lifetime_jumps + 1, updated_at = ?
                WHERE id = ?
                """,
                (now, user_id),
            )
            lifetime_jumps = int(
                connection.execute(
                    "SELECT lifetime_jumps FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()["lifetime_jumps"]
            )
            new_milestones: list[int] = []
            if lifetime_jumps % MILESTONE_INTERVAL == 0:
                inserted = connection.execute(
                    """
                    INSERT OR IGNORE INTO milestones (
                        user_id, jump_count, reached_at
                    ) VALUES (?, ?, ?)
                    """,
                    (user_id, lifetime_jumps, now),
                ).rowcount
                if inserted:
                    new_milestones.append(lifetime_jumps)

            finished = jumps == ROUND_COUNT
            next_round = None
            if not finished:
                deck = json.loads(run["deck_json"])
                next_round = create_round(jumps + 1, deck[jumps])

            connection.execute(
                """
                UPDATE game_runs
                SET score = ?, jumps = ?, status = ?, current_round_json = ?,
                    completed_at = ?, updated_at = ?, last_action_epoch = ?
                WHERE id = ?
                """,
                (
                    score,
                    jumps,
                    "completed" if finished else "active",
                    (
                        None
                        if next_round is None
                        else json.dumps(
                            next_round.public_dict(),
                            separators=(",", ":"),
                        )
                    ),
                    now if finished else None,
                    now,
                    now_epoch,
                    run_id,
                ),
            )
            return DeliveryResult(
                run_id=run_id,
                score=score,
                jumps=jumps,
                finished=finished,
                matched=points > 0,
                points_awarded=points,
                selected_symbol=selected_symbol,
                new_milestones=tuple(new_milestones),
                next_round=next_round,
            )

    def run_history(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT id, status, score, jumps, created_at, completed_at
                FROM game_runs
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def leaderboard(self, user_id: str) -> dict[str, Any]:
        ranked_sql = """
            WITH best_scores AS (
                SELECT user_id, MAX(score) AS best_score
                FROM game_runs
                WHERE status = 'completed'
                GROUP BY user_id
            ),
            achieved AS (
                SELECT runs.user_id, MIN(runs.completed_at) AS achieved_at
                FROM game_runs AS runs
                JOIN best_scores
                  ON best_scores.user_id = runs.user_id
                 AND best_scores.best_score = runs.score
                WHERE runs.status = 'completed'
                GROUP BY runs.user_id
            ),
            ranked AS (
                SELECT
                    ROW_NUMBER() OVER (
                        ORDER BY
                            best_scores.best_score DESC,
                            achieved.achieved_at ASC,
                            users.id ASC
                    ) AS rank,
                    users.id AS user_id,
                    users.username AS username,
                    best_scores.best_score AS best_score,
                    achieved.achieved_at AS achieved_at
                FROM best_scores
                JOIN achieved ON achieved.user_id = best_scores.user_id
                JOIN users ON users.id = best_scores.user_id
            )
        """
        with self.database.connection() as connection:
            leaders = connection.execute(
                ranked_sql
                + "SELECT * FROM ranked WHERE rank <= 10 ORDER BY rank",
            ).fetchall()
            current = connection.execute(
                ranked_sql
                + "SELECT * FROM ranked WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            total = connection.execute(
                """
                SELECT COUNT(DISTINCT user_id)
                FROM game_runs
                WHERE status = 'completed'
                """
            ).fetchone()[0]

        def entry(row: Any) -> dict[str, Any]:
            return {
                "rank": row["rank"],
                "username": row["username"],
                "best_score": row["best_score"],
                "achieved_at": row["achieved_at"],
            }

        return {
            "leaders": [entry(row) for row in leaders],
            "current_user": entry(current) if current else None,
            "total_players": int(total),
        }

    def best_score(self, user_id: str) -> tuple[int, int, str] | None:
        board = self.leaderboard(user_id)
        current = board["current_user"]
        if current is None:
            return None
        return (
            int(current["best_score"]),
            int(current["rank"]),
            str(current["achieved_at"]),
        )
