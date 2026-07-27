"""Contract tests for the project's narrow exact-match routing patterns.

The local matcher in this module intentionally supports only the three exact
string-list fields used by this project. It is not an EventBridge emulator and
does not claim compatibility with other event-pattern operators or AWS runtime
behaviour.
"""

from __future__ import annotations

import json
from pathlib import Path
import unittest
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"
FIXTURE_ROOT = PROJECT_ROOT / "tests" / "fixtures" / "eventbridge"

EVENT_SOURCE = "edu.smartcampus.ingestion"
DETAIL_TYPE = "Validated Smart Campus Event"

RULES_BY_SOURCE = {
    "environmental_sensor": (
        "EnvironmentalRoutingRule",
        "route-environmental",
        "validated-environmental.json",
    ),
    "energy_meter": (
        "EnergyMeterRoutingRule",
        "route-energy-meter",
        "validated-energy-meter.json",
    ),
    "hvac_system": (
        "HvacRoutingRule",
        "route-hvac",
        "validated-hvac.json",
    ),
    "access_control_system": (
        "AccessControlRoutingRule",
        "route-access-control",
        "validated-access-control.json",
    ),
    "room_booking_system": (
        "RoomBookingRoutingRule",
        "route-room-booking",
        "validated-room-booking.json",
    ),
}

NEGATIVE_FIXTURES = (
    "unrelated-application-source.json",
    "wrong-detail-type.json",
    "unsupported-detail-source.json",
    "missing-detail-source.json",
    "malformed-detail-source.json",
)


def _matches_exact_project_pattern(
    pattern: dict[str, Any],
    event: dict[str, Any],
) -> bool:
    """Match only the exact pattern subset declared by this project."""
    detail = event.get("detail")
    return (
        isinstance(detail, dict)
        and event.get("source") in pattern["source"]
        and event.get("detail-type") in pattern["detail-type"]
        and detail.get("source") in pattern["detail"]["source"]
    )


class EventBridgeRoutingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]
        cls.rules = {
            logical_id: resource
            for logical_id, resource in cls.resources.items()
            if resource["Type"] == "AWS::Events::Rule"
        }

    def _load_fixture(self, name: str) -> dict[str, Any]:
        return json.loads(
            (FIXTURE_ROOT / name).read_text(encoding="utf-8")
        )

    def test_exactly_five_documented_rules_exist(self) -> None:
        self.assertEqual(
            set(self.rules),
            {
                rule_id
                for rule_id, _suffix, _fixture in RULES_BY_SOURCE.values()
            },
        )
        self.assertEqual(len(self.rules), 5)

    def test_rules_have_approved_state_and_targets_on_custom_bus(self) -> None:
        for logical_id, rule in self.rules.items():
            properties = rule["Properties"]
            with self.subTest(logical_id=logical_id):
                self.assertEqual(
                    properties["EventBusName"],
                    {"Ref": "IngestionEventBus"},
                )
                if logical_id == "EnvironmentalRoutingRule":
                    self.assertEqual(properties["State"], "ENABLED")
                    self.assertEqual(len(properties["Targets"]), 3)
                else:
                    self.assertEqual(properties["State"], "DISABLED")
                    self.assertNotIn("Targets", properties)
                self.assertNotIn("RoleArn", properties)

    def test_rule_names_follow_project_environment_convention(self) -> None:
        for _source, (logical_id, suffix, _fixture) in (
            RULES_BY_SOURCE.items()
        ):
            with self.subTest(logical_id=logical_id):
                self.assertEqual(
                    self.rules[logical_id]["Properties"]["Name"],
                    {
                        "Fn::Sub": (
                            "${ProjectName}-${EnvironmentName}-"
                            f"{suffix}"
                        )
                    },
                )

    def test_each_rule_has_the_exact_allowlisted_pattern(self) -> None:
        for source, (logical_id, _suffix, _fixture) in (
            RULES_BY_SOURCE.items()
        ):
            with self.subTest(source=source):
                self.assertEqual(
                    self.rules[logical_id]["Properties"]["EventPattern"],
                    {
                        "source": [EVENT_SOURCE],
                        "detail-type": [DETAIL_TYPE],
                        "detail": {"source": [source]},
                    },
                )

    def test_patterns_contain_no_wildcard_or_advanced_operator(self) -> None:
        prohibited_keys = {
            "anything-but",
            "prefix",
            "suffix",
            "exists",
            "numeric",
            "wildcard",
        }
        serialized_patterns = json.dumps(
            [
                rule["Properties"]["EventPattern"]
                for rule in self.rules.values()
            ]
        )

        self.assertNotIn("*", serialized_patterns)
        for key in prohibited_keys:
            with self.subTest(key=key):
                self.assertNotIn(f'"{key}"', serialized_patterns)

    def test_each_positive_fixture_matches_exactly_its_intended_rule(
        self,
    ) -> None:
        for source, (intended_rule, _suffix, fixture_name) in (
            RULES_BY_SOURCE.items()
        ):
            event = self._load_fixture(fixture_name)
            matches = {
                logical_id
                for logical_id, rule in self.rules.items()
                if _matches_exact_project_pattern(
                    rule["Properties"]["EventPattern"],
                    event,
                )
            }
            with self.subTest(source=source):
                self.assertEqual(matches, {intended_rule})
                self.assertEqual(event["detail"]["source"], source)

    def test_negative_fixtures_match_zero_rules(self) -> None:
        for fixture_name in NEGATIVE_FIXTURES:
            event = self._load_fixture(fixture_name)
            matches = [
                logical_id
                for logical_id, rule in self.rules.items()
                if _matches_exact_project_pattern(
                    rule["Properties"]["EventPattern"],
                    event,
                )
            ]
            with self.subTest(fixture_name=fixture_name):
                self.assertEqual(matches, [])

    def test_all_fixtures_use_object_valued_detail(self) -> None:
        fixture_paths = sorted(FIXTURE_ROOT.glob("*.json"))
        self.assertEqual(len(fixture_paths), 10)

        for fixture_path in fixture_paths:
            event = self._load_fixture(fixture_path.name)
            with self.subTest(fixture_path=fixture_path):
                self.assertIn("source", event)
                self.assertIn("detail-type", event)
                self.assertIsInstance(event.get("detail"), dict)

    def test_only_environmental_rule_has_three_approved_targets(self) -> None:
        resource_types = {
            resource["Type"] for resource in self.resources.values()
        }
        self.assertNotIn("AWS::IAM::Role", resource_types)
        self.assertNotIn("AWS::IAM::Policy", resource_types)

        for logical_id, rule in self.rules.items():
            if logical_id == "EnvironmentalRoutingRule":
                self.assertEqual(
                    rule["Properties"]["Targets"],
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
            else:
                self.assertNotIn("Targets", rule["Properties"])
            self.assertNotIn("RoleArn", rule["Properties"])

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


if __name__ == "__main__":
    unittest.main()
