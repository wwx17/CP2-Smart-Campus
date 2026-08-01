"""Structural tests for environmental EventBridge-to-S3 archival."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"


class EnvironmentalArchiveInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.bucket = cls.resources["RawEventsBucket"]
        cls.function = cls.resources["EnvironmentalArchiveFunction"]
        cls.permission = cls.resources[
            "EnvironmentalArchiveInvokePermission"
        ]
        cls.rules = {
            logical_id: resource
            for logical_id, resource in cls.resources.items()
            if resource["Type"] == "AWS::Events::Rule"
        }

    def test_raw_bucket_remains_private_and_generated_name(self) -> None:
        buckets = {
            logical_id: resource
            for logical_id, resource in self.resources.items()
            if resource["Type"] == "AWS::S3::Bucket"
        }
        self.assertEqual(
            set(buckets),
            {"RawEventsBucket", "AthenaQueryResultsBucket"},
        )
        self.assertIs(buckets["RawEventsBucket"], self.bucket)
        self.assertNotIn("BucketName", self.bucket["Properties"])
        self.assertNotIn("AWS::S3::BucketPolicy", {
            resource["Type"] for resource in self.resources.values()
        })
        self.assertEqual(
            self.bucket["Properties"]["PublicAccessBlockConfiguration"],
            {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
        )
        self.assertEqual(
            self.bucket["Properties"]["OwnershipControls"],
            {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]},
        )

    def test_bucket_uses_sse_s3_encryption(self) -> None:
        self.assertEqual(
            self.bucket["Properties"]["BucketEncryption"],
            {
                "ServerSideEncryptionConfiguration": [
                    {
                        "ServerSideEncryptionByDefault": {
                            "SSEAlgorithm": "AES256"
                        }
                    }
                ]
            },
        )

    def test_bucket_has_explicit_development_lifecycle_and_deletion(self) -> None:
        self.assertEqual(self.bucket["DeletionPolicy"], "Delete")
        self.assertEqual(self.bucket["UpdateReplacePolicy"], "Delete")
        self.assertEqual(
            self.bucket["Properties"]["LifecycleConfiguration"],
            {
                "Rules": [
                    {
                        "Id": "ExpireDevelopmentRawEvents",
                        "Prefix": "raw/",
                        "Status": "Enabled",
                        "ExpirationInDays": 7,
                    }
                ]
            },
        )

    def test_archive_function_runtime_and_environment_are_minimal(self) -> None:
        properties = self.function["Properties"]
        self.assertEqual(
            {
                "CodeUri": properties["CodeUri"],
                "Handler": properties["Handler"],
                "Runtime": properties["Runtime"],
                "Architectures": properties["Architectures"],
                "MemorySize": properties["MemorySize"],
                "Timeout": properties["Timeout"],
                "Environment": properties["Environment"],
            },
            {
                "CodeUri": ".",
                "Handler": (
                    "src.storage.environmental_archive.lambda_handler"
                ),
                "Runtime": "python3.12",
                "Architectures": ["x86_64"],
                "MemorySize": 128,
                "Timeout": 10,
                "Environment": {
                    "Variables": {
                        "LOG_LEVEL": "INFO",
                        "RAW_EVENTS_BUCKET": {"Ref": "RawEventsBucket"},
                    }
                },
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

    def test_archive_iam_is_only_put_object_on_raw_bucket_objects(self) -> None:
        self.assertEqual(
            self.function["Properties"]["Policies"],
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

    def test_archive_target_remains_unchanged_among_three_targets(self) -> None:
        enabled = {
            logical_id
            for logical_id, rule in self.rules.items()
            if rule["Properties"]["State"] == "ENABLED"
        }
        targeted = {
            logical_id: rule["Properties"]["Targets"]
            for logical_id, rule in self.rules.items()
            if "Targets" in rule["Properties"]
        }

        self.assertEqual(enabled, {"EnvironmentalRoutingRule"})
        self.assertEqual(set(targeted), {"EnvironmentalRoutingRule"})
        self.assertEqual(len(targeted["EnvironmentalRoutingRule"]), 3)
        self.assertEqual(
            targeted["EnvironmentalRoutingRule"][0],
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
        )

        for logical_id, rule in self.rules.items():
            if logical_id != "EnvironmentalRoutingRule":
                self.assertEqual(rule["Properties"]["State"], "DISABLED")
                self.assertNotIn("Targets", rule["Properties"])

    def test_eventbridge_invocation_permission_is_source_scoped(self) -> None:
        permissions = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::Lambda::Permission"
        ]
        self.assertIn(self.permission, permissions)
        self.assertEqual(len(permissions), 3)
        self.assertEqual(
            self.permission["Properties"],
            {
                "Action": "lambda:InvokeFunction",
                "FunctionName": {
                    "Fn::GetAtt": [
                        "EnvironmentalArchiveFunction",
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

    def test_ingestion_iam_remains_bus_scoped_put_events_only(self) -> None:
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

    def test_no_unapproved_aws_service_resource_exists(self) -> None:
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
