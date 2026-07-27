"""Tests for the lazy deployment verification service boundary."""

from __future__ import annotations

from datetime import UTC, datetime
import sys
import unittest
from unittest.mock import Mock, patch

from operations.aws_adapter import (
    MAX_RESOURCE_PAGES,
    VerificationAwsAdapter,
    VerificationServiceError,
)


def stack_response(enabled: str = "false") -> dict[str, object]:
    return {
        "Stacks": [
            {
                "StackStatus": "CREATE_COMPLETE",
                "CreationTime": datetime(2026, 7, 28, tzinfo=UTC),
                "Parameters": [
                    {
                        "ParameterKey": "EnableQuickSight",
                        "ParameterValue": enabled,
                    }
                ],
                "Outputs": [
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
                ],
            }
        ]
    }


def resource_response(include_quicksight: bool = False) -> dict[str, object]:
    logical_ids = [
        "IngestionHttpApi",
        "RawEventsBucket",
        "EnvironmentalStateTable",
        "EnvironmentalAlertFunction",
        "EnvironmentalAnalyticsDatabase",
        "EnvironmentalEventsTable",
        "EnvironmentalAnalyticsWorkGroup",
    ]
    if include_quicksight:
        logical_ids += [
            "EnvironmentalQuickSightDataSource",
            "EnvironmentalQuickSightDataSet",
        ]
    return {
        "StackResourceSummaries": [
            {
                "LogicalResourceId": logical_id,
                "PhysicalResourceId": f"physical-{logical_id}",
                "ResourceStatus": "CREATE_COMPLETE",
            }
            for logical_id in logical_ids
        ]
    }


class DeploymentAwsAdapterTests(unittest.TestCase):
    def test_constructor_is_lazy_and_import_needs_no_boto3(self) -> None:
        factory = Mock()
        with patch.dict(sys.modules, {"boto3": None}):
            adapter = VerificationAwsAdapter(
                profile_name="profile",
                region_name="ap-southeast-1",
                session_factory=factory,
            )
        factory.assert_not_called()
        self.assertIsNotNone(adapter)

    def test_discovery_uses_only_named_stack_and_validates_quicksight(self) -> None:
        cloudformation = Mock()
        cloudformation.describe_stacks.return_value = stack_response("true")
        cloudformation.list_stack_resources.return_value = resource_response(
            include_quicksight=True
        )
        adapter = VerificationAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            clients={"cloudformation": cloudformation},
        )

        deployment = adapter.discover("smart-campus-dev")

        self.assertTrue(deployment.quicksight_enabled)
        cloudformation.describe_stacks.assert_called_once_with(
            StackName="smart-campus-dev"
        )
        cloudformation.list_stack_resources.assert_called_once_with(
            StackName="smart-campus-dev"
        )

    def test_resource_pagination_is_strictly_bounded(self) -> None:
        cloudformation = Mock()
        cloudformation.describe_stacks.return_value = stack_response()
        cloudformation.list_stack_resources.return_value = {
            "StackResourceSummaries": [],
            "NextToken": "again",
        }
        adapter = VerificationAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            clients={"cloudformation": cloudformation},
        )
        with self.assertRaises(VerificationServiceError):
            adapter.discover("smart-campus-dev")
        self.assertEqual(
            cloudformation.list_stack_resources.call_count,
            MAX_RESOURCE_PAGES,
        )

    def test_athena_uses_allowlisted_date_query_and_no_result_override(
        self,
    ) -> None:
        athena = Mock()
        athena.start_query_execution.return_value = {
            "QueryExecutionId": "query-1"
        }
        athena.get_query_execution.return_value = {
            "QueryExecution": {"Status": {"State": "SUCCEEDED"}}
        }
        athena.get_query_results.return_value = {
            "ResultSet": {
                "Rows": [
                    {
                        "Data": [
                            {"VarCharValue": "event_date"},
                            {"VarCharValue": "event_count"},
                        ]
                    },
                    {
                        "Data": [
                            {"VarCharValue": "2026-07-28"},
                            {"VarCharValue": "2"},
                        ]
                    },
                ]
            }
        }
        adapter = VerificationAwsAdapter(
            profile_name="profile",
            region_name="ap-southeast-1",
            clients={"athena": athena},
        )
        deployment = __import__(
            "analytics.athena.aws_adapter",
            fromlist=["AnalyticsDeployment"],
        ).AnalyticsDeployment(
            "smart_campus_dev_analytics",
            "environmental_events",
            "approved-workgroup",
        )

        count = adapter.count_by_date(
            deployment,
            "2026-07-28",
            timeout_seconds=30,
            poll_interval_seconds=1,
        )

        self.assertEqual(count, 2)
        kwargs = athena.start_query_execution.call_args.kwargs
        self.assertIn("WHERE event_date = '2026-07-28'", kwargs["QueryString"])
        self.assertEqual(kwargs["WorkGroup"], "approved-workgroup")
        self.assertNotIn("ResultConfiguration", kwargs)


if __name__ == "__main__":
    unittest.main()
