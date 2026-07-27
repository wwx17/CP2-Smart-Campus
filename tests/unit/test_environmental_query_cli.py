"""Tests for the local environmental Athena CLI."""

from __future__ import annotations

from io import StringIO
import json
import unittest
from unittest.mock import Mock

from analytics.athena.aws_adapter import (
    AnalyticsDeployment,
    AthenaResults,
    QueryCancelledError,
    QueryFailedError,
    QueryTimeoutError,
    StackDiscoveryError,
)
from analytics.athena.query_environmental import (
    EXIT_QUERY_CANCELLED,
    EXIT_QUERY_FAILED,
    EXIT_STACK,
    EXIT_SUCCESS,
    EXIT_TIMEOUT,
    EXIT_USAGE,
    main,
)

BASE_ARGUMENTS = [
    "--stack-name",
    "smart-campus-dev",
    "--profile",
    "approved-profile",
    "--region",
    "ap-southeast-1",
]


class EnvironmentalQueryCliTests(unittest.TestCase):
    def _successful_adapter(self) -> Mock:
        adapter = Mock()
        adapter.discover_deployment.return_value = AnalyticsDeployment(
            database_name="smart_campus_dev_analytics",
            table_name="environmental_events",
            workgroup_name="smart-campus-dev-environmental-analytics",
        )
        adapter.start_query.return_value = "execution-123"
        adapter.get_results.return_value = AthenaResults(
            columns=("event_date", "event_count"),
            rows=(("2026-07-24", "2"),),
        )
        return adapter

    def test_success_prints_deterministic_metadata_ordered_json(self) -> None:
        adapter = self._successful_adapter()
        factory = Mock(return_value=adapter)
        stdout = StringIO()
        stderr = StringIO()

        exit_code = main(
            BASE_ARGUMENTS
            + [
                "count-by-date",
                "--event-date",
                "2026-07-24",
                "--limit",
                "10",
            ],
            adapter_factory=factory,
            stdout=stdout,
            stderr=stderr,
        )

        self.assertEqual(exit_code, EXIT_SUCCESS)
        self.assertEqual(stderr.getvalue(), "")
        parsed = json.loads(stdout.getvalue())
        self.assertEqual(
            parsed,
            {
                "columns": ["event_date", "event_count"],
                "query": "count-by-date",
                "rows": [["2026-07-24", "2"]],
            },
        )
        self.assertEqual(
            stdout.getvalue(),
            json.dumps(
                parsed,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n",
        )
        factory.assert_called_once_with(
            profile_name="approved-profile",
            region_name="ap-southeast-1",
        )
        query = adapter.start_query.call_args.args[0]
        self.assertTrue(query.startswith("SELECT "))
        self.assertIn("WHERE event_date = '2026-07-24'", query)
        self.assertTrue(query.endswith("LIMIT 10"))
        adapter.get_results.assert_called_once_with(
            "execution-123",
            row_limit=10,
        )

    def test_all_four_commands_are_selectable_only_from_allowlist(self) -> None:
        for command in (
            "count-by-date",
            "daily-average",
            "location-summary",
            "threshold-breaches",
        ):
            adapter = self._successful_adapter()
            with self.subTest(command=command):
                result = main(
                    BASE_ARGUMENTS
                    + [command, "--event-date", "2026-07-24"],
                    adapter_factory=Mock(return_value=adapter),
                    stdout=StringIO(),
                    stderr=StringIO(),
                )
                self.assertEqual(result, EXIT_SUCCESS)

    def test_invalid_date_and_limit_fail_before_adapter_creation(self) -> None:
        cases = (
            ["count-by-date", "--event-date", "2026-02-30"],
            [
                "count-by-date",
                "--event-date",
                "2026-07-24",
                "--limit",
                "101",
            ],
        )
        for suffix in cases:
            factory = Mock()
            with self.subTest(suffix=suffix):
                exit_code = main(
                    BASE_ARGUMENTS + suffix,
                    adapter_factory=factory,
                    stdout=StringIO(),
                    stderr=StringIO(),
                )
                self.assertEqual(exit_code, EXIT_USAGE)
                factory.assert_not_called()

    def test_arbitrary_sql_and_output_location_are_not_accepted(self) -> None:
        cases = (
            [
                "select-anything",
                "--event-date",
                "2026-07-24",
                "--sql",
                "SELECT * FROM secrets",
            ],
            [
                "count-by-date",
                "--event-date",
                "2026-07-24",
                "--output-location",
                "s3://other-bucket/",
            ],
        )
        for suffix in cases:
            factory = Mock()
            with self.subTest(suffix=suffix):
                exit_code = main(
                    BASE_ARGUMENTS + suffix,
                    adapter_factory=factory,
                    stdout=StringIO(),
                    stderr=StringIO(),
                )
                self.assertEqual(exit_code, EXIT_USAGE)
                factory.assert_not_called()

    def test_missing_confirmed_context_fails_before_adapter(self) -> None:
        factory = Mock()
        exit_code = main(
            [
                "--stack-name",
                "smart-campus-dev",
                "count-by-date",
                "--event-date",
                "2026-07-24",
            ],
            adapter_factory=factory,
            stdout=StringIO(),
            stderr=StringIO(),
        )
        self.assertEqual(exit_code, EXIT_USAGE)
        factory.assert_not_called()

    def test_operational_failures_have_stable_exit_codes(self) -> None:
        cases = (
            (StackDiscoveryError("missing"), EXIT_STACK),
            (QueryFailedError("failed"), EXIT_QUERY_FAILED),
            (QueryCancelledError("cancelled"), EXIT_QUERY_CANCELLED),
            (QueryTimeoutError("timeout"), EXIT_TIMEOUT),
        )
        for exception, expected in cases:
            adapter = self._successful_adapter()
            if isinstance(exception, StackDiscoveryError):
                adapter.discover_deployment.side_effect = exception
            else:
                adapter.wait_for_query.side_effect = exception
            with self.subTest(exception=exception):
                exit_code = main(
                    BASE_ARGUMENTS
                    + [
                        "count-by-date",
                        "--event-date",
                        "2026-07-24",
                    ],
                    adapter_factory=Mock(return_value=adapter),
                    stdout=StringIO(),
                    stderr=StringIO(),
                )
                self.assertEqual(exit_code, expected)


if __name__ == "__main__":
    unittest.main()
