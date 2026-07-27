"""CLI for approved, bounded environmental Athena verification queries."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import json
import re
import sys
from typing import Any, TextIO

from analytics.athena.aws_adapter import (
    AnalyticsAdapterError,
    AnalyticsAwsAdapter,
    QueryCancelledError,
    QueryFailedError,
    QueryServiceError,
    QueryTimeoutError,
    StackDiscoveryError,
)
from analytics.athena.queries import (
    APPROVED_QUERIES,
    DEFAULT_ROW_LIMIT,
    QueryValidationError,
    render_query,
    validate_event_date,
    validate_row_limit,
)

EXIT_SUCCESS = 0
EXIT_USAGE = 2
EXIT_STACK = 3
EXIT_QUERY_FAILED = 4
EXIT_QUERY_CANCELLED = 5
EXIT_TIMEOUT = 6
EXIT_SERVICE = 7

_STACK_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,127}$")
_PROFILE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_REGION_PATTERN = re.compile(r"^[a-z]{2}(?:-gov)?-[a-z]+-\d+$")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise QueryValidationError(message)


def build_parser() -> argparse.ArgumentParser:
    """Build a parser that exposes no arbitrary SQL or output controls."""
    parser = _ArgumentParser(
        description=(
            "Run one approved environmental query against an approved stack."
        )
    )
    parser.add_argument("--stack-name", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--region", required=True)
    subparsers = parser.add_subparsers(dest="query_name", required=True)
    for name in APPROVED_QUERIES:
        command = subparsers.add_parser(name)
        command.add_argument("--event-date", required=True)
        command.add_argument(
            "--limit",
            type=int,
            default=DEFAULT_ROW_LIMIT,
        )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    adapter_factory: Callable[..., Any] = AnalyticsAwsAdapter,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Validate locally, discover deployment outputs, and run one query."""
    output = stdout if stdout is not None else sys.stdout
    errors = stderr if stderr is not None else sys.stderr
    try:
        arguments = build_parser().parse_args(argv)
        _validate_operator_context(
            arguments.stack_name,
            arguments.profile,
            arguments.region,
        )
        validate_event_date(arguments.event_date)
        validate_row_limit(arguments.limit)
    except (QueryValidationError, ValueError) as exc:
        _print_error(errors, str(exc))
        return EXIT_USAGE

    adapter = adapter_factory(
        profile_name=arguments.profile,
        region_name=arguments.region,
    )
    try:
        deployment = adapter.discover_deployment(arguments.stack_name)
        query = render_query(
            arguments.query_name,
            database_name=deployment.database_name,
            table_name=deployment.table_name,
            event_date=arguments.event_date,
            row_limit=arguments.limit,
        )
        execution_id = adapter.start_query(query, deployment)
        adapter.wait_for_query(execution_id)
        results = adapter.get_results(
            execution_id,
            row_limit=arguments.limit,
        )
    except StackDiscoveryError as exc:
        _print_error(errors, str(exc))
        return EXIT_STACK
    except QueryFailedError as exc:
        _print_error(errors, str(exc))
        return EXIT_QUERY_FAILED
    except QueryCancelledError as exc:
        _print_error(errors, str(exc))
        return EXIT_QUERY_CANCELLED
    except QueryTimeoutError as exc:
        _print_error(errors, str(exc))
        return EXIT_TIMEOUT
    except (QueryServiceError, AnalyticsAdapterError, QueryValidationError) as exc:
        _print_error(errors, str(exc))
        return EXIT_SERVICE

    rendered = {
        "columns": list(results.columns),
        "query": arguments.query_name,
        "rows": [list(row) for row in results.rows],
    }
    output.write(
        json.dumps(rendered, sort_keys=True, separators=(",", ":")) + "\n"
    )
    return EXIT_SUCCESS


def _validate_operator_context(
    stack_name: str,
    profile_name: str,
    region_name: str,
) -> None:
    if not _STACK_PATTERN.fullmatch(stack_name):
        raise QueryValidationError("stack name is invalid")
    if not _PROFILE_PATTERN.fullmatch(profile_name):
        raise QueryValidationError("AWS profile name is invalid")
    if not _REGION_PATTERN.fullmatch(region_name):
        raise QueryValidationError("AWS region is invalid")


def _print_error(stream: TextIO, message: str) -> None:
    stream.write(f"error: {message}\n")


if __name__ == "__main__":
    raise SystemExit(main())
