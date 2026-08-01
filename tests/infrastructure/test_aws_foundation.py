"""Structural tests for HTTP ingestion and EventBridge publication."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tomllib
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"
DEV_CONFIG_PATH = (
    PROJECT_ROOT / "infrastructure" / "environments" / "dev.example.json"
)
FIXTURE_ROOT = PROJECT_ROOT / "tests" / "fixtures" / "sam"


class AwsIngestionInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.dev_config = json.loads(
            DEV_CONFIG_PATH.read_text(encoding="utf-8")
        )
        cls.resources = cls.template["Resources"]
        cls.api = cls.resources["IngestionHttpApi"]
        cls.function = cls.resources["IngestionFunction"]
        cls.event_bus = cls.resources["IngestionEventBus"]

    def test_template_declares_cloudformation_and_sam_versions(self) -> None:
        self.assertEqual(
            self.template["AWSTemplateFormatVersion"],
            "2010-09-09",
        )
        self.assertEqual(
            self.template["Transform"],
            "AWS::Serverless-2016-10-31",
        )

    def test_template_parameters_match_safe_development_config(self) -> None:
        parameters = self.template["Parameters"]

        self.assertEqual(
            set(parameters),
            {
                "ProjectName",
                "EnvironmentName",
                "EnableQuickSight",
                "QuickSightNamespace",
                "QuickSightPrincipalName",
                "AlertEmailEndpoint",
            },
        )
        self.assertEqual(set(self.dev_config), set(parameters))
        self.assertEqual(self.dev_config["ProjectName"], "smart-campus")
        self.assertEqual(self.dev_config["EnvironmentName"], "dev")
        self.assertEqual(self.dev_config["EnableQuickSight"], "false")
        self.assertEqual(self.dev_config["QuickSightNamespace"], "")
        self.assertEqual(self.dev_config["QuickSightPrincipalName"], "")
        self.assertEqual(self.dev_config["AlertEmailEndpoint"], "")

    def test_template_contains_only_approved_increment_resources(self) -> None:
        self.assertEqual(
            set(self.resources),
            {
                "IngestionEventBus",
                "IngestionHttpApi",
                "IngestionFunction",
                "EnvironmentalRoutingRule",
                "EnergyMeterRoutingRule",
                "HvacRoutingRule",
                "AccessControlRoutingRule",
                "RoomBookingRoutingRule",
                "RawEventsBucket",
                "EnvironmentalArchiveFunction",
                "EnvironmentalArchiveInvokePermission",
                "EnvironmentalStateTable",
                "EnvironmentalStateFunction",
                "EnvironmentalStateInvokePermission",
                "EnvironmentalAlertsTopic",
                "EnvironmentalAlertEmailSubscription",
                "EnvironmentalAlertFunction",
                "EnvironmentalAlertInvokePermission",
                "EnvironmentalAnalyticsDatabase",
                "EnvironmentalEventsTable",
                "AthenaQueryResultsBucket",
                "EnvironmentalAnalyticsWorkGroup",
                "EnvironmentalQuickSightDataSource",
                "EnvironmentalQuickSightDataSet",
            },
        )
        self.assertEqual(
            self.api["Type"],
            "AWS::Serverless::HttpApi",
        )
        self.assertEqual(
            self.function["Type"],
            "AWS::Serverless::Function",
        )
        self.assertEqual(
            self.event_bus["Type"],
            "AWS::Events::EventBus",
        )

    def test_http_api_is_minimal_and_unauthenticated(self) -> None:
        properties = self.api["Properties"]

        self.assertEqual(properties["StageName"], "$default")
        self.assertEqual(
            properties["Tags"],
            {
                "Project": {"Ref": "ProjectName"},
                "Environment": {"Ref": "EnvironmentName"},
            },
        )
        for absent_property in (
            "Auth",
            "CorsConfiguration",
            "AccessLogSettings",
            "Domain",
        ):
            self.assertNotIn(absent_property, properties)

    def test_function_runtime_packaging_and_limits_are_minimal(self) -> None:
        properties = self.function["Properties"]

        self.assertEqual(properties["CodeUri"], ".")
        self.assertEqual(
            properties["Handler"],
            "src.ingestion.handler.lambda_handler",
        )
        self.assertEqual(properties["Runtime"], "python3.12")
        self.assertEqual(properties["Architectures"], ["x86_64"])
        self.assertEqual(properties["MemorySize"], 256)
        self.assertEqual(properties["Timeout"], 30)
        self.assertEqual(
            properties["Environment"],
            {
                "Variables": {
                    "LOG_LEVEL": "INFO",
                    "EVENT_BUS_NAME": {"Ref": "IngestionEventBus"},
                }
            },
        )

    def test_function_has_exact_post_events_http_route(self) -> None:
        events = self.function["Properties"]["Events"]

        self.assertEqual(set(events), {"PostEvents"})
        self.assertEqual(events["PostEvents"]["Type"], "HttpApi")
        self.assertEqual(
            events["PostEvents"]["Properties"],
            {
                "ApiId": {"Ref": "IngestionHttpApi"},
                "Path": "/events",
                "Method": "POST",
                "PayloadFormatVersion": "2.0",
            },
        )

    def test_function_has_no_network_or_async_invocation_config(
        self,
    ) -> None:
        properties = self.function["Properties"]

        for absent_property in (
            "Role",
            "VpcConfig",
            "FileSystemConfigs",
            "DeadLetterQueue",
            "EventInvokeConfig",
        ):
            self.assertNotIn(absent_property, properties)

    def test_event_bus_name_and_tags_are_project_scoped(self) -> None:
        properties = self.event_bus["Properties"]

        self.assertEqual(
            properties["Name"],
            {"Fn::Sub": "${ProjectName}-${EnvironmentName}-ingestion"},
        )
        self.assertEqual(
            properties["Tags"],
            [
                {"Key": "Project", "Value": {"Ref": "ProjectName"}},
                {
                    "Key": "Environment",
                    "Value": {"Ref": "EnvironmentName"},
                },
            ],
        )

    def test_iam_allows_only_put_events_on_custom_bus_arn(self) -> None:
        policies = self.function["Properties"]["Policies"]

        self.assertEqual(
            policies,
            [
                {
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "events:PutEvents",
                            "Resource": {
                                "Fn::GetAtt": [
                                    "IngestionEventBus",
                                    "Arn",
                                ]
                            },
                        }
                    ]
                }
            ],
        )

    def test_no_unapproved_downstream_resources(self) -> None:
        forbidden_fragments = ("IAM::",)
        resource_types = {
            resource["Type"] for resource in self.resources.values()
        }

        for fragment in forbidden_fragments:
            with self.subTest(fragment=fragment):
                self.assertTrue(
                    all(fragment not in value for value in resource_types)
                )

    def test_sam_fixtures_are_http_api_v2_post_events(self) -> None:
        fixture_paths = sorted(FIXTURE_ROOT.glob("post-events-*.json"))

        self.assertEqual(len(fixture_paths), 3)
        for fixture_path in fixture_paths:
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            with self.subTest(fixture_path=fixture_path):
                self.assertEqual(fixture["version"], "2.0")
                self.assertEqual(fixture["routeKey"], "POST /events")
                self.assertEqual(fixture["rawPath"], "/events")
                self.assertIsInstance(fixture["body"], str)
                self.assertIsInstance(fixture["isBase64Encoded"], bool)

    def test_environment_example_contains_no_credential_like_data(self) -> None:
        serialized = json.dumps(self.dev_config).lower()
        prohibited_terms = (
            "access_key",
            "secret_key",
            "session_token",
            "password",
            "private_key",
            "account_id",
            "profile",
        )

        for term in prohibited_terms:
            with self.subTest(term=term):
                self.assertNotIn(term, serialized)
        self.assertNotRegex(
            json.dumps(self.dev_config),
            r"(?:AKIA|ASIA)[A-Z0-9]{16}",
        )

    def test_sam_generated_artifacts_are_ignored(self) -> None:
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")

        self.assertRegex(gitignore, r"(?m)^\.aws-sam/$")
        self.assertRegex(gitignore, r"(?m)^samconfig\.toml$")

    def test_simulator_remains_independent_from_aws_and_ingestion(self) -> None:
        prohibited_import = re.compile(
            r"^\s*(?:from|import)\s+"
            r"(?:boto3|botocore|requests|urllib|http\.client|socket|src)\b",
            re.MULTILINE,
        )

        for source_file in (PROJECT_ROOT / "simulator").rglob("*.py"):
            with self.subTest(source_file=source_file):
                source = source_file.read_text(encoding="utf-8")
                self.assertIsNone(prohibited_import.search(source))

    def test_simulator_has_no_base_aws_runtime_dependency(self) -> None:
        with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
            project_metadata = tomllib.load(file)

        self.assertEqual(project_metadata["project"]["dependencies"], [])
        self.assertEqual(
            project_metadata["project"]["optional-dependencies"],
            {
                "analytics": ["boto3==1.43.50"],
                "verification": ["boto3==1.43.50"],
            },
        )


if __name__ == "__main__":
    unittest.main()
