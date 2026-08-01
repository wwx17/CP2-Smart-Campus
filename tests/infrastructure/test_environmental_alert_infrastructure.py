"""Structural tests for environmental EventBridge-to-SNS alerting."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"


class EnvironmentalAlertInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.topic = cls.resources["EnvironmentalAlertsTopic"]
        cls.subscription = cls.resources[
            "EnvironmentalAlertEmailSubscription"
        ]
        cls.function = cls.resources["EnvironmentalAlertFunction"]
        cls.permission = cls.resources[
            "EnvironmentalAlertInvokePermission"
        ]
        cls.rule = cls.resources["EnvironmentalRoutingRule"]

    def test_exactly_one_named_topic_exists(self) -> None:
        topics = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::SNS::Topic"
        ]
        self.assertEqual(topics, [self.topic])
        self.assertEqual(
            self.topic["Properties"]["TopicName"],
            {
                "Fn::Sub": (
                    "${ProjectName}-${EnvironmentName}-"
                    "environmental-alerts"
                )
            },
        )
        self.assertNotIn("Subscription", self.topic["Properties"])

    def test_email_subscription_is_optional_and_uses_existing_topic(
        self,
    ) -> None:
        parameter = self.template["Parameters"]["AlertEmailEndpoint"]
        self.assertEqual(
            parameter,
            {
                "Type": "String",
                "Default": "",
                "NoEcho": False,
                "Description": (
                    "Optional environmental alert email endpoint; "
                    "empty creates no subscription."
                ),
            },
        )
        self.assertEqual(
            self.template["Conditions"][
                "CreateEnvironmentalAlertEmailSubscription"
            ],
            {
                "Fn::Not": [
                    {
                        "Fn::Equals": [
                            {"Ref": "AlertEmailEndpoint"},
                            "",
                        ]
                    }
                ]
            },
        )
        subscriptions = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::SNS::Subscription"
        ]
        self.assertEqual(subscriptions, [self.subscription])
        self.assertEqual(
            self.subscription,
            {
                "Type": "AWS::SNS::Subscription",
                "Condition": (
                    "CreateEnvironmentalAlertEmailSubscription"
                ),
                "Properties": {
                    "Protocol": "email",
                    "Endpoint": {"Ref": "AlertEmailEndpoint"},
                    "TopicArn": {"Ref": "EnvironmentalAlertsTopic"},
                },
            },
        )

    def test_alert_function_configuration_is_exact(self) -> None:
        properties = self.function["Properties"]
        self.assertEqual(properties["CodeUri"], ".")
        self.assertEqual(
            properties["Handler"],
            "src.alerting.environmental_alert.lambda_handler",
        )
        self.assertEqual(properties["Runtime"], "python3.12")
        self.assertEqual(properties["Architectures"], ["x86_64"])
        self.assertEqual(properties["MemorySize"], 128)
        self.assertEqual(properties["Timeout"], 10)
        self.assertEqual(
            properties["Environment"],
            {
                "Variables": {
                    "LOG_LEVEL": "INFO",
                    "ENVIRONMENTAL_ALERTS_TOPIC": {
                        "Ref": "EnvironmentalAlertsTopic"
                    },
                    "TEMPERATURE_LOW_CELSIUS": "19.0",
                    "TEMPERATURE_HIGH_CELSIUS": "28.0",
                    "HUMIDITY_LOW_PERCENT": "35.0",
                    "HUMIDITY_HIGH_PERCENT": "75.0",
                }
            },
        )
        for absent in (
            "Events",
            "Role",
            "VpcConfig",
            "DeadLetterQueue",
            "EventInvokeConfig",
        ):
            self.assertNotIn(absent, properties)

    def test_alert_iam_is_only_publish_on_topic_arn(self) -> None:
        self.assertEqual(
            self.function["Properties"]["Policies"],
            [
                {
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "sns:Publish",
                            "Resource": {
                                "Ref": "EnvironmentalAlertsTopic"
                            },
                        }
                    ]
                }
            ],
        )
        for logical_id, resource in self.resources.items():
            if (
                resource["Type"] == "AWS::Serverless::Function"
                and logical_id != "EnvironmentalAlertFunction"
            ):
                serialized = json.dumps(
                    resource["Properties"].get("Policies", [])
                )
                with self.subTest(logical_id=logical_id):
                    self.assertNotIn("sns:Publish", serialized)

    def test_environmental_rule_has_exact_three_independent_targets(
        self,
    ) -> None:
        targets = self.rule["Properties"]["Targets"]
        self.assertEqual(self.rule["Properties"]["State"], "ENABLED")
        self.assertEqual(len(targets), 3)
        self.assertEqual(
            [target["Id"] for target in targets],
            [
                "EnvironmentalArchiveFunction",
                "EnvironmentalStateFunction",
                "EnvironmentalAlertFunction",
            ],
        )
        self.assertEqual(
            targets[2],
            {
                "Id": "EnvironmentalAlertFunction",
                "Arn": {
                    "Fn::GetAtt": [
                        "EnvironmentalAlertFunction",
                        "Arn",
                    ]
                },
                "RetryPolicy": {
                    "MaximumEventAgeInSeconds": 3600,
                    "MaximumRetryAttempts": 2,
                },
            },
        )

    def test_archive_and_state_targets_and_policies_are_unchanged(self) -> None:
        targets = self.rule["Properties"]["Targets"]
        self.assertEqual(
            targets[:2],
            [
                {
                    "Id": "EnvironmentalArchiveFunction",
                    "Arn": {
                        "Fn::GetAtt": [
                            "EnvironmentalArchiveFunction",
                            "Arn",
                        ]
                    },
                    "RetryPolicy": {
                        "MaximumEventAgeInSeconds": 3600,
                        "MaximumRetryAttempts": 2,
                    },
                },
                {
                    "Id": "EnvironmentalStateFunction",
                    "Arn": {
                        "Fn::GetAtt": [
                            "EnvironmentalStateFunction",
                            "Arn",
                        ]
                    },
                    "RetryPolicy": {
                        "MaximumEventAgeInSeconds": 3600,
                        "MaximumRetryAttempts": 2,
                    },
                },
            ],
        )
        self.assertEqual(
            self.resources["EnvironmentalArchiveFunction"]["Properties"][
                "Policies"
            ][0]["Statement"][0]["Action"],
            "s3:PutObject",
        )
        self.assertEqual(
            self.resources["EnvironmentalStateFunction"]["Properties"][
                "Policies"
            ][0]["Statement"][0]["Action"],
            "dynamodb:PutItem",
        )

    def test_alert_invocation_permission_is_source_scoped(self) -> None:
        self.assertEqual(
            self.permission["Properties"],
            {
                "Action": "lambda:InvokeFunction",
                "FunctionName": {
                    "Fn::GetAtt": [
                        "EnvironmentalAlertFunction",
                        "Arn",
                    ]
                },
                "Principal": "events.amazonaws.com",
                "SourceArn": {
                    "Fn::GetAtt": [
                        "EnvironmentalRoutingRule",
                        "Arn",
                    ]
                },
            },
        )

    def test_other_four_rules_remain_disabled_and_targetless(self) -> None:
        for logical_id in (
            "EnergyMeterRoutingRule",
            "HvacRoutingRule",
            "AccessControlRoutingRule",
            "RoomBookingRoutingRule",
        ):
            properties = self.resources[logical_id]["Properties"]
            with self.subTest(logical_id=logical_id):
                self.assertEqual(properties["State"], "DISABLED")
                self.assertNotIn("Targets", properties)
                self.assertNotIn("RoleArn", properties)


if __name__ == "__main__":
    unittest.main()
