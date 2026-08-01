"""Structural tests for environmental DynamoDB current state."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"


class EnvironmentalStateInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.table = cls.resources["EnvironmentalStateTable"]
        cls.function = cls.resources["EnvironmentalStateFunction"]
        cls.permission = cls.resources["EnvironmentalStateInvokePermission"]
        cls.rule = cls.resources["EnvironmentalRoutingRule"]

    def test_exactly_one_generated_name_dynamodb_table_exists(self) -> None:
        tables = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::DynamoDB::Table"
        ]
        self.assertEqual(tables, [self.table])
        properties = self.table["Properties"]
        self.assertNotIn("TableName", properties)
        self.assertEqual(properties["BillingMode"], "PAY_PER_REQUEST")
        self.assertEqual(
            properties["AttributeDefinitions"],
            [{"AttributeName": "device_id", "AttributeType": "S"}],
        )
        self.assertEqual(
            properties["KeySchema"],
            [{"AttributeName": "device_id", "KeyType": "HASH"}],
        )
        for absent in (
            "ProvisionedThroughput",
            "LocalSecondaryIndexes",
            "GlobalSecondaryIndexes",
            "StreamSpecification",
            "TimeToLiveSpecification",
            "ResourcePolicy",
        ):
            self.assertNotIn(absent, properties)

    def test_table_has_explicit_dev_encryption_recovery_and_deletion(self) -> None:
        properties = self.table["Properties"]
        self.assertEqual(
            properties["SSESpecification"],
            {"SSEEnabled": False},
        )
        self.assertEqual(
            properties["PointInTimeRecoverySpecification"],
            {"PointInTimeRecoveryEnabled": False},
        )
        self.assertFalse(properties["DeletionProtectionEnabled"])
        self.assertEqual(self.table["DeletionPolicy"], "Delete")
        self.assertEqual(self.table["UpdateReplacePolicy"], "Delete")

    def test_state_function_runtime_and_environment_are_minimal(self) -> None:
        properties = self.function["Properties"]
        self.assertEqual(properties["CodeUri"], ".")
        self.assertEqual(
            properties["Handler"],
            "src.storage.environmental_state.lambda_handler",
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
                    "ENVIRONMENTAL_STATE_TABLE": {
                        "Ref": "EnvironmentalStateTable"
                    },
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

    def test_state_iam_is_only_put_item_on_table_arn(self) -> None:
        self.assertEqual(
            self.function["Properties"]["Policies"],
            [
                {
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "dynamodb:PutItem",
                            "Resource": {
                                "Fn::GetAtt": [
                                    "EnvironmentalStateTable",
                                    "Arn",
                                ]
                            },
                        }
                    ]
                }
            ],
        )

    def test_environmental_rule_has_exact_three_independent_targets(self) -> None:
        properties = self.rule["Properties"]
        self.assertEqual(properties["State"], "ENABLED")
        self.assertEqual(
            properties["EventPattern"],
            {
                "source": ["edu.smartcampus.ingestion"],
                "detail-type": ["Validated Smart Campus Event"],
                "detail": {"source": ["environmental_sensor"]},
            },
        )
        self.assertEqual(
            properties["Targets"],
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
            ],
        )

    def test_state_invocation_permission_is_source_scoped(self) -> None:
        self.assertEqual(
            self.permission["Properties"],
            {
                "Action": "lambda:InvokeFunction",
                "FunctionName": {
                    "Fn::GetAtt": [
                        "EnvironmentalStateFunction",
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

    def test_existing_ingestion_and_archive_policies_are_unchanged(self) -> None:
        self.assertEqual(
            self.resources["IngestionFunction"]["Properties"]["Policies"],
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
        self.assertEqual(
            self.resources["EnvironmentalArchiveFunction"]["Properties"][
                "Policies"
            ],
            [
                {
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "s3:PutObject",
                            "Resource": {
                                "Fn::Sub": [
                                    "${BucketArn}/raw/*",
                                    {
                                        "BucketArn": {
                                            "Fn::GetAtt": [
                                                "RawEventsBucket",
                                                "Arn",
                                            ]
                                        }
                                    },
                                ]
                            },
                        }
                    ]
                }
            ],
        )

    def test_no_unapproved_service_resource_exists(self) -> None:
        allowed_types = {
            "AWS::Serverless::HttpApi",
            "AWS::Serverless::Function",
            "AWS::Events::EventBus",
            "AWS::Events::Rule",
            "AWS::S3::Bucket",
            "AWS::DynamoDB::Table",
            "AWS::SNS::Topic",
            "AWS::SNS::Subscription",
            "AWS::Lambda::Permission",
            "AWS::Glue::Database",
            "AWS::Glue::Table",
            "AWS::Athena::WorkGroup",
            "AWS::QuickSight::DataSource",
            "AWS::QuickSight::DataSet",
        }
        self.assertTrue(
            all(
                resource["Type"] in allowed_types
                for resource in self.resources.values()
            )
        )


if __name__ == "__main__":
    unittest.main()
