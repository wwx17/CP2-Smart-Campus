"""Summarise measured verification timings without AWS access."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, TextIO

METRICS = (
    "api_normal_latency_ms",
    "api_breach_latency_ms",
    "s3_archive_latency_ms",
    "dynamodb_state_latency_ms",
    "sns_alert_latency_ms",
    "athena_query_latency_ms",
)


def percentile(values: Sequence[float], percentage: float) -> float:
    """Calculate a linear-interpolated percentile over sorted observations."""
    if not values:
        raise ValueError("at least one observation is required")
    if not 0 <= percentage <= 100:
        raise ValueError("percentage must be 0..100")
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * percentage / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def summarise_reports(
    reports: Sequence[dict[str, Any]],
    *,
    milestone_tag: str,
    generated_at: datetime,
) -> dict[str, Any]:
    """Create a deterministic measured-performance report."""
    if not reports:
        raise ValueError("at least one performance report is required")
    observations: dict[str, list[float]] = {name: [] for name in METRICS}
    run_ids: list[str] = []
    for report in reports:
        if report.get("milestone_tag") != milestone_tag:
            raise ValueError("report milestone tag does not match current tag")
        run_id = report.get("run_id")
        metrics = report.get("metrics")
        if not isinstance(run_id, str) or not run_id.startswith("verify-"):
            raise ValueError("report run ID is invalid")
        if not isinstance(metrics, dict):
            raise ValueError("report metrics are missing")
        run_ids.append(run_id)
        for name in METRICS:
            value = metrics.get(name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or value < 0
            ):
                raise ValueError(f"{name} is invalid")
            observations[name].append(float(value))

    statistics: dict[str, dict[str, float | int | str]] = {}
    for name in METRICS:
        values = observations[name]
        statistics[name] = {
            "classification": "measured",
            "count": len(values),
            "maximum": round(max(values), 3),
            "median": round(percentile(values, 50), 3),
            "minimum": round(min(values), 3),
            "p50": round(percentile(values, 50), 3),
            "p90": round(percentile(values, 90), 3),
            "p95": round(percentile(values, 95), 3),
            "p99": round(percentile(values, 99), 3),
            "unit": "milliseconds",
        }
    return {
        "generated_at": _utc_text(generated_at),
        "measurement_notes": (
            "Downstream values are first-observed elapsed times and are "
            "bounded by the configured polling interval."
        ),
        "milestone_tag": milestone_tag,
        "report_type": "measured_performance",
        "run_ids": run_ids,
        "statistics": statistics,
    }


def current_milestone_tag(project_root: Path) -> str:
    """Read the exact local Git tag; do not invent submission provenance."""
    result = subprocess.run(
        ["git", "describe", "--tags", "--exact-match"],
        cwd=project_root,
        capture_output=True,
        check=False,
        text=True,
    )
    tag = result.stdout.strip()
    if result.returncode != 0 or not tag:
        raise ValueError("working tree is not at an exact milestone tag")
    return tag


def main(
    argv: Sequence[str] | None = None,
    *,
    milestone_resolver: Any = current_milestone_tag,
    now: Any = lambda: datetime.now(UTC),
    stdout: TextIO | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Summarise performance runs.")
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    try:
        arguments = parser.parse_args(argv)
        root = Path(__file__).resolve().parents[1]
        tag = milestone_resolver(root)
        reports = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in arguments.reports
        ]
        summary = summarise_reports(
            reports,
            milestone_tag=tag,
            generated_at=now(),
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return 2
    rendered = json.dumps(summary, sort_keys=True, indent=2) + "\n"
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered, encoding="utf-8")
    else:
        (stdout or sys.stdout).write(rendered)
    return 0


def _utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("generated timestamp must be timezone-aware")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
