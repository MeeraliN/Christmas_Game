from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import shutil
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from app.cost_limit import (
    convert_costs_to_usd,
    evaluate_cost_gate,
    extract_actual_cost_by_currency,
    threshold_in_billing_currency,
)


class CostDataUnavailable(Exception):
    pass


def az_command() -> str:
    return shutil.which("az") or shutil.which("az.cmd") or "az"


def run_az(
    arguments: list[str],
    *,
    retries: int = 0,
) -> str:
    for attempt in range(retries + 1):
        completed = subprocess.run(
            [az_command(), *arguments],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            return completed.stdout.strip()
        error = completed.stderr.strip()
        throttled = (
            "429" in error
            or "too many requests" in error.lower()
            or "throttl" in error.lower()
        )
        if throttled and attempt < retries:
            time.sleep(min(10 * (2**attempt), 80))
            continue
        raise CostDataUnavailable(error or "Azure CLI request failed.")
    raise CostDataUnavailable("Azure CLI request did not complete.")


def resolve_subscription_id(explicit: str | None) -> str:
    subscription_id = explicit or run_az(
        ["account", "show", "--query", "id", "-o", "tsv"]
    )
    if not subscription_id:
        raise CostDataUnavailable("No active Azure subscription is available.")
    return subscription_id


def query_actual_cost(
    subscription_id: str,
    resource_group: str,
) -> dict[str, Decimal]:
    body = {
        "type": "ActualCost",
        "timeframe": "MonthToDate",
        "dataset": {
            "granularity": "None",
            "aggregation": {
                "totalCost": {
                    "name": "PreTaxCost",
                    "function": "Sum",
                }
            },
            "grouping": [
                {
                    "type": "Dimension",
                    "name": "Currency",
                }
            ],
        },
    }
    scope = (
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
    )
    response = run_az(
        [
            "rest",
            "--method",
            "post",
            "--uri",
            (
                "https://management.azure.com"
                f"{scope}/providers/Microsoft.CostManagement/query"
                "?api-version=2023-11-01"
            ),
            "--headers",
            "Content-Type=application/json",
            "--body",
            json.dumps(body, separators=(",", ":")),
            "-o",
            "json",
        ],
        retries=4,
    )
    try:
        result = json.loads(response)
    except json.JSONDecodeError as exc:
        raise CostDataUnavailable("Cost query returned invalid JSON.") from exc
    try:
        return extract_actual_cost_by_currency(result)
    except (KeyError, IndexError, ValueError, ArithmeticError) as exc:
        raise CostDataUnavailable(f"Cost query could not be evaluated: {exc}") from exc


def query_budget_spend(
    subscription_id: str,
    resource_group: str,
    budget_name: str,
) -> dict[str, Decimal]:
    scope = (
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
    )
    response = run_az(
        [
            "rest",
            "--method",
            "get",
            "--uri",
            (
                "https://management.azure.com"
                f"{scope}/providers/Microsoft.Consumption/budgets/{budget_name}"
                "?api-version=2023-11-01"
            ),
            "-o",
            "json",
        ],
        retries=2,
    )
    try:
        result = json.loads(response)
        current = result["properties"]["currentSpend"]
        currency = str(current["unit"]).upper()
        amount = Decimal(str(current["amount"]))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise CostDataUnavailable(
            "Azure budget current spend could not be evaluated."
        ) from exc
    if not currency or amount < 0:
        raise CostDataUnavailable("Azure budget returned invalid spend data.")
    return {currency: amount}


def fetch_eur_reference_rates() -> tuple[dict[str, Decimal], str]:
    feed_url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
    request = Request(
        feed_url,
        headers={"User-Agent": "Christmas-Game-Cost-Monitor/1.0"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            xml_content = response.read()
    except (OSError, URLError):
        curl = shutil.which("curl") or shutil.which("curl.exe")
        if not curl:
            raise CostDataUnavailable(
                "The public ECB reference-rate feed is unavailable."
            ) from None
        completed = subprocess.run(
            [curl, "-fsSL", feed_url],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            raise CostDataUnavailable(
                "The public ECB reference-rate feed is unavailable."
            ) from None
        xml_content = completed.stdout
    try:
        root = ElementTree.fromstring(xml_content)
    except ElementTree.ParseError as exc:
        raise CostDataUnavailable(
            "The public ECB reference-rate feed is invalid."
        ) from exc

    rates = {"EUR": Decimal("1")}
    rate_date = ""
    for element in root.iter():
        if "time" in element.attrib:
            rate_date = element.attrib["time"]
        currency = element.attrib.get("currency")
        rate = element.attrib.get("rate")
        if currency and rate:
            try:
                rates[currency.upper()] = Decimal(rate)
            except ArithmeticError as exc:
                raise CostDataUnavailable(
                    "The ECB reference-rate feed is invalid."
                ) from exc
    if "USD" not in rates or not rate_date:
        raise CostDataUnavailable("The ECB feed did not include USD or a date.")
    return rates, rate_date


def resolve_costs(
    subscription_id: str,
    resource_group: str,
    budget_name: str,
) -> tuple[dict[str, Decimal], str]:
    try:
        return (
            query_actual_cost(subscription_id, resource_group),
            "actual-cost",
        )
    except CostDataUnavailable:
        return (
            query_budget_spend(
                subscription_id,
                resource_group,
                budget_name,
            ),
            "budget-current-spend",
        )


def app_setting(
    resource_group: str,
    web_app_name: str,
    setting_name: str,
) -> str:
    return run_az(
        [
            "webapp",
            "config",
            "appsettings",
            "list",
            "--resource-group",
            resource_group,
            "--name",
            web_app_name,
            "--query",
            f"[?name=='{setting_name}'].value | [0]",
            "-o",
            "tsv",
        ]
    )


def resolve_web_app_name(resource_group: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    web_app_names = [
        value
        for value in run_az(
            [
                "webapp",
                "list",
                "--resource-group",
                resource_group,
                "--query",
                "[].name",
                "-o",
                "tsv",
            ]
        ).splitlines()
        if value
    ]
    if len(web_app_names) != 1:
        raise CostDataUnavailable(
            "The resource group must contain exactly one web app."
        )
    return web_app_names[0]


def sync_gate(arguments: argparse.Namespace) -> int:
    threshold = Decimal(str(arguments.threshold_usd))
    if threshold <= 0 or threshold > 50:
        raise CostDataUnavailable("The cost threshold must be from 1 to US$50.")

    try:
        subscription_id = resolve_subscription_id(arguments.subscription_id)
        web_app_name = resolve_web_app_name(
            arguments.resource_group,
            arguments.web_app_name,
        )
        costs_by_currency, cost_source = resolve_costs(
            subscription_id,
            arguments.resource_group,
            arguments.budget_name,
        )
        rates, rate_date = fetch_eur_reference_rates()
        actual_cost = convert_costs_to_usd(costs_by_currency, rates)
        current_month = datetime.now(timezone.utc).strftime("%Y-%m")
        previous_reached = (
            app_setting(
                arguments.resource_group,
                web_app_name,
                "COST_LIMIT_REACHED",
            ).lower()
            == "true"
        )
        previous_month = app_setting(
            arguments.resource_group,
            web_app_name,
            "COST_LIMIT_STATE_MONTH",
        )
        decision = evaluate_cost_gate(
            actual_cost,
            threshold,
            current_month,
            previous_limit_reached=previous_reached,
            previous_month=previous_month,
        )
        desired_reached = str(decision.limit_reached).lower()
        desired_threshold = str(decision.threshold_usd.quantize(Decimal("1")))
        settings_changed = (
            str(previous_reached).lower() != desired_reached
            or previous_month != current_month
            or (
                app_setting(
                    arguments.resource_group,
                    web_app_name,
                    "COST_LIMIT_USD",
                )
                != desired_threshold
            )
        )
        if settings_changed:
            run_az(
                [
                    "webapp",
                    "config",
                    "appsettings",
                    "set",
                    "--resource-group",
                    arguments.resource_group,
                    "--name",
                    web_app_name,
                    "--settings",
                    f"COST_LIMIT_REACHED={desired_reached}",
                    f"COST_LIMIT_STATE_MONTH={current_month}",
                    f"COST_LIMIT_USD={desired_threshold}",
                    "--output",
                    "none",
                ]
            )
        print(
            json.dumps(
                {
                    "cost_usd": str(actual_cost),
                    "cost_source": cost_source,
                    "reference_rate_date": rate_date,
                    "billing_currencies": sorted(costs_by_currency),
                    "threshold_usd": desired_threshold,
                    "month": current_month,
                    "limit_reached": decision.limit_reached,
                    "cleared_new_month": decision.cleared_new_month,
                    "app_settings_changed": settings_changed,
                },
                sort_keys=True,
            )
        )
        return 0
    except CostDataUnavailable as exc:
        if arguments.allow_unavailable:
            print(
                json.dumps(
                    {
                        "cost_query": "unavailable",
                        "gate": "unchanged",
                    },
                    sort_keys=True,
                )
            )
            return 0
        print(str(exc), file=sys.stderr)
        return 1


def print_budget_amount(arguments: argparse.Namespace) -> int:
    threshold = Decimal(str(arguments.threshold_usd))
    if threshold <= 0 or threshold > 50:
        print("The cost threshold must be from 1 to US$50.", file=sys.stderr)
        return 1
    try:
        subscription_id = resolve_subscription_id(arguments.subscription_id)
        spend = query_budget_spend(
            subscription_id,
            arguments.resource_group,
            arguments.budget_name,
        )
        rates, _ = fetch_eur_reference_rates()
        if len(spend) != 1:
            raise CostDataUnavailable(
                "The Azure budget must report one billing currency."
            )
        billing_currency = next(iter(spend))
        amount = threshold_in_billing_currency(
            threshold,
            billing_currency,
            rates,
        )
        if amount < 1:
            raise CostDataUnavailable(
                "The converted budget amount is below one currency unit."
            )
        print(amount)
        return 0
    except CostDataUnavailable as exc:
        print(str(exc), file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synchronize the App Service cost limit from Azure costs."
    )
    parser.add_argument("--resource-group", required=True)
    parser.add_argument("--web-app-name")
    parser.add_argument("--subscription-id")
    parser.add_argument(
        "--budget-name",
        default="christmas-game-monthly",
    )
    parser.add_argument("--threshold-usd", type=Decimal, default=Decimal("50"))
    parser.add_argument("--allow-unavailable", action="store_true")
    parser.add_argument("--budget-amount-only", action="store_true")
    return parser


def main() -> int:
    arguments = build_parser().parse_args()
    if arguments.budget_amount_only:
        return print_budget_amount(arguments)
    return sync_gate(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
