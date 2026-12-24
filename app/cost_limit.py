from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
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


def extract_actual_cost_by_currency(
    query_result: dict[str, object],
) -> dict[str, Decimal]:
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

    totals: dict[str, Decimal] = {}
    for row in rows:
        if not isinstance(row, list):
            raise ValueError("Cost query returned a malformed row.")
        currency = str(row[currency_index]).upper()
        totals[currency] = totals.get(currency, Decimal("0")) + Decimal(
            str(row[cost_index])
        )
    if not totals:
        raise ValueError("Cost query did not contain current-month cost rows.")
    return totals


def convert_costs_to_usd(
    costs_by_currency: dict[str, Decimal],
    eur_rates: dict[str, Decimal],
) -> Decimal:
    usd_rate = eur_rates.get("USD")
    if usd_rate is None or usd_rate <= 0:
        raise ValueError("A valid USD reference rate is required.")
    total_usd = Decimal("0")
    for currency, amount in costs_by_currency.items():
        if amount < 0:
            raise ValueError("Actual cost cannot be negative.")
        if currency == "EUR":
            currency_rate = Decimal("1")
        else:
            currency_rate = eur_rates.get(currency)
        if currency_rate is None or currency_rate <= 0:
            raise ValueError(f"No reference rate is available for {currency}.")
        total_usd += amount / currency_rate * usd_rate
    return total_usd


def threshold_in_billing_currency(
    threshold_usd: Decimal | int | str,
    billing_currency: str,
    eur_rates: dict[str, Decimal],
) -> int:
    usd_rate = eur_rates.get("USD")
    billing_rate = eur_rates.get(billing_currency.upper())
    if usd_rate is None or billing_rate is None:
        raise ValueError(
            f"No reference rate is available for {billing_currency.upper()}."
        )
    amount = Decimal(str(threshold_usd)) * billing_rate / usd_rate
    return int(amount.to_integral_value(rounding=ROUND_FLOOR))
