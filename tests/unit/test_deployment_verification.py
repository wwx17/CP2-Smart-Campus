"""Tests for the explicitly confirmed cloud verification orchestrator."""

from __future__ import annotations

from datetime import UTC, datetime
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from analytics.athena.aws_adapter import AnalyticsDeployment
from operations.aws_adapter import DeploymentMetadata, HttpResult
from operations.verify_deployment import (
    EXIT_CONFIRMATION,
    EXIT_SUCCESS,
    main,
)
from operations.verification_events import create_verification_events

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_ARGS = [
    "--stack-name",
    "smart-campus-dev",
    "--profile",
    "approved-profile",
    "--region",
    "ap-southeast-1",
]
RUN_ID = "verify-0123456789abcdef"
START = datetime(2026, 7, 28, 1, 2, 3, tzinfo=UTC)


class DeploymentVerificationTests(unittest.TestCase):
    def _adapter(self) -> Mock:
        adapter = Mock()
        adapter.discover.return_value = DeploymentMetadata(
            stack_name="smart-campus-dev",
            stack_status="CREATE_COMPLETE",
            stack_timestamp=START,
            quicksight_enabled=False,
            resources={
                "IngestionHttpApi": "api123",
                "RawEventsBucket": "generated-bucket",
                "EnvironmentalStateTable": "generated-table",
                "EnvironmentalAlertFunction": "generated-alert",
            },
            analytics=AnalyticsDeployment(
                "smart_campus_dev_analytics",
                "environmental_events",
                "smart-campus-dev-environmental-analytics",
            ),
        )
        adapter.count_by_date.side_effect = [10, 12]
        events = create_verification_events(RUN_ID, start_time=START)
        adapter.post.side_effect = [
            HttpResult(400, {"accepted": False}),
            HttpResult(400, {"accepted": False}),
            HttpResult(
                200,
                {
                    "accepted": True,
                    "pipeline_stage": "eventbridge",
                    "event_id": events.normal["event_id"],
                },
            ),
            HttpResult(
                200,
                {
                    "accepted": True,
                    "pipeline_stage": "eventbridge",
                    "event_id": events.breach["event_id"],
                },
            ),
        ]
        adapter.read_object.side_effect = [events.normal, events.breach]
        adapter.read_state.return_value = {
            "event_id": {"S": events.breach["event_id"]},
            "event_json": {
                "S": json.dumps(
                    events.breach,
                    sort_keys=True,
                    separators=(",", ":"),
                )
            },
        }
        adapter.alert_was_published.return_value = True
        return adapter

    def test_no_adapter_or_http_is_created_without_confirmation(self) -> None:
        factory = Mock()
        result = main(
            BASE_ARGS,
            adapter_factory=factory,
            stdout=StringIO(),
            stderr=StringIO(),
        )
        self.assertEqual(result, EXIT_CONFIRMATION)
        factory.assert_not_called()

    def test_success_uses_only_discovered_resources_and_bounded_controls(
        self,
    ) -> None:
        adapter = self._adapter()
        output = StringIO()
        result = main(
            [
                "--confirm-aws-verification",
                *BASE_ARGS,
                "--project-version",
                "v0.16-quicksight-foundation",
                "--timeout-seconds",
                "60",
                "--poll-interval-seconds",
                "2",
            ],
            adapter_factory=Mock(return_value=adapter),
            run_id_factory=lambda: RUN_ID,
            now=lambda: START,
            project_root=PROJECT_ROOT,
            monotonic=Mock(return_value=0.0),
            sleep=Mock(),
            stdout=output,
            stderr=StringIO(),
        )
        self.assertEqual(result, EXIT_SUCCESS)
        self.assertIn("run_id: verify-", output.getvalue())
        self.assertIn("stack_name: smart-campus-dev", output.getvalue())
        self.assertIn("stack_status: CREATE_COMPLETE", output.getvalue())
        self.assertIn(
            "project_version: v0.16-quicksight-foundation",
            output.getvalue(),
        )
        self.assertEqual(adapter.post.call_count, 4)
        self.assertEqual(adapter.count_by_date.call_count, 2)

    def test_cli_exposes_no_resource_or_sql_override(self) -> None:
        for option in (
            "--endpoint",
            "--bucket",
            "--table",
            "--topic",
            "--arn",
            "--sql",
            "--output-location",
        ):
            factory = Mock()
            result = main(
                [
                    "--confirm-aws-verification",
                    *BASE_ARGS,
                    option,
                    "unapproved",
                ],
                adapter_factory=factory,
                stdout=StringIO(),
                stderr=StringIO(),
            )
            with self.subTest(option=option):
                self.assertEqual(result, 2)
                factory.assert_not_called()

    def test_optional_evidence_report_contains_current_tag_and_timings(
        self,
    ) -> None:
        adapter = self._adapter()
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "verify-report.json"
            with patch(
                "operations.verify_deployment.git_version",
                return_value="v0.18-cp2-final",
            ):
                result = main(
                    [
                        "--confirm-aws-verification",
                        *BASE_ARGS,
                        "--evidence-report",
                        str(report_path),
                    ],
                    adapter_factory=Mock(return_value=adapter),
                    run_id_factory=lambda: RUN_ID,
                    now=lambda: START,
                    project_root=PROJECT_ROOT,
                    monotonic=Mock(return_value=0.0),
                    sleep=Mock(),
                    stdout=StringIO(),
                    stderr=StringIO(),
                )
            report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(result, EXIT_SUCCESS)
        self.assertEqual(
            report["milestone_tag"],
            "v0.18-cp2-final",
        )
        self.assertEqual(report["run_id"], RUN_ID)
        self.assertEqual(
            report["report_type"],
            "deployed_integration_verification",
        )
        self.assertIn("s3_archive_latency_ms", report["metrics"])


if __name__ == "__main__":
    unittest.main()
