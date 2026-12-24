from __future__ import annotations

from collections import Counter
from dataclasses import replace
from io import BytesIO

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.avatar_cleanup import retry_pending_avatar_cleanup
from app.main import create_app
from app.repository import UsageLimitError
from tests.conftest import csrf_headers, login


def matching_lift(round_state: dict) -> int:
    return next(
        lift["index"]
        for lift in round_state["lifts"]
        if lift["symbol"] == round_state["gift"]
    )


def test_public_landing_and_assets_are_available(client: TestClient) -> None:
    landing = client.get("/")
    assert landing.status_code == 200
    assert "<title>Christmas Game</title>" in landing.text
    assert "created for fun Merry Christmas Everyone" in landing.text
    assert 'id="cost-limit-banner"' in landing.text
    assert "Limit reached" in landing.text
    assert "X-Content-Type-Options" in landing.headers
    assert "Content-Security-Policy" in landing.headers

    for path in (
        "/static/styles.css",
        "/static/js/app.js",
        "/static/js/camera.js",
        "/assets/logo.svg",
        "/assets/santa.svg",
        "/assets/social-preview.png",
        "/assets/symbols/manifest.json",
        "/assets/symbols/office.svg",
        "/assets/symbols/azure.svg",
        "/assets/symbols/github.svg",
        "/assets/symbols/linkedin.svg",
        "/assets/symbols/clipchamp.svg",
        "/assets/symbols/xbox.svg",
        "/assets/symbols/copilot.svg",
    ):
        assert client.get(path).status_code == 200

    symbols = client.get("/api/game/symbols").json()
    assert symbols["symbols"] == [
        "office",
        "azure",
        "github",
        "linkedin",
        "clipchamp",
        "xbox",
        "copilot",
    ]


