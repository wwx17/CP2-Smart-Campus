"""Structural tests for the environmental Glue/Athena foundation."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"
SQL_PATH = (
    PROJECT_ROOT
    / "analytics"
    / "athena"
    / "environmental_queries.sql"
)
ARCHIVE_SOURCE_PATH = (
    PROJECT_ROOT / "src" / "storage" / "environmental_archive.py"
)
ARCHIVE_FIXTURE_PATH = (
    PROJECT_ROOT
    / "tests"
    / "fixtures"
    / "eventbridge"
    / "archive"
    / "valid-environmental.json"
)
ANALYTICS_TOOL_ROOT = PROJECT_ROOT / "analytics" / "athena"


class EnvironmentalAnalyticsInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.database = cls.resources["EnvironmentalAnalyticsDatabase"]
        cls.table = cls.resources["EnvironmentalEventsTable"]
        cls.results_bucket = cls.resources["AthenaQueryResultsBucket"]
        cls.workgroup = cls.resources["EnvironmentalAnalyticsWorkGroup"]

    def test_exactly_three_approved_discovery_outputs_exist(self) -> None:
        self.assertEqual(
            self.template["Outputs"],
            {
                "EnvironmentalAnalyticsDatabaseName": {
                    "Description": (
                        "Deployed Glue database for "
                        "environmental analytics."
                    ),
                    "Value": {"Ref": "EnvironmentalAnalyticsDatabase"},
                },
                "EnvironmentalEventsTableName": {
                    "Description": (
                        "Deployed Glue table for environmental events."
                    ),
                    "Value": {"Ref": "EnvironmentalEventsTable"},
                },
                "EnvironmentalAnalyticsWorkGroupName": {
                    "Description": (
                        "Deployed Athena workgroup for "
                        "environmental queries."
                    ),
                    "Value": {
                        "Ref": "EnvironmentalAnalyticsWorkGroup"
                    },
                },
            },
        )
        serialized = json.dumps(self.template["Outputs"])
        self.assertNotIn("AthenaQueryResultsBucket", serialized)

    def test_exactly_one_glue_database_exists(self) -> None:
        databases = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::Glue::Database"
        ]
        self.assertEqual(databases, [self.database])
        self.assertEqual(
            self.database["Properties"],
            {
                "CatalogId": {"Ref": "AWS::AccountId"},
                "DatabaseInput": {
                    "Name": {
                        "Fn::Sub": (
                            "smart_campus_${EnvironmentName}_analytics"
                        )
                    },
                    "Description": (
                        "Environmental raw-event analytics metadata."
                    ),
                },
            },
        )

    def test_exactly_one_environmental_external_table_exists(self) -> None:
        tables = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::Glue::Table"
        ]
        self.assertEqual(tables, [self.table])
        properties = self.table["Properties"]
        self.assertEqual(properties["CatalogId"], {"Ref": "AWS::AccountId"})
        self.assertEqual(
            properties["DatabaseName"],
            {"Ref": "EnvironmentalAnalyticsDatabase"},
        )
        table_input = properties["TableInput"]
        self.assertEqual(table_input["Name"], "environmental_events")
        self.assertEqual(table_input["TableType"], "EXTERNAL_TABLE")

    def test_table_schema_exactly_matches_archived_event_detail(self) -> None:
        descriptor = self.table["Properties"]["TableInput"][
            "StorageDescriptor"
        ]
        self.assertEqual(
            descriptor["Columns"],
            [
                {"Name": "schema_version", "Type": "string"},
                {"Name": "event_id", "Type": "string"},
                {"Name": "event_time", "Type": "string"},
                {"Name": "source", "Type": "string"},
                {"Name": "event_type", "Type": "string"},
                {
                    "Name": "data",
                    "Type": (
                        "struct<temperature:struct<value:double,"
                        "unit:string>,humidity:struct<value:double,"
                        "unit:string>>"
                    ),
                },
                {
                    "Name": "metadata",
                    "Type": (
                        "struct<device_id:string,location_id:string>"
                    ),
                },
            ],
        )
        self.assertEqual(
            descriptor["SerdeInfo"],
            {
                "Name": "environmental-json",
                "SerializationLibrary": (
                    "org.apache.hive.hcatalog.data.JsonSerDe"
                ),
                "Parameters": {"serialization.format": "1"},
            },
        )
        self.assertEqual(
            descriptor["InputFormat"],
            "org.apache.hadoop.mapred.TextInputFormat",
        )
        self.assertEqual(
            descriptor["OutputFormat"],
            (
                "org.apache.hadoop.hive.ql.io."
                "HiveIgnoreKeyTextOutputFormat"
            ),
        )
        self.assertFalse(descriptor["Compressed"])
        self.assertFalse(descriptor["StoredAsSubDirectories"])

    def test_table_points_only_to_environmental_raw_prefix(self) -> None:
        descriptor = self.table["Properties"]["TableInput"][
            "StorageDescriptor"
        ]
        self.assertEqual(
            descriptor["Location"],
            {
                "Fn::Sub": (
                    "s3://${RawEventsBucket}/raw/"
                    "source=environmental_sensor/"
                )
            },
        )
        serialized = json.dumps(self.table)
        for other_source in (
            "energy_meter",
            "hvac_system",
            "access_control_system",
            "room_booking_system",
        ):
            with self.subTest(other_source=other_source):
                self.assertNotIn(other_source, serialized)

    def test_partition_projection_matches_archive_key_layout(self) -> None:
        table_input = self.table["Properties"]["TableInput"]
        self.assertEqual(
            table_input["PartitionKeys"],
            [
                {
                    "Name": "event_date",
                    "Type": "string",
                    "Comment": (
                        "UTC archive date projected from the S3 prefix."
                    ),
                }
            ],
        )
        parameters = table_input["Parameters"]
        self.assertEqual(
            parameters,
            {
                "EXTERNAL": "TRUE",
                "classification": "json",
                "projection.enabled": "true",
                "projection.event_date.type": "date",
                "projection.event_date.format": "yyyy-MM-dd",
                "projection.event_date.range": "2026-01-01,NOW",
                "projection.event_date.interval": "1",
                "projection.event_date.interval.unit": "DAYS",
                "storage.location.template": {
                    "Fn::Sub": (
                        "s3://${RawEventsBucket}/raw/"
                        "source=environmental_sensor/"
                        "event_date=${!event_date}/"
                    )
                },
            },
        )

    def test_existing_archive_contract_matches_table_without_changes(
        self,
    ) -> None:
        fixture = json.loads(
            ARCHIVE_FIXTURE_PATH.read_text(encoding="utf-8")
        )["detail"]
        table_input = self.table["Properties"]["TableInput"]
        column_names = {
            column["Name"]
            for column in table_input["StorageDescriptor"]["Columns"]
        }
        self.assertEqual(column_names, set(fixture))
        self.assertEqual(
            set(fixture["data"]),
            {"temperature", "humidity"},
        )
        self.assertEqual(
            set(fixture["metadata"]),
            {"device_id", "location_id"},
        )

        archive_source = ARCHIVE_SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn(
            '"raw/source=environmental_sensor/"',
            archive_source,
        )
        self.assertIn(
            'f"event_date={event_date}/event_id={event_id}.json"',
            archive_source,
        )
        self.assertEqual(
            self.resources["EnvironmentalArchiveFunction"]["Properties"][
                "Handler"
            ],
            "src.storage.environmental_archive.lambda_handler",
        )

    def test_no_crawler_job_partition_or_view_resource_exists(self) -> None:
        resource_types = {
            resource["Type"] for resource in self.resources.values()
        }
        for forbidden in (
            "AWS::Glue::Crawler",
            "AWS::Glue::Job",
            "AWS::Glue::Trigger",
            "AWS::Glue::Partition",
            "AWS::Athena::NamedQuery",
            "AWS::Athena::PreparedStatement",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, resource_types)
        self.assertNotIn("VIRTUAL_VIEW", json.dumps(self.table))

    def test_exactly_one_private_encrypted_results_bucket_exists(self) -> None:
        buckets = {
            logical_id: resource
            for logical_id, resource in self.resources.items()
            if resource["Type"] == "AWS::S3::Bucket"
        }
        self.assertEqual(
            set(buckets),
            {"RawEventsBucket", "AthenaQueryResultsBucket"},
        )
        properties = self.results_bucket["Properties"]
        self.assertNotIn("BucketName", properties)
        self.assertEqual(
            properties["PublicAccessBlockConfiguration"],
            {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
        )
        self.assertEqual(
            properties["BucketEncryption"],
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
        self.assertEqual(
            properties["OwnershipControls"],
            {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]},
        )

    def test_results_bucket_has_explicit_dev_lifecycle_and_deletion(
        self,
    ) -> None:
        self.assertEqual(self.results_bucket["DeletionPolicy"], "Delete")
        self.assertEqual(
            self.results_bucket["UpdateReplacePolicy"],
            "Delete",
        )
        self.assertEqual(
            self.results_bucket["Properties"]["LifecycleConfiguration"],
            {
                "Rules": [
                    {
                        "Id": "ExpireDevelopmentAthenaResults",
                        "Prefix": "results/",
                        "Status": "Enabled",
                        "ExpirationInDays": 7,
                    }
                ]
            },
        )

    def test_exactly_one_enforced_encrypted_workgroup_exists(self) -> None:
        workgroups = [
            resource
            for resource in self.resources.values()
            if resource["Type"] == "AWS::Athena::WorkGroup"
        ]
        self.assertEqual(workgroups, [self.workgroup])
        properties = self.workgroup["Properties"]
        self.assertEqual(properties["State"], "ENABLED")
        self.assertTrue(properties["RecursiveDeleteOption"])
        self.assertEqual(
            properties["Name"],
            {
                "Fn::Sub": (
                    "${ProjectName}-${EnvironmentName}-"
                    "environmental-analytics"
                )
            },
        )
        configuration = properties["WorkGroupConfiguration"]
        self.assertTrue(configuration["EnforceWorkGroupConfiguration"])
        self.assertTrue(configuration["PublishCloudWatchMetricsEnabled"])
        self.assertFalse(configuration["RequesterPaysEnabled"])
        self.assertEqual(
            configuration["BytesScannedCutoffPerQuery"],
            104857600,
        )
        self.assertEqual(
            configuration["ResultConfiguration"],
            {
                "OutputLocation": {
                    "Fn::Sub": (
                        "s3://${AthenaQueryResultsBucket}/results/"
                    )
                },
                "EncryptionConfiguration": {
                    "EncryptionOption": "SSE_S3"
                },
            },
        )

    def test_runtime_pipeline_and_permissions_are_unchanged(self) -> None:
        functions = {
            logical_id: resource
            for logical_id, resource in self.resources.items()
            if resource["Type"] == "AWS::Serverless::Function"
        }
        self.assertEqual(
            set(functions),
            {
                "IngestionFunction",
                "EnvironmentalArchiveFunction",
                "EnvironmentalStateFunction",
                "EnvironmentalAlertFunction",
            },
        )
        actions = {
            logical_id: [
                statement["Action"]
                for policy in resource["Properties"].get("Policies", [])
                for statement in policy.get("Statement", [])
            ]
            for logical_id, resource in functions.items()
        }
        self.assertEqual(
            actions,
            {
                "IngestionFunction": ["events:PutEvents"],
                "EnvironmentalArchiveFunction": ["s3:PutObject"],
                "EnvironmentalStateFunction": ["dynamodb:PutItem"],
                "EnvironmentalAlertFunction": ["sns:Publish"],
            },
        )
        self.assertFalse(
            any(
                resource["Type"].startswith("AWS::IAM::")
                for resource in self.resources.values()
            )
        )

    def test_eventbridge_targets_and_other_rules_are_unchanged(self) -> None:
        environmental = self.resources["EnvironmentalRoutingRule"][
            "Properties"
        ]
        self.assertEqual(
            [target["Id"] for target in environmental["Targets"]],
            [
                "EnvironmentalArchiveFunction",
                "EnvironmentalStateFunction",
                "EnvironmentalAlertFunction",
            ],
        )
        self.assertEqual(len(environmental["Targets"]), 3)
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

    def test_sql_examples_all_encourage_event_date_filtering(self) -> None:
        sql = SQL_PATH.read_text(encoding="utf-8")
        statements = [
            statement
            for statement in sql.split(";")
            if "SELECT" in statement.upper()
        ]
        self.assertEqual(len(statements), 5)
        for statement in statements:
            with self.subTest(statement=statement[:80]):
                self.assertIn("event_date", statement)
                self.assertIn("minimise scan cost", statement)
                self.assertIn("WHERE", statement.upper())

    def test_no_quicksight_or_query_execution_resource_exists(self) -> None:
        serialized = json.dumps(self.resources)
        self.assertNotIn("AWS::QuickSight::", serialized)
        for action in (
            "athena:StartQueryExecution",
            "athena:GetQueryExecution",
            "athena:GetQueryResults",
            "glue:GetDatabase",
            "glue:GetTable",
            "s3:GetObject",
            "s3:ListBucket",
        ):
            with self.subTest(action=action):
                self.assertNotIn(action, serialized)

    def test_local_cli_is_not_an_application_runtime_dependency(self) -> None:
        handlers = {
            resource["Properties"]["Handler"]
            for resource in self.resources.values()
            if resource["Type"] == "AWS::Serverless::Function"
        }
        self.assertFalse(
            any(handler.startswith("analytics.") for handler in handlers)
        )
        for source_path in ANALYTICS_TOOL_ROOT.glob("*.py"):
            source = source_path.read_text(encoding="utf-8")
            with self.subTest(source_path=source_path):
                self.assertNotIn("from src", source)
                self.assertNotIn("import src", source)
                self.assertNotIn("from simulator", source)
                self.assertNotIn("import simulator", source)
                self.assertNotIn("template.yaml", source)


if __name__ == "__main__":
    unittest.main()
