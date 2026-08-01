"""Unit tests for environmental threshold alerting."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from src.alerting.environmental_alert import (
    AlertConfigurationError,
    AlertValidationError,
    Breach,
    build_alert_subject,
    build_alert_message,
    evaluate_thresholds,
    format_alert_email,
    handle_event,
    lambda_handler,
    load_thresholds,
)
from src.alerting.sns_alert import AlertPublishError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALERT_FIXTURES = (
    PROJECT_ROOT / "tests" / "fixtures" / "eventbridge" / "alerts"
)
ARCHIVE_FIXTURES = (
    PROJECT_ROOT / "tests" / "fixtures" / "eventbridge" / "archive"
)
DEFAULT_ENVIRONMENT = {
    "TEMPERATURE_LOW_CELSIUS": "19.0",
    "TEMPERATURE_HIGH_CELSIUS": "28.0",
    "HUMIDITY_LOW_PERCENT": "35.0",
    "HUMIDITY_HIGH_PERCENT": "75.0",
}


class EnvironmentalAlertTests(unittest.TestCase):
    def _fixture(self, root: Path, name: str) -> dict[str, object]:
        return json.loads((root / name).read_text(encoding="utf-8"))

    def _handle(
        self,
        fixture_name: str,
        publisher: Mock,
    ) -> list[Breach]:
        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            return handle_event(
                self._fixture(ALERT_FIXTURES, fixture_name),
                publisher=publisher,
            )

    def test_normal_event_publishes_nothing(self) -> None:
        publisher = Mock()

        breaches = self._handle("normal.json", publisher)

        self.assertEqual(breaches, [])
        publisher.assert_not_called()

    def test_each_supported_threshold_breach_publishes_once(self) -> None:
        cases = (
            ("temperature-low.json", "temperature", "below_minimum"),
            ("temperature-high.json", "temperature", "above_maximum"),
            ("humidity-low.json", "humidity", "below_minimum"),
            ("humidity-high.json", "humidity", "above_maximum"),
        )
        for fixture_name, measurement, condition in cases:
            publisher = Mock(return_value="message-id")
            with self.subTest(fixture_name=fixture_name):
                breaches = self._handle(fixture_name, publisher)
                self.assertEqual(len(breaches), 1)
                self.assertEqual(breaches[0].measurement, measurement)
                self.assertEqual(breaches[0].condition, condition)
                publisher.assert_called_once()
                subject, message = publisher.call_args.args
                self.assertEqual(
                    subject,
                    "🚨 Smart Campus Environmental Alert [WARNING]",
                )
                self.assertIn("Status      : WARNING", message)
                self.assertIn("Measurements\n------------", message)

    def test_multiple_breaches_publish_one_ordered_aggregated_message(
        self,
    ) -> None:
        event = self._fixture(ALERT_FIXTURES, "multiple-breaches.json")
        original = deepcopy(event)
        publisher = Mock(return_value="message-id")

        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            breaches = handle_event(event, publisher=publisher)

        self.assertEqual(event, original)
        self.assertEqual(
            [(item.measurement, item.condition) for item in breaches],
            [
                ("temperature", "above_maximum"),
                ("humidity", "above_maximum"),
            ],
        )
        publisher.assert_called_once()
        subject, email = publisher.call_args.args
        internal_json = build_alert_message(event["detail"], breaches)
        message = json.loads(internal_json)
        self.assertEqual(
            subject,
            "🚨 Smart Campus Environmental Alert [CRITICAL]",
        )
        self.assertEqual(message["severity"], "critical")
        self.assertEqual(len(message["breaches"]), 2)
        self.assertEqual(
            [item["measurement"] for item in message["breaches"]],
            ["temperature", "humidity"],
        )
        self.assertEqual(
            internal_json,
            json.dumps(message, sort_keys=True, separators=(",", ":")),
        )
        self.assertIn(
            "Temperature : 29.00 °C (Above Maximum 28.00 °C)",
            email,
        )
        self.assertIn(
            "Humidity    : 78.00 % (Above Maximum 75.00 %)",
            email,
        )

    def test_formatted_email_matches_human_readable_contract(self) -> None:
        detail = self._fixture(
            ALERT_FIXTURES,
            "multiple-breaches.json",
        )["detail"]
        breaches = [
            Breach("temperature", "below_minimum", 18.68, 19.0, "celsius"),
            Breach("humidity", "below_minimum", 34.24, 35.0, "percent"),
        ]
        internal = json.loads(build_alert_message(detail, breaches))

        self.assertEqual(
            build_alert_subject(internal["severity"]),
            "🚨 Smart Campus Environmental Alert [CRITICAL]",
        )
        self.assertEqual(
            format_alert_email(internal),
            """==================================================
         SMART CAMPUS ALERT NOTIFICATION
==================================================

Status      : CRITICAL
Alert Type  : Environmental Threshold Breach

Sensor
------
Device ID   : env-sensor-001
Location    : room-a101

Measurements
------------
Temperature : 18.68 °C (Below Minimum 19.00 °C)
Humidity    : 34.24 % (Below Minimum 35.00 %)