def test_private_game_and_social_routes_require_sign_in(
    client: TestClient,
) -> None:
    for method, path in (
        ("get", "/api/leaderboard"),
        ("get", "/api/game/active"),
        ("get", "/api/game/history"),
        ("post", "/api/game/start"),
        ("get", "/api/share-card"),
        ("get", "/api/profile/avatar"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code == 401


def test_cost_limit_state_is_public_and_controls_are_present(
    settings,
) -> None:
    gated_settings = replace(
        settings,
        cost_limit_reached=True,
        cost_limit_state_month="2026-12",
    )
    with TestClient(create_app(gated_settings)) as gated_client:
        health = gated_client.get("/api/health").json()
        config = gated_client.get("/api/config").json()
        session = gated_client.get("/api/auth/session").json()
        script = gated_client.get("/static/js/app.js").text

        assert health["limit_reached"] is True
        assert health["cost_limit_usd"] == 50
        assert config["limit_message"] == "Limit reached"
        assert config["cost_limit_reached"] is True
        assert session["limit_reached"] is True
        assert "elements.startButton.hidden = limitReached" in script
        assert "elements.microsoftLoginButton.hidden = limitReached" in script
        assert "elements.resumeButton.hidden = !state.activeRun" in script


def test_cost_limit_blocks_new_users_and_runs_but_finishes_active_run(
    client: TestClient,
    settings,
) -> None:
    session = login(client, "existing_player")
    run = client.post(
        "/api/game/start",
        headers=csrf_headers(session),
    ).json()
    gated_settings = replace(
        settings,
        cost_limit_reached=True,
        cost_limit_state_month="2026-12",
    )

    with TestClient(create_app(gated_settings)) as gated_client:
        assert gated_client.post(
            "/api/auth/dev-login",
            json={"username": "new_limited_player"},
        ).status_code == 503
        gated_session = login(gated_client, "existing_player")
        gated_headers = csrf_headers(gated_session)
        assert gated_client.post(
            "/api/game/start",
            headers=gated_headers,
        ).status_code == 503

        for jump_number in range(1, 22):
            response = gated_client.post(
                "/api/game/jump",
                headers=gated_headers,
                json={
                    "run_id": run["run_id"],
                    "round_number": jump_number,
                    "lift_index": matching_lift(run["round"]),
                },
            )
            assert response.status_code == 200, response.text
            run = response.json()

        assert run["finished"] is True
        assert run["score"] == 105


def test_manual_cost_override_is_explicit_and_allows_new_run(
    settings,
) -> None:
    overridden = replace(
        settings,
        cost_limit_reached=True,
        cost_limit_manual_override=True,
    )
    with TestClient(create_app(overridden)) as client:
        session = login(client, "override_operator")
        response = client.post(
            "/api/game/start",
            headers=csrf_headers(session),
        )
        assert response.status_code == 200
        assert client.get("/api/config").json()["cost_limit_reached"] is False


def test_repository_rejects_new_account_when_limit_is_active(
    client: TestClient,
) -> None:
    with pytest.raises(UsageLimitError, match="Limit reached"):
        client.app.state.repository.create_or_get_user(
            "microsoft:limited-user",
            "Limited User",
            allow_new=False,
        )


def test_mutating_routes_require_csrf(client: TestClient) -> None:
    login(client)
    assert client.post("/api/game/start").status_code == 403
    assert client.patch(
        "/api/profile",
        json={"username": "new_player"},
    ).status_code == 403


def test_complete_run_uses_balanced_deck_levels_and_authoritative_score(
    client: TestClient,
) -> None:
    session = login(client)
    headers = csrf_headers(session)
    run = client.post("/api/game/start", headers=headers).json()
    run_id = run["run_id"]
    gifts: list[str] = []

    for jump_number in range(1, 22):
        current = run["round"]
        last_round = current
        final_lift_index = matching_lift(current)
        gifts.append(current["gift"])
        assert current["round_number"] == jump_number
        assert current["level"] == (1 if jump_number <= 10 else 2)
        assert len(current["lifts"]) == (2 if jump_number <= 10 else 3)
        response = client.post(
            "/api/game/jump",
            headers=headers,
            json={
                "run_id": run_id,
                "round_number": jump_number,
                "lift_index": final_lift_index,
            },
        )
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["score"] == jump_number * 5
        assert run["jumps"] == jump_number

    assert run["finished"] is True
    assert run["round"] is None
    assert Counter(gifts) == Counter({symbol: 3 for symbol in gifts})
    replayed = client.post(
        "/api/game/jump",
        headers=headers,
        json={
            "run_id": run_id,
            "round_number": 21,
            "lift_index": final_lift_index,
        },
    )
    assert replayed.status_code == 200
    assert replayed.json()["score"] == 105
    assert replayed.json()["finished"] is True
    wrong_final_lift = next(
        lift["index"]
        for lift in last_round["lifts"]
        if lift["symbol"] != last_round["gift"]
    )
    assert client.post(
        "/api/game/jump",
        headers=headers,
        json={
            "run_id": run_id,
            "round_number": 21,
            "lift_index": wrong_final_lift,
        },
    ).status_code == 409

    history = client.get("/api/game/history").json()
    assert history[0]["status"] == "completed"
    assert history[0]["score"] == 105
    share = client.get("/api/share-card")
    assert share.status_code == 200
    assert "image/svg+xml" in share.headers["content-type"]
    assert "festive_player" in share.text
    assert "105" in share.text


def test_nonmatching_delivery_scores_zero(client: TestClient) -> None:
    session = login(client, "careful_player")
    run = client.post(
        "/api/game/start",
        headers=csrf_headers(session),
    ).json()
    wrong_lift = next(
        lift["index"]
        for lift in run["round"]["lifts"]
        if lift["symbol"] != run["round"]["gift"]
    )

    response = client.post(
        "/api/game/jump",
        headers=csrf_headers(session),
        json={
            "run_id": run["run_id"],
            "round_number": 1,
            "lift_index": wrong_lift,
        },
    )

    assert response.status_code == 200
    assert response.json()["matched"] is False
    assert response.json()["points_awarded"] == 0
    assert response.json()["score"] == 0


def test_lifetime_milestones_are_awarded_once_at_twenty_five(
    client: TestClient,
) -> None:
    session = login(client, "milestone_player")
    headers = csrf_headers(session)
    all_milestones: list[int] = []

    for game_number in range(2):
        run = client.post("/api/game/start", headers=headers).json()
        jumps = 21 if game_number == 0 else 4
        for jump_number in range(1, jumps + 1):
            response = client.post(
                "/api/game/jump",
                headers=headers,
                json={
                    "run_id": run["run_id"],
                    "round_number": jump_number,
                    "lift_index": matching_lift(run["round"]),
                },
            )
            assert response.status_code == 200, response.text
            run = response.json()
            all_milestones.extend(run["milestones"])

    assert all_milestones == [25]
    session_response = client.get("/api/auth/session").json()
    assert session_response["user"]["lifetime_jumps"] == 25


def test_leaderboard_returns_top_ten_and_separate_current_rank(
    client: TestClient,
) -> None:
    repository = client.app.state.repository
    database = client.app.state.database
    users = [repository.dev_user(f"player_{index:02}") for index in range(12)]
    with database.connection(immediate=True) as connection:
        for index, user in enumerate(users):
            connection.execute(
                """
                INSERT INTO game_runs (
                    id, user_id, status, score, jumps, deck_json,
                    current_round_json, created_at, updated_at, completed_at
                ) VALUES (?, ?, 'completed', ?, 21, '[]', NULL, ?, ?, ?)
                """,
                (
                    f"seed-run-{index}",
                    user["id"],
                    105 - (index * 5),
                    f"2026-01-{index + 1:02}T00:00:00Z",
                    f"2026-01-{index + 1:02}T00:00:00Z",
                    f"2026-01-{index + 1:02}T00:00:00Z",
                ),
            )

    login(client, "player_11")
    board = client.get("/api/leaderboard").json()
    assert len(board["leaders"]) == 10
    assert [entry["rank"] for entry in board["leaders"]] == list(range(1, 11))
    assert board["current_user"]["rank"] == 12
    assert board["current_user"]["username"] == "player_11"
    assert board["total_players"] == 12


def test_profile_avatar_username_history_and_deletion(client: TestClient) -> None:
    session = login(client, "profile_player")
    headers = csrf_headers(session)
    started = client.post("/api/game/start", headers=headers).json()
    assert started["run_id"]

    renamed = client.patch(
        "/api/profile",
        headers=headers,
        json={"username": "renamed_player"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["user"]["username"] == "renamed_player"

    output = BytesIO()
    Image.new("RGBA", (32, 32), (239, 75, 97, 255)).save(output, "PNG")
    uploaded = client.post(
        "/api/profile/avatar",
        headers=headers,
        files={"file": ("santa.png", output.getvalue(), "image/png")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["user"]["avatar_url"] == "/api/profile/avatar"
    avatar = client.get("/api/profile/avatar")
    assert avatar.status_code == 200
    assert avatar.headers["content-type"].startswith("image/png")

    history = client.get("/api/game/history").json()
    assert history[0]["score"] == 0
    user_id = session["user"]["id"]
    deleted = client.delete("/api/profile", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/auth/session").json()["authenticated"] is False
    assert client.app.state.repository.get_user(user_id) is None


def test_invalid_avatar_is_rejected(client: TestClient) -> None:
    session = login(client, "avatar_player")
    response = client.post(
        "/api/profile/avatar",
        headers=csrf_headers(session),
        files={"file": ("fake.png", b"not an image", "image/png")},
    )
    assert response.status_code == 422


def test_avatar_request_size_is_bounded_before_image_parsing(
    client: TestClient,
) -> None:
    session = login(client, "large_avatar_player")
    response = client.post(
        "/api/profile/avatar",
        headers=csrf_headers(session),
        files={"file": ("large.png", b"x" * (3 * 1024 * 1024), "image/png")},
    )
    assert response.status_code == 413


def test_avatar_decoded_dimensions_are_bounded(client: TestClient) -> None:
    session = login(client, "huge_dimensions_player")
    output = BytesIO()
    Image.new("RGB", (4000, 3001), (239, 75, 97)).save(
        output,
        "PNG",
        optimize=True,
    )
    assert len(output.getvalue()) < 2 * 1024 * 1024
    response = client.post(
        "/api/profile/avatar",
        headers=csrf_headers(session),
        files={"file": ("wide.png", output.getvalue(), "image/png")},
    )
    assert response.status_code == 422


def test_failed_avatar_deletion_is_persisted_for_retry(
    client: TestClient,
) -> None:
    session = login(client, "cleanup_player")
    headers = csrf_headers(session)
    output = BytesIO()
    Image.new("RGB", (16, 16), (239, 75, 97)).save(output, "PNG")
    client.post(
        "/api/profile/avatar",
        headers=headers,
        files={"file": ("santa.png", output.getvalue(), "image/png")},
    )
    user = client.app.state.repository.get_user(session["user"]["id"])
    object_name = user["avatar_object_name"]
    working_storage = client.app.state.avatar_storage

    class FailingStorage:
        def delete(self, unused_object_name: str) -> None:
            raise RuntimeError("simulated storage outage")

    client.app.state.avatar_storage = FailingStorage()
    deleted = client.delete("/api/profile", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["cleanup_pending"] is True
    assert object_name in client.app.state.repository.pending_avatar_cleanups()

    client.app.state.avatar_storage = working_storage
    assert retry_pending_avatar_cleanup(
        client.app.state.repository,
        working_storage,
    ) == 0
    assert client.app.state.repository.pending_avatar_cleanups() == []
    with pytest.raises(FileNotFoundError):
        working_storage.read(object_name)
