"""Structural tests for the opt-in environmental QuickSight foundation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"
EXISTING_RESOURCE_DIGEST = (
    "b9a018bd73d6cf8cec430b6ee4cca3ed33be982194fd5e0267fa54389c86e49a"
)
QUICKSIGHT_TYPES = {
    "AWS::QuickSight::DataSource",
    "AWS::QuickSight::DataSet",
}


class EnvironmentalQuickSightInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.data_source = cls.resources[
            "EnvironmentalQuickSightDataSource"
        ]
        cls.data_set = cls.resources["EnvironmentalQuickSightDataSet"]

    def test_exactly_two_approved_quicksight_resources_are_conditional(
        self,
    ) -> None:
        quicksight = {
            name: resource
            for name, resource in self.resources.items()
            if resource["Type"].startswith("AWS::QuickSight::")
        }
        self.assertEqual(
            set(quicksight),
            {
                "EnvironmentalQuickSightDataSource",
                "EnvironmentalQuickSightDataSet",
            },
        )
        self.assertEqual(
            {resource["Type"] for resource in quicksight.values()},
            QUICKSIGHT_TYPES,
        )
        for resource in quicksight.values():
            self.assertEqual(
                resource["Condition"],
                "CreateQuickSightResources",
            )

    def test_quicksight_is_disabled_by_default(self) -> None:
        parameter = self.template["Parameters"]["EnableQuickSight"]
        self.assertEqual(parameter["Default"], "false")
        self.assertEqual(parameter["AllowedValues"], ["true", "false"])
        self.assertEqual(
            self.template["Conditions"]["CreateQuickSightResources"],
            {
                "Fn::Equals": [
                    {"Ref": "EnableQuickSight"},
                    "true",
                ]
            },
        )

    def test_namespace_and_principal_parameters_are_strictly_validated(
        self,
    ) -> None:
        parameters = self.template["Parameters"]
        self.assertEqual(
            parameters["QuickSightNamespace"]["AllowedPattern"],
            "^$|^[A-Za-z0-9._-]{1,64}$",
        )
        self.assertEqual(
            parameters["QuickSightPrincipalName"]["AllowedPattern"],
            "^$|^[A-Za-z0-9._+=,@-]{1,128}$",
        )
        self.assertEqual(
            parameters["QuickSightNamespace"]["Default"],
            "",
        )
        self.assertEqual(
            parameters["QuickSightPrincipalName"]["Default"],
            "",
        )
        assertions = self.template["Rules"][
            "QuickSightParametersRequiredWhenEnabled"
        ]["Assertions"]
        self.assertEqual(len(assertions), 2)
        serialized = json.dumps(assertions)
        self.assertIn("QuickSightNamespace", serialized)
        self.assertIn("QuickSightPrincipalName", serialized)

    def test_data_source_reuses_existing_athena_workgroup(self) -> None:
        properties = self.data_source["Properties"]
        self.assertEqual(properties["AwsAccountId"], {"Ref": "AWS::AccountId"})
        self.assertEqual(properties["Type"], "ATHENA")
        self.assertEqual(
            properties["DataSourceParameters"],
            {
                "AthenaParameters": {
                    "WorkGroup": {
                        "Ref": "EnvironmentalAnalyticsWorkGroup"
                    }
                }
            },
        )

    def test_data_set_is_direct_query_over_existing_glue_table(self) -> None:
        properties = self.data_set["Properties"]
        self.assertEqual(properties["ImportMode"], "DIRECT_QUERY")
        relational_table = properties["PhysicalTableMap"][
            "EnvironmentalEvents"
        ]["RelationalTable"]
        self.assertEqual(relational_table["Catalog"], "AwsDataCatalog")
        self.assertEqual(
            relational_table["Schema"],
            {"Ref": "EnvironmentalAnalyticsDatabase"},
        )
        self.assertEqual(
            relational_table["Name"],
            {"Ref": "EnvironmentalEventsTable"},
        )
        self.assertEqual(
            relational_table["DataSourceArn"],
            {
                "Fn::GetAtt": [
                    "EnvironmentalQuickSightDataSource",
                    "Arn",
                ]
            },
        )
        self.assertEqual(
            relational_table["InputColumns"],
            [
                {"Name": "schema_version", "Type": "STRING"},
                {"Name": "event_id", "Type": "STRING"},
                {"Name": "event_time", "Type": "STRING"},
                {"Name": "source", "Type": "STRING"},
                {"Name": "event_type", "Type": "STRING"},
                {"Name": "data", "Type": "JSON"},
                {"Name": "metadata", "Type": "JSON"},
                {"Name": "event_date", "Type": "STRING"},
            ],
        )

    def test_both_resources_have_project_and_environment_tags(self) -> None:
        expected = [
            {"Key": "Project", "Value": {"Ref": "ProjectName"}},
            {"Key": "Environment", "Value": {"Ref": "EnvironmentName"}},
        ]
        self.assertEqual(self.data_source["Properties"]["Tags"], expected)
        self.assertEqual(self.data_set["Properties"]["Tags"], expected)

    def test_principal_is_constructed_only_from_parameters_and_pseudo_values(
        self,
    ) -> None:
        expected = (
            "arn:${AWS::Partition}:quicksight:${AWS::Region}:"
            "${AWS::AccountId}:user/${QuickSightNamespace}/"
            "${QuickSightPrincipalName}"
        )
        for resource in (self.data_source, self.data_set):
            self.assertEqual(
                resource["Properties"]["Permissions"][0]["Principal"],
                {"Fn::Sub": expected},
            )

    def test_deferred_quicksight_features_are_absent(self) -> None:
        types = [resource["Type"] for resource in self.resources.values()]
        self.assertNotIn("AWS::QuickSight::Analysis", types)
        self.assertNotIn("AWS::QuickSight::Dashboard", types)
        serialized = json.dumps(
            {
                "data_source": self.data_source,
                "data_set": self.data_set,
            }
        )
        for deferred in (
            "SPICE",
            "RefreshSchedule",
            "RowLevelPermissionDataSet",
            "CalculatedFields",
            "LogicalTableMap",
        ):
            with self.subTest(deferred=deferred):
                self.assertNotIn(deferred, serialized)

    def test_existing_twenty_one_resources_are_structurally_unchanged(
        self,
    ) -> None:
        existing = {
            name: resource
            for name, resource in self.resources.items()
            if resource["Type"] not in QUICKSIGHT_TYPES
        }
        self.assertEqual(len(existing), 21)
        canonical = json.dumps(
            existing,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        self.assertEqual(
            hashlib.sha256(canonical).hexdigest(),
            EXISTING_RESOURCE_DIGEST,
        )

    def test_no_runtime_or_iam_resource_was_added(self) -> None:
        self.assertEqual(
            sum(
                resource["Type"] == "AWS::Serverless::Function"
                for resource in self.resources.values()
            ),
            4,
        )
        self.assertFalse(
            any(
                resource["Type"].startswith("AWS::IAM::")
                for resource in self.resources.values()
            )
        )
        environmental_targets = self.resources[
            "EnvironmentalRoutingRule"
        ]["Properties"]["Targets"]
        self.assertEqual(len(environmental_targets), 3)


if __name__ == "__main__":
    unittest.main()
