"""Tests for the lazy CloudFormation and Athena adapter."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import Mock, patch

from analytics.athena.aws_adapter import (
    AnalyticsAwsAdapter,
    AnalyticsDeployment,
    QueryCancelledError,
    QueryFailedError,
    QueryServiceError,
    QueryTimeoutError,
    StackDiscoveryError,
)


def _stack_response(
    *,
    status: str = "UPDATE_COMPLETE",
    outputs: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    if outputs is None:
        outputs = [
            {
                "OutputKey": "EnvironmentalAnalyticsDatabaseName",
                "OutputValue": "smart_campus_dev_analytics",
            },
            {
                "OutputKey": "EnvironmentalEventsTableName",
                "OutputValue": "environmental_events",
            },
            {
                "OutputKey": "EnvironmentalAnalyticsWorkGroupName",
                "OutputValue": "smart-campus-dev-environmental-analytics",
            },
        ]
    return {"Stacks": [{"StackStatus": status, "Outputs": outputs}]}


class AthenaAdapterTests(unittest.TestCase):
    def test_session_and_clients_are_lazy_and_cached(self) -> None:
        cloudformation = Mock()
        cloudformation.describe_stacks.return_value = _stack_response()
        athena = Mock()
        session = Mock()
        session.client.side_effect = (
            lambda name: cloudformation if name == "cloudformation" else athena
        )
        factory = Mock(return_value=session)
        adapter = AnalyticsAwsAdapter(
            profile_name="approved-profile",
            region_name="ap-southeast-1",
            session_factory=factory,
        )

        factory.assert_not_called()
        adapter.discover_deployment("smart-campus-dev")
        adapter.discover_deployment("smart-campus-dev")

        factory.assert_called_once_with(
            profile_name="approved-profile",
            region_name="ap-southeast-1",
        )
        session.client.assert_called_once_with("cloudformation")

    def test_import_does_not_require_boto3(self) -> None:
        with patch.dict(sys.modules, {"boto3": None}):
            adapter = AnalyticsAwsAdapter(
                profile_name="profile",
                region_name="ap-southeast-1",
            )
        self.assertIsNotNone(adapter)

    def test_stack_discovery_uses_exact_name_and_outputs(self) -> None:
        cloudformation = Mock()
        cloudformation.describe_stacks.return_value = _stack_response()
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            cloudformation_client=cloudformation,
        )

        deployment = adapter.discover_deployment("smart-campus-dev")

        cloudformation.describe_stacks.assert_called_once_with(
            StackName="smart-campus-dev"
        )
        self.assertEqual(
            deployment,
            AnalyticsDeployment(
                database_name="smart_campus_dev_analytics",
                table_name="environmental_events",
                workgroup_name=(
                    "smart-campus-dev-environmental-analytics"
                ),
            ),
        )

    def test_unavailable_or_malformed_stack_fails_safely(self) -> None:
        responses = (
            {},
            {"Stacks": []},
            _stack_response(status="UPDATE_IN_PROGRESS"),
            _stack_response(outputs=[]),
            _stack_response(
                outputs=[
                    {
                        "OutputKey": (
                            "EnvironmentalAnalyticsDatabaseName"
                        ),
                        "OutputValue": "database",
                    },
                    {
                        "OutputKey": (
                            "EnvironmentalAnalyticsDatabaseName"
                        ),
                        "OutputValue": "duplicate",
                    },
                ]
            ),
            _stack_response(
                outputs=[
                    {
                        "OutputKey": (
                            "EnvironmentalAnalyticsDatabaseName"
                        ),
                        "OutputValue": "database",
                    },
                    {
                        "OutputKey": "EnvironmentalEventsTableName",
                        "OutputValue": "table",
                    },
                    {
                        "OutputKey": (
                            "EnvironmentalAnalyticsWorkGroupName"
                        ),
                        "OutputValue": "invalid workgroup",
                    },
                ]
            ),
        )
        for response in responses:
            client = Mock()
            client.describe_stacks.return_value = response
            adapter = AnalyticsAwsAdapter(
                profile_name="profile",
                region_name="ap-southeast-1",
                cloudformation_client=client,
            )
            with self.subTest(response=response):
                with self.assertRaises(StackDiscoveryError):
                    adapter.discover_deployment("smart-campus-dev")

        client = Mock()
        client.describe_stacks.side_effect = RuntimeError("raw SDK detail")
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            cloudformation_client=client,
        )
        with self.assertRaises(StackDiscoveryError) as raised:
            adapter.discover_deployment("smart-campus-dev")
        self.assertNotIn("raw SDK detail", str(raised.exception))

    def test_start_query_uses_workgroup_without_result_configuration(
        self,
    ) -> None:
        athena = Mock()
        athena.start_query_execution.return_value = {
            "QueryExecutionId": "execution-123"
        }
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            athena_client=athena,
        )
        deployment = AnalyticsDeployment(
            database_name="smart_campus_dev_analytics",
            table_name="environmental_events",
            workgroup_name="approved-workgroup",
        )

        execution_id = adapter.start_query("SELECT 1", deployment)

        self.assertEqual(execution_id, "execution-123")
        athena.start_query_execution.assert_called_once_with(
            QueryString="SELECT 1",
            QueryExecutionContext={
                "Database": "smart_campus_dev_analytics"
            },
            WorkGroup="approved-workgroup",
        )
        self.assertNotIn(
            "ResultConfiguration",
            athena.start_query_execution.call_args.kwargs,
        )

    def test_polling_handles_queued_running_then_success(self) -> None:
        athena = Mock()
        athena.get_query_execution.side_effect = [
            {"QueryExecution": {"Status": {"State": "QUEUED"}}},
            {"QueryExecution": {"Status": {"State": "RUNNING"}}},
            {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}},
        ]
        sleep = Mock()
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            athena_client=athena,
        )

        adapter.wait_for_query(
            "execution-123",
            monotonic=Mock(return_value=0.0),
            sleep=sleep,
        )

        self.assertEqual(athena.get_query_execution.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_failed_and_cancelled_states_are_distinct(self) -> None:
        cases = (
            ("FAILED", QueryFailedError),
            ("CANCELLED", QueryCancelledError),
        )
        for state, exception_type in cases:
            athena = Mock()
            athena.get_query_execution.return_value = {
                "QueryExecution": {
                    "Status": {
                        "State": state,
                        "StateChangeReason": f"{state} safely",
                    }
                }
            }
            adapter = AnalyticsAwsAdapter(
                profile_name="profile",
                region_name="ap-southeast-1",
                athena_client=athena,
            )
            with self.subTest(state=state):
                with self.assertRaises(exception_type):
                    adapter.wait_for_query("execution-123")

    def test_unknown_or_malformed_state_is_rejected(self) -> None:
        for response in (
            {"QueryExecution": {"Status": {"State": "UNKNOWN"}}},
            {},
        ):
            athena = Mock()
            athena.get_query_execution.return_value = response
            adapter = AnalyticsAwsAdapter(
                profile_name="profile",
                region_name="ap-southeast-1",
                athena_client=athena,
            )
            with self.subTest(response=response):
                with self.assertRaises(QueryServiceError):
                    adapter.wait_for_query("execution-123")

    def test_timeout_attempts_one_best_effort_cancellation(self) -> None:
        athena = Mock()
        athena.get_query_execution.return_value = {
            "QueryExecution": {"Status": {"State": "RUNNING"}}
        }
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            athena_client=athena,
        )

        with self.assertRaises(QueryTimeoutError):
            adapter.wait_for_query(
                "execution-123",
                timeout_seconds=60,
                monotonic=Mock(side_effect=[0.0, 61.0]),
                sleep=Mock(),
            )

        athena.stop_query_execution.assert_called_once_with(
            QueryExecutionId="execution-123"
        )

    def test_results_use_metadata_order_and_are_strictly_bounded(self) -> None:
        athena = Mock()
        athena.get_query_results.return_value = {
            "ResultSet": {
                "ResultSetMetadata": {
                    "ColumnInfo": [
                        {"Name": "second"},
                        {"Name": "first"},
                    ]
                },
                "Rows": [
                    {
                        "Data": [
                            {"VarCharValue": "second"},
                            {"VarCharValue": "first"},
                        ]
                    },
                    {
                        "Data": [
                            {"VarCharValue": "b"},
                            {"VarCharValue": "a"},
                        ]
                    },
                    {"Data": [{"VarCharValue": "d"}, {}]},
                ],
            },
            "NextToken": "must-not-be-followed",
        }
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            athena_client=athena,
        )

        results = adapter.get_results("execution-123", row_limit=1)

        athena.get_query_results.assert_called_once_with(
            QueryExecutionId="execution-123",
            MaxResults=2,
        )
        self.assertEqual(results.columns, ("second", "first"))
        self.assertEqual(results.rows, (("b", "a"),))

    def test_malformed_results_are_rejected(self) -> None:
        athena = Mock()
        athena.get_query_results.return_value = {}
        adapter = AnalyticsAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            athena_client=athena,
        )
        with self.assertRaises(QueryServiceError):
            adapter.get_results("execution-123", row_limit=10)


if __name__ == "__main__":
    unittest.main()
