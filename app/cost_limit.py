from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

LIMIT_REACHED_MESSAGE = "Limit reached"
MONTH_PATTERN = re.compile(r"^(?P<year>\d{4})-(?P<month>0[1-9]|1[0-2])$")


@dataclass(frozen=True, slots=True)
class CostGateDecision:
    actual_cost_usd: Decimal
    threshold_usd: Decimal
    verified_month: str
    limit_reached: bool
    cleared_new_month: bool


def evaluate_cost_gate(
    actual_cost_usd: Decimal | int | str,
    threshold_usd: Decimal | int | str,
    verified_month: str,
    *,
    previous_limit_reached: bool = False,
    previous_month: str = "",
) -> CostGateDecision:
    if not MONTH_PATTERN.fullmatch(verified_month):
        raise ValueError("The cost state month must use YYYY-MM format.")
    actual = Decimal(str(actual_cost_usd))
    threshold = Decimal(str(threshold_usd))
    if actual < 0:
        raise ValueError("Actual cost cannot be negative.")
    if threshold <= 0:
        raise ValueError("The cost threshold must be positive.")

    limit_reached = actual >= threshold
    cleared_new_month = (
        previous_limit_reached
        and not limit_reached
        and bool(previous_month)
        and previous_month != verified_month
    )
    return CostGateDecision(
        actual_cost_usd=actual,
        threshold_usd=threshold,
        verified_month=verified_month,
        limit_reached=limit_reached,
        cleared_new_month=cleared_new_month,
    )


def extract_actual_cost_usd(query_result: dict[str, object]) -> Decimal:
    properties = query_result.get("properties")
    if not isinstance(properties, dict):
        raise ValueError("Cost query response has no properties object.")
    columns = properties.get("columns")
    rows = properties.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        raise ValueError("Cost query response has invalid columns or rows.")

    column_names = [
        str(column.get("name", ""))
        for column in columns
        if isinstance(column, dict)
    ]
    try:
        cost_index = column_names.index("PreTaxCost")
        currency_index = column_names.index("Currency")
    except ValueError as exc:
        raise ValueError(
            "Cost query must return PreTaxCost and Currency columns."
        ) from exc

    total = Decimal("0")
    for row in rows:
        if not isinstance(row, list):
            raise ValueError("Cost query returned a malformed row.")
        if str(row[currency_index]).upper() != "USD":
            raise ValueError("Only USD cost data can be applied to the US$50 gate.")
        total += Decimal(str(row[cost_index]))
    return total
