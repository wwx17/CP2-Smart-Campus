"""Calculate scenario costs from externally supplied dated AWS prices."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys
from typing import Any, TextIO

from evaluation.performance import current_milestone_tag

REQUIRED_SERVICES = (
    "api_gateway",
    "lambda",
    "eventbridge",
    "s3",
    "dynamodb",
    "sns",
    "glue",
    "athena",
    "cloudwatch",
)


def calculate_cost_report(
    scenarios: dict[str, Any],
    pricing: dict[str, Any],
    *,
    milestone_tag: str,
    generated_at: datetime,
) -> dict[str, Any]:
    """Combine workload quantities and external unit prices."""
    metadata = pricing.get("metadata")
    rates = pricing.get("rates")
    workloads = scenarios.get("scenarios")
    if not isinstance(metadata, dict) or not isinstance(rates, dict):
        raise ValueError("pricing input is incomplete")
    if not isinstance(workloads, dict) or set(workloads) != {
        "low",
        "medium",
        "high",
    }:
        raise ValueError("exactly low, medium, and high scenarios are required")
    for field in ("pricing_date", "region", "currency"):
        if not isinstance(metadata.get(field), str) or not metadata[field]:
            raise ValueError(f"pricing metadata {field} is required")

    results: dict[str, Any] = {}
    for scenario_name in ("low", "medium", "high"):
        scenario = workloads[scenario_name]
        if not isinstance(scenario, dict):
            raise ValueError("scenario must be an object")
        services: dict[str, Any] = {}
        total = Decimal("0")
        for service in REQUIRED_SERVICES:
            service_total = _service_cost(scenario, rates, service)
            total += service_total
            services[service] = {
                "classification": "estimated",
                "monthly_cost": _decimal_text(service_total),
            }
        quicksight_enabled = bool(scenario.get("quicksight_enabled", False))
        quicksight_total = (
            _service_cost(scenario, rates, "quicksight")
            if quicksight_enabled
            else Decimal("0")
        )
        total += quicksight_total
        services["quicksight"] = {
            "classification": "estimated",
            "enabled": quicksight_enabled,
            "monthly_cost": _decimal_text(quicksight_total),
        }
        results[scenario_name] = {
            "monthly_cost": _decimal_text(total),
            "services": services,
        }
    return {
        "currency": metadata["currency"],
        "generated_at": generated_at.astimezone(UTC).isoformat().replace(
            "+00:00", "Z"
        ),
        "milestone_tag": milestone_tag,
        "pricing_date": metadata["pricing_date"],
        "region": metadata["region"],
        "report_type": "estimated_monthly_cost",
        "scenarios": results,
        "source_references": metadata.get("source_references", {}),
    }


def _service_cost(
    scenario: dict[str, Any],
    rates: dict[str, Any],
    service: str,
) -> Decimal:
    quantities = scenario.get(service)
    service_rates = rates.get(service)
    if not isinstance(quantities, dict) or not isinstance(service_rates, dict):
        raise ValueError(f"{service} inputs are incomplete")
    if set(quantities) != set(service_rates):
        raise ValueError(f"{service} billing dimensions do not match")
    total = Decimal("0")
    for dimension, quantity in quantities.items():
        try:
            amount = Decimal(str(quantity))
            rate = Decimal(str(service_rates[dimension]))
        except (InvalidOperation, TypeError) as exc:
            raise ValueError(f"{service} contains an invalid number") from exc
        if amount < 0 or rate < 0:
            raise ValueError(f"{service} values cannot be negative")
        total += amount * rate
    return total


def _decimal_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.000001")), "f")


def main(
    argv: Sequence[str] | None = None,
    *,
    milestone_resolver: Any = current_milestone_tag,
    now: Any = lambda: datetime.now(UTC),
    stdout: TextIO | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Calculate AWS cost scenarios.")
    parser.add_argument("--scenarios", required=True, type=Path)
    parser.add_argument("--pricing", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    try:
        arguments = parser.parse_args(argv)
        root = Path(__file__).resolve().parents[1]
        report = calculate_cost_report(
            json.loads(arguments.scenarios.read_text(encoding="utf-8")),
            json.loads(arguments.pricing.read_text(encoding="utf-8")),
            milestone_tag=milestone_resolver(root),
            generated_at=now(),
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return 2
    rendered = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered, encoding="utf-8")
    else:
        (stdout or sys.stdout).write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
