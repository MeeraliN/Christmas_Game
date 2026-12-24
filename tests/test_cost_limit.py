from __future__ import annotations

from decimal import Decimal

import pytest

from app.config import Settings
from app.cost_limit import evaluate_cost_gate, extract_actual_cost_usd


def test_cost_gate_allows_below_limit_and_reaches_at_fifty() -> None:
    below = evaluate_cost_gate("49.999", 50, "2026-12")
    at_limit = evaluate_cost_gate("50.00", 50, "2026-12")
    above = evaluate_cost_gate("50.01", 50, "2026-12")

    assert below.limit_reached is False
    assert at_limit.limit_reached is True
    assert above.limit_reached is True


def test_new_month_clears_only_after_verified_below_limit_cost() -> None:
    decision = evaluate_cost_gate(
        "13.42",
        50,
        "2027-01",
        previous_limit_reached=True,
        previous_month="2026-12",
    )

    assert decision.limit_reached is False
    assert decision.cleared_new_month is True
    with pytest.raises(ValueError, match="YYYY-MM"):
        evaluate_cost_gate("13.42", 50, "January 2027")


def test_same_month_stays_gated_at_or_above_limit() -> None:
    decision = evaluate_cost_gate(
        "50",
        50,
        "2026-12",
        previous_limit_reached=True,
        previous_month="2026-12",
    )
    assert decision.limit_reached is True
    assert decision.cleared_new_month is False


def test_cost_query_requires_usd_and_sums_actual_rows() -> None:
    result = {
        "properties": {
            "columns": [
                {"name": "PreTaxCost"},
                {"name": "Currency"},
            ],
            "rows": [
                [12.5, "USD"],
                [3.25, "USD"],
            ],
        }
    }

    assert extract_actual_cost_usd(result) == Decimal("15.75")
    result["properties"]["rows"][0][1] = "EUR"
    with pytest.raises(ValueError, match="USD"):
        extract_actual_cost_usd(result)


def test_cost_threshold_cannot_exceed_fifty() -> None:
    with pytest.raises(RuntimeError, match="between 1 and 50"):
        Settings(
            session_secret="secret",
            cost_limit_usd=51,
        ).validate()
