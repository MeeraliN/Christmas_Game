from __future__ import annotations

from decimal import Decimal

import pytest

from app.config import Settings
from app.cost_limit import (
    convert_costs_to_usd,
    evaluate_cost_gate,
    extract_actual_cost_by_currency,
    threshold_in_billing_currency,
)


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


def test_cost_query_groups_actual_rows_by_billing_currency() -> None:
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

    assert extract_actual_cost_by_currency(result) == {"USD": Decimal("15.75")}


def test_reference_rates_convert_inr_cost_and_budget_threshold() -> None:
    rates = {
        "EUR": Decimal("1"),
        "USD": Decimal("1.0678"),
        "INR": Decimal("99.1450"),
    }

    assert convert_costs_to_usd(
        {"INR": Decimal("99.1450")},
        rates,
    ) == Decimal("1.0678")
    assert threshold_in_billing_currency(50, "INR", rates) == 4642
    with pytest.raises(ValueError, match="reference rate"):
        convert_costs_to_usd({"JPY": Decimal("1")}, rates)


def test_cost_threshold_cannot_exceed_fifty() -> None:
    with pytest.raises(RuntimeError, match="between 1 and 50"):
        Settings(
            session_secret="secret",
            cost_limit_usd=51,
        ).validate()
