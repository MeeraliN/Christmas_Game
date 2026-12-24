from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    microsoft_subject TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    display_name TEXT NOT NULL,
    avatar_object_name TEXT,
    avatar_content_type TEXT,
    lifetime_jumps INTEGER NOT NULL DEFAULT 0 CHECK (lifetime_jumps >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS game_runs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'abandoned')),
    score INTEGER NOT NULL DEFAULT 0 CHECK (score >= 0),
    jumps INTEGER NOT NULL DEFAULT 0 CHECK (jumps BETWEEN 0 AND 21),
    deck_json TEXT NOT NULL,
    current_round_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    last_action_epoch REAL
);

CREATE TABLE IF NOT EXISTS game_actions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES game_runs(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jump_number INTEGER NOT NULL CHECK (jump_number BETWEEN 1 AND 21),
    gift TEXT NOT NULL,
    selected_symbol TEXT NOT NULL,
    lift_index INTEGER NOT NULL,
    matched INTEGER NOT NULL CHECK (matched IN (0, 1)),
    points_awarded INTEGER NOT NULL CHECK (points_awarded IN (0, 5)),
    created_at TEXT NOT NULL,
    UNIQUE (run_id, jump_number)
);

CREATE TABLE IF NOT EXISTS milestones (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jump_count INTEGER NOT NULL CHECK (jump_count > 0),
    reached_at TEXT NOT NULL,
    PRIMARY KEY (user_id, jump_count)
);

CREATE TABLE IF NOT EXISTS avatar_cleanup_jobs (
    object_name TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS game_runs_user_updated
    ON game_runs(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS game_runs_completed_score
    ON game_runs(status, score DESC, completed_at);
CREATE INDEX IF NOT EXISTS milestones_user_jump
    ON milestones(user_id, jump_count DESC);
CREATE INDEX IF NOT EXISTS avatar_cleanup_pending
    ON avatar_cleanup_jobs(attempts, created_at);
"""


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self.path,
            timeout=20,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            if immediate:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.executescript(SCHEMA)
            connection.execute(
                """
                INSERT OR IGNORE INTO schema_migrations(version, applied_at)
                VALUES (1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                """
            )