Event
-----
Event ID    : 46685257-bdd6-40fb-8667-1ad11c80317f
Timestamp   : 2026-07-24T08:00:00Z
Source      : environmental_sensor

Action Required
---------------
Please inspect the monitored location and verify
environmental conditions immediately.

==================================================
Generated automatically by AWS Lambda via Amazon SNS
Smart Campus Serverless Environmental Monitoring System
==================================================""",
        )

    def test_alert_id_is_stable_uuid5_derived_from_event(self) -> None:
        detail = self._fixture(
            ALERT_FIXTURES,
            "temperature-high.json",
        )["detail"]
        breach = [
            Breach(
                "temperature",
                "above_maximum",
                29.0,
                28.0,
                "celsius",
            )
        ]

        first = json.loads(build_alert_message(detail, breach))
        second = json.loads(build_alert_message(deepcopy(detail), breach))

        self.assertEqual(first["alert_id"], second["alert_id"])
        self.assertEqual(UUID(first["alert_id"]).version, 5)
        self.assertNotEqual(first["alert_id"], first["event_id"])

    def test_equal_threshold_values_are_normal(self) -> None:
        thresholds = load_thresholds()
        data = {
            "temperature": {"value": 19.0, "unit": "celsius"},
            "humidity": {"value": 75.0, "unit": "percent"},
        }
        with patch(
            "src.alerting.environmental_alert.LOGGER"
        ) as logger:
            breaches = evaluate_thresholds(data, thresholds)

        self.assertEqual(breaches, [])
        logger.assert_not_called()

    def test_pure_threshold_evaluation_has_fixed_order(self) -> None:
        data = {
            "temperature": {"value": 29.0, "unit": "celsius"},
            "humidity": {"value": 32.0, "unit": "percent"},
        }
        thresholds = {
            "temperature_low": 19.0,
            "temperature_high": 28.0,
            "humidity_low": 35.0,
            "humidity_high": 75.0,
        }
        with patch(
            "src.alerting.environmental_alert.LOGGER"
        ) as logger:
            result = evaluate_thresholds(data, thresholds)

        self.assertEqual(
            [(item.measurement, item.condition) for item in result],
            [
                ("temperature", "above_maximum"),
                ("humidity", "below_minimum"),
            ],
        )
        logger.assert_not_called()

    def test_invalid_configuration_is_rejected_before_publish(self) -> None:
        invalid_environments = (
            {"TEMPERATURE_LOW_CELSIUS": "not-a-number"},
            {"TEMPERATURE_LOW_CELSIUS": "nan"},
            {
                "TEMPERATURE_LOW_CELSIUS": "28",
                "TEMPERATURE_HIGH_CELSIUS": "28",
            },
            {"HUMIDITY_HIGH_PERCENT": "81"},
        )
        for override in invalid_environments:
            environment = DEFAULT_ENVIRONMENT | override
            publisher = Mock()
            with self.subTest(override=override):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaises(AlertConfigurationError):
                        handle_event(
                            self._fixture(ALERT_FIXTURES, "normal.json"),
                            publisher=publisher,
                        )
                publisher.assert_not_called()

    def test_invalid_envelopes_and_events_never_publish(self) -> None:
        fixture_names = (
            "wrong-detail-source.json",
            "wrong-application-source.json",
            "wrong-detail-type.json",
            "missing-detail.json",
            "invalid-environmental-detail.json",
        )
        publisher = Mock()
        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            for fixture_name in fixture_names:
                with self.subTest(fixture_name=fixture_name):
                    with self.assertRaises(AlertValidationError):
                        handle_event(
                            self._fixture(
                                ARCHIVE_FIXTURES,
                                fixture_name,
                            ),
                            publisher=publisher,
                        )
        publisher.assert_not_called()

    def test_publish_failures_are_wrapped_and_propagated(self) -> None:
        event = self._fixture(ALERT_FIXTURES, "temperature-high.json")

        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            with self.assertRaises(AlertPublishError):
                handle_event(
                    event,
                    publisher=Mock(
                        side_effect=RuntimeError("implementation detail")
                    ),
                )

    def test_logs_are_concise_and_exclude_payload(self) -> None:
        event = self._fixture(ALERT_FIXTURES, "temperature-high.json")
        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            with self.assertLogs(
                "src.alerting.environmental_alert",
                level="INFO",
            ) as logs:
                handle_event(event, publisher=Mock(return_value="message-id"))

        combined = "\n".join(logs.output)
        self.assertIn(event["detail"]["event_id"], combined)
        self.assertIn("device_id=env-sensor-001", combined)
        self.assertNotIn(json.dumps(event["detail"]), combined)

    def test_lambda_handler_keeps_two_argument_entry_point(self) -> None:
        event = self._fixture(ALERT_FIXTURES, "temperature-high.json")
        with patch.dict("os.environ", DEFAULT_ENVIRONMENT, clear=True):
            with patch(
                "src.alerting.environmental_alert.publish_alert",
                return_value="message-id",
            ) as publisher:
                result = lambda_handler(event, None)

        self.assertIsNone(result)
        publisher.assert_called_once()


if __name__ == "__main__":
    unittest.main()
