"""Explicitly confirmed end-to-end verification for a deployed dev stack."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import sys
import time
from typing import Any, TextIO

from operations.aws_adapter import (
    DeploymentMetadata,
    VerificationAwsAdapter,
    VerificationServiceError,
)
from operations.readiness import (
    PROFILE_PATTERN,
    REGION_PATTERN,
    git_version,
)
from operations.verification_events import (
    create_verification_events,
    new_run_id,
)

EXIT_SUCCESS = 0
EXIT_USAGE = 2
EXIT_CONFIRMATION = 3
EXIT_DISCOVERY = 4
EXIT_API = 5
EXIT_PIPELINE = 6
EXIT_ATHENA = 7
EXIT_SERVICE = 8
STACK_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,127}$")
VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,127}$")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        description="Verify one explicitly approved deployed stack."
    )
    parser.add_argument("--confirm-aws-verification", action="store_true")
    parser.add_argument("--stack-name", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--project-version")
    parser.add_argument("--evidence-report", type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    parser.add_argument("--poll-interval-seconds", type=int, default=5)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    adapter_factory: Callable[..., Any] = VerificationAwsAdapter,
    run_id_factory: Callable[[], str] = new_run_id,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    project_root: Path | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    try:
        args = build_parser().parse_args(argv)
    except (SystemExit, ValueError):
        return EXIT_USAGE
    if not _valid_arguments(args):
        errors.write("error: verification arguments are invalid\n")
        return EXIT_USAGE
    if not args.confirm_aws_verification:
        errors.write("error: explicit AWS verification confirmation is required\n")
        return EXIT_CONFIRMATION

    root = project_root or Path(__file__).resolve().parents[1]
    milestone_tag = git_version(root)
    version = args.project_version or milestone_tag
    run_id = run_id_factory()
    verification_started_at = now()
    events = create_verification_events(
        run_id,
        start_time=verification_started_at,
    )
    adapter = adapter_factory(
        profile_name=args.profile,
        region_name=args.region,
    )

    try:
        deployment = adapter.discover(args.stack_name)
    except VerificationServiceError:
        errors.write("error: deployed stack discovery failed\n")
        return EXIT_DISCOVERY

    event_date = str(events.normal["event_time"])[:10]
    try:
        baseline_started = monotonic()
        baseline = adapter.count_by_date(
            deployment.analytics,
            event_date,
            timeout_seconds=args.timeout_seconds,
            poll_interval_seconds=args.poll_interval_seconds,
        )
        baseline_latency_ms = (monotonic() - baseline_started) * 1000
    except VerificationServiceError:
        errors.write("error: Athena baseline verification failed\n")
        return EXIT_ATHENA

    api_id = deployment.resources["IngestionHttpApi"]
    try:
        health, _ = _timed_post(adapter, api_id, b"", monotonic)
        malformed, _ = _timed_post(adapter, api_id, b"{", monotonic)
        normal_result, normal_latency_ms = _timed_post(
            adapter,
            api_id,
            _json_bytes(events.normal),
            monotonic,
        )
        breach_result, breach_latency_ms = _timed_post(
            adapter,
            api_id,
            _json_bytes(events.breach),
            monotonic,
        )
    except VerificationServiceError:
        errors.write("error: API verification failed\n")
        return EXIT_API
    if not (
        health.status_code == 400
        and malformed.status_code == 400
        and _accepted(normal_result.body, events.normal)
        and _accepted(breach_result.body, events.breach)
    ):
        errors.write("error: API contract verification failed\n")
        return EXIT_API

    try:
        pipeline_started = monotonic()
        pipeline_metrics = _wait_for_pipeline(
            adapter,
            deployment,
            events.normal,
            events.breach,
            timeout_seconds=args.timeout_seconds,
            poll_interval_seconds=args.poll_interval_seconds,
            monotonic=monotonic,
            sleep=sleep,
            started_at=pipeline_started,
        )
    except VerificationServiceError:
        errors.write("error: downstream pipeline verification failed\n")
        return EXIT_PIPELINE

    try:
        athena_started = monotonic()
        final_count = adapter.count_by_date(
            deployment.analytics,
            event_date,
            timeout_seconds=args.timeout_seconds,
            poll_interval_seconds=args.poll_interval_seconds,
        )
        athena_latency_ms = (monotonic() - athena_started) * 1000
    except VerificationServiceError:
        errors.write("error: Athena final verification failed\n")
        return EXIT_ATHENA
    if final_count < baseline + 2:
        errors.write("error: Athena event count did not increase as expected\n")
        return EXIT_ATHENA

    _print_success(
        output,
        deployment,
        run_id=run_id,
        project_version=version,
        baseline=baseline,
        final_count=final_count,
    )
    if args.evidence_report is not None:
        metrics = {
            "api_breach_latency_ms": round(breach_latency_ms, 3),
            "api_normal_latency_ms": round(normal_latency_ms, 3),
            "athena_baseline_latency_ms": round(
                baseline_latency_ms,
                3,
            ),
            "athena_query_latency_ms": round(athena_latency_ms, 3),
            **pipeline_metrics,
        }
        _write_evidence_report(
            args.evidence_report,
            deployment=deployment,
            run_id=run_id,
            milestone_tag=milestone_tag,
            project_version=version,
            generated_at=now(),
            metrics=metrics,
            baseline=baseline,
            final_count=final_count,
            poll_interval_seconds=args.poll_interval_seconds,
        )
    return EXIT_SUCCESS


def _valid_arguments(args: argparse.Namespace) -> bool:
    return bool(
        STACK_PATTERN.fullmatch(args.stack_name)
        and PROFILE_PATTERN.fullmatch(args.profile)
        and REGION_PATTERN.fullmatch(args.region)
        and 30 <= args.timeout_seconds <= 600
        and 1 <= args.poll_interval_seconds <= 30
        and args.poll_interval_seconds <= args.timeout_seconds
        and (
            args.project_version is None
            or VERSION_PATTERN.fullmatch(args.project_version)
        )
    )


def _wait_for_pipeline(
    adapter: Any,
    deployment: DeploymentMetadata,
    normal: dict[str, object],
    breach: dict[str, object],
    *,
    timeout_seconds: int,
    poll_interval_seconds: int,
    monotonic: Callable[[], float],
    sleep: Callable[[float], None],
    started_at: float,
) -> dict[str, float]:
    bucket = deployment.resources["RawEventsBucket"]
    table = deployment.resources["EnvironmentalStateTable"]
    alert_function = deployment.resources["EnvironmentalAlertFunction"]
    deadline = monotonic() + timeout_seconds
    normal_key = _object_key(normal)
    breach_key = _object_key(breach)
    observed: dict[str, float] = {}
    while True:
        normal_stored = adapter.read_object(bucket, normal_key)
        breach_stored = adapter.read_object(bucket, breach_key)
        state = adapter.read_state(table, str(breach["metadata"]["device_id"]))
        alerted = adapter.alert_was_published(
            alert_function,
            str(breach["event_id"]),
        )
        state_matches = bool(
            state
            and state.get("event_id") == {"S": breach["event_id"]}
            and state.get("event_json")
            == {"S": json.dumps(breach, sort_keys=True, separators=(",", ":"))}
        )
        elapsed_ms = (monotonic() - started_at) * 1000
        if (
            normal_stored == normal
            and breach_stored == breach
            and "s3_archive_latency_ms" not in observed
        ):
            observed["s3_archive_latency_ms"] = round(elapsed_ms, 3)
        if state_matches and "dynamodb_state_latency_ms" not in observed:
            observed["dynamodb_state_latency_ms"] = round(elapsed_ms, 3)
        if alerted and "sns_alert_latency_ms" not in observed:
            observed["sns_alert_latency_ms"] = round(elapsed_ms, 3)
        if (
            normal_stored == normal
            and breach_stored == breach
            and state_matches
            and alerted
        ):
            return observed
        if monotonic() >= deadline:
            raise VerificationServiceError("pipeline polling timed out")
        sleep(poll_interval_seconds)


def _timed_post(
    adapter: Any,
    api_id: str,
    body: bytes,
    monotonic: Callable[[], float],
) -> tuple[Any, float]:
    started = monotonic()
    result = adapter.post(api_id, body)
    return result, (monotonic() - started) * 1000


def _object_key(event: dict[str, object]) -> str:
    return (
        "raw/source=environmental_sensor/"
        f"event_date={str(event['event_time'])[:10]}/"
        f"event_id={event['event_id']}.json"
    )


def _json_bytes(event: dict[str, object]) -> bytes:
    return json.dumps(
        event,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _accepted(body: Any, event: dict[str, object]) -> bool:
    return bool(
        isinstance(body, dict)
        and body.get("accepted") is True
        and body.get("pipeline_stage") == "eventbridge"
        and body.get("event_id") == event["event_id"]
    )


def _print_success(
    output: TextIO,
    deployment: DeploymentMetadata,
    *,
    run_id: str,
    project_version: str,
    baseline: int,
    final_count: int,
) -> None:
    timestamp = deployment.stack_timestamp.astimezone(UTC).isoformat().replace(
        "+00:00", "Z"
    )
    rows = (
        ("overall", "verified"),
        ("run_id", run_id),
        ("stack_name", deployment.stack_name),
        ("stack_status", deployment.stack_status),
        ("stack_timestamp", timestamp),
        ("project_version", project_version),
        (
            "quicksight",
            "enabled" if deployment.quicksight_enabled else "disabled",
        ),
        ("athena_baseline", str(baseline)),
        ("athena_final", str(final_count)),
        ("retained_artifacts", "verify- S3 objects, state, logs, query results"),
    )
    for name, value in rows:
        output.write(f"{name}: {value}\n")


def _write_evidence_report(
    path: Path,
    *,
    deployment: DeploymentMetadata,
    run_id: str,
    milestone_tag: str,
    project_version: str,
    generated_at: datetime,
    metrics: dict[str, float],
    baseline: int,
    final_count: int,
    poll_interval_seconds: int,
) -> None:
    report = {
        "athena_counts": {
            "baseline": baseline,
            "final": final_count,
        },
        "generated_at": generated_at.astimezone(UTC).isoformat().replace(
            "+00:00", "Z"
        ),
        "measurement_classification": {
            "api": "measured client wall-clock",
            "athena": "measured client wall-clock",
            "downstream": "first-observed within polling resolution",
        },
        "metrics": dict(sorted(metrics.items())),
        "milestone_tag": milestone_tag,
        "poll_interval_seconds": poll_interval_seconds,
        "project_version": project_version,
        "report_type": "deployed_integration_verification",
        "run_id": run_id,
        "stack": {
            "name": deployment.stack_name,
            "quicksight_enabled": deployment.quicksight_enabled,
            "status": deployment.stack_status,
            "timestamp": deployment.stack_timestamp.astimezone(UTC)
            .isoformat()
            .replace("+00:00", "Z"),
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    raise SystemExit(main())
