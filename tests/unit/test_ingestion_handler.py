"""Unit tests for the validation-only ingestion Lambda handler."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from simulator.config import SimulatorConfig
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
)
from simulator.sources.access_control import generate_access_control_events
from simulator.sources.energy import generate_energy_meter_events
from simulator.sources.environmental import generate_environmental_events
from simulator.sources.hvac import generate_hvac_events
from simulator.sources.room_booking import generate_room_booking_events
from src.ingestion.handler import VALIDATORS, handle_request, lambda_handler

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = PROJECT_ROOT / "tests" / "fixtures" / "sam"

GENERATORS = {
    ENVIRONMENTAL_SOURCE: generate_environmental_events,
    ENERGY_METER_SOURCE: generate_energy_meter_events,
    HVAC_SYSTEM_SOURCE: generate_hvac_events,
    ACCESS_CONTROL_SOURCE: generate_access_control_events,
    ROOM_BOOKING_SOURCE: generate_room_booking_events,
}


def _api_event(body: object, *, encoded: bool = False) -> dict[str, object]:
    return {
        "version": "2.0",
        "routeKey": "POST /events",
        "rawPath": "/events",
        "body": body,
        "isBase64Encoded": encoded,
    }


def _response_body(response: dict[str, object]) -> dict[str, object]:
    return json.loads(response["body"])


class IngestionHandlerTests(unittest.TestCase):
    def test_all_five_source_schemas_are_accepted(self) -> None:
        for source, generator in GENERATORS.items():
            event = next(
                generator(
                    SimulatorConfig.from_values(
                        source=source,
                        seed=42,
                        start_time="2026-07-24T08:00:00Z",
                    )
                )
            )

            publisher = Mock()
            response = handle_request(
                _api_event(json.dumps(event)),
                publisher=publisher,
            )
            body = _response_body(response)

            with self.subTest(source=source):
                self.assertEqual(response["statusCode"], 200)
                self.assertEqual(
                    response["headers"],
                    {"content-type": "application/json"},
                )
                self.assertFalse(response["isBase64Encoded"])
                self.assertTrue(body["accepted"])
                self.assertEqual(body["pipeline_stage"], "eventbridge")
                self.assertEqual(body["event_id"], event["event_id"])
                self.assertEqual(body["source"], source)
                self.assertEqual(body["event_type"], event["event_type"])
                self.assertEqual(
                    body["schema_version"],
                    event["schema_version"],
                )
                publisher.assert_called_once_with(event)

    def test_missing_empty_and_non_string_bodies_return_400(self) -> None:
        publisher = Mock()
        cases = (
            ({}, "missing_body"),
            (_api_event(None), "missing_body"),
            (_api_event(""), "missing_body"),
            (_api_event({"source": "environmental_sensor"}), "invalid_body_type"),
        )

        for event, expected_code in cases:
            response = handle_request(event, publisher=publisher)
            body = _response_body(response)
            with self.subTest(event=event):
                self.assertEqual(response["statusCode"], 400)
                self.assertEqual(body["error"]["code"], expected_code)
        publisher.assert_not_called()

    def test_malformed_and_non_object_json_return_400(self) -> None:
        publisher = Mock()
        cases = (
            ('{"source":', "malformed_json"),
            ("[]", "json_object_required"),
            ('"value"', "json_object_required"),
            ("42", "json_object_required"),
            ("true", "json_object_required"),
            ("null", "json_object_required"),
        )

        for raw_body, expected_code in cases:
            response = handle_request(
                _api_event(raw_body),
                publisher=publisher,
            )
            body = _response_body(response)
            with self.subTest(raw_body=raw_body):
                self.assertEqual(response["statusCode"], 400)
                self.assertEqual(body["error"]["code"], expected_code)
        publisher.assert_not_called()

    def test_valid_base64_body_is_accepted(self) -> None:
        simulator_event = next(
            generate_environmental_events(SimulatorConfig.from_values(seed=42))
        )
        encoded_body = base64.b64encode(
            json.dumps(simulator_event).encode("utf-8")
        ).decode("ascii")

        response = handle_request(
            _api_event(encoded_body, encoded=True),
            publisher=Mock(),
        )

        self.assertEqual(response["statusCode"], 200)

    def test_invalid_base64_and_utf8_return_400(self) -> None:
        publisher = Mock()
        invalid_utf8 = base64.b64encode(b"\xff\xfe").decode("ascii")
        cases = (
            ("not valid base64!", "invalid_base64"),
            (invalid_utf8, "invalid_utf8"),
        )

        for encoded_body, expected_code in cases:
            response = handle_request(
                _api_event(encoded_body, encoded=True),
                publisher=publisher,
            )
            body = _response_body(response)
            with self.subTest(expected_code=expected_code):
                self.assertEqual(response["statusCode"], 400)
                self.assertEqual(body["error"]["code"], expected_code)
        publisher.assert_not_called()

    def test_missing_unsupported_and_mixed_sources_return_stable_422(
        self,
    ) -> None:
        publisher = Mock()
        for source_context in ({}, {"source": "unknown"}, {"source": "mixed"}):
            response = handle_request(
                _api_event(json.dumps(source_context)),
                publisher=publisher,
            )
            body = _response_body(response)
            with self.subTest(source_context=source_context):
                self.assertEqual(response["statusCode"], 422)
                self.assertEqual(body["error"]["code"], "unsupported_source")
                self.assertEqual(
                    body["error"]["message"],
                    "Event source is missing or unsupported.",
                )
        publisher.assert_not_called()

    def test_schema_errors_return_stable_message_without_raw_detail(
        self,
    ) -> None:
        publisher = Mock()
        invalid_events = (
            {
                "source": "environmental_sensor",
                "private_marker": "must-not-be-returned",
            },
            {
                "source": "environmental_sensor",
                "schema_version": "999",
            },
        )

        for invalid_event in invalid_events:
            response = handle_request(
                _api_event(json.dumps(invalid_event)),
                publisher=publisher,
            )
            body = _response_body(response)
            with self.subTest(invalid_event=invalid_event):
                self.assertEqual(response["statusCode"], 422)
                self.assertEqual(
                    body,
                    {
                        "accepted": False,
                        "error": {
                            "code": "schema_validation_failed",
                            "message": (
                                "Event does not match the declared source schema."
                            ),
                        },
                    },
                )
                self.assertNotIn("private_marker", response["body"])
                self.assertNotIn("999", response["body"])
        publisher.assert_not_called()

    def test_publication_failure_returns_stable_503_without_raw_detail(
        self,
    ) -> None:
        simulator_event = next(
            generate_environmental_events(SimulatorConfig.from_values(seed=42))
        )
        publisher = Mock(
            side_effect=RuntimeError("internal-aws-sensitive-detail")
        )

        with self.assertLogs("src.ingestion.handler", level="ERROR"):
            response = handle_request(
                _api_event(json.dumps(simulator_event)),
                publisher=publisher,
            )

        self.assertEqual(response["statusCode"], 503)
        self.assertEqual(
            _response_body(response),
            {
                "accepted": False,
                "error": {
                    "code": "event_publication_failed",
                    "message": (
                        "The validated event could not be published."
                    ),
                },
            },
        )
        self.assertNotIn("internal-aws-sensitive-detail", response["body"])
        publisher.assert_called_once_with(simulator_event)

    def test_logs_publish_context_before_publisher_without_changing_response(
        self,
    ) -> None:
        simulator_event = next(
            generate_environmental_events(SimulatorConfig.from_values(seed=42))
        )
        publisher = Mock()

        with self.assertLogs(
            "src.ingestion.handler",
            level="INFO",
        ) as captured:
            response = handle_request(
                _api_event(json.dumps(simulator_event)),
                publisher=publisher,
            )

        self.assertEqual(response["statusCode"], 200)
        self.assertTrue(_response_body(response)["accepted"])
        publisher.assert_called_once_with(simulator_event)
        publication_start = next(
            message
            for message in captured.output
            if "event_publication_start" in message
        )
        self.assertIn(
            f"source={simulator_event['source']}",
            publication_start,
        )
        self.assertIn(
            f"event_type={simulator_event['event_type']}",
            publication_start,
        )
        self.assertIn(
            f"event_id={simulator_event['event_id']}",
            publication_start,
        )

    def test_unexpected_validator_failure_returns_generic_500(self) -> None:
        simulator_event = next(
            generate_environmental_events(SimulatorConfig.from_values(seed=42))
        )

        with patch.dict(
            VALIDATORS,
            {
                ENVIRONMENTAL_SOURCE: Mock(
                    side_effect=RuntimeError("internal-sensitive-detail")
                )
            },
        ):
            with self.assertLogs(
                "src.ingestion.handler",
                level="ERROR",
            ):
                response = lambda_handler(
                    _api_event(json.dumps(simulator_event)),
                    None,
                )

        body = _response_body(response)
        self.assertEqual(response["statusCode"], 500)
        self.assertEqual(body["error"]["code"], "internal_error")
        self.assertNotIn("internal-sensitive-detail", response["body"])

    def test_logs_do_not_contain_complete_request_body(self) -> None:
        marker = "unique-private-body-marker"
        invalid_event = {
            "source": "environmental_sensor",
            "unexpected": marker,
        }
        request_body = json.dumps(invalid_event)

        with self.assertLogs("src.ingestion.handler", level="INFO") as logs:
            response = lambda_handler(_api_event(request_body), None)

        self.assertEqual(response["statusCode"], 422)
        self.assertNotIn(request_body, "\n".join(logs.output))
        self.assertNotIn(marker, "\n".join(logs.output))

    def test_sam_fixtures_produce_expected_statuses(self) -> None:
        cases = (
            ("post-events-valid-environmental.json", 200),
            ("post-events-malformed-json.json", 400),
            ("post-events-invalid-schema.json", 422),
        )

        for fixture_name, expected_status in cases:
            fixture = json.loads(
                (FIXTURE_ROOT / fixture_name).read_text(encoding="utf-8")
            )
            response = handle_request(fixture, publisher=Mock())
            with self.subTest(fixture_name=fixture_name):
                self.assertEqual(response["statusCode"], expected_status)
                json.loads(response["body"])

    def test_every_response_has_proxy_json_contract(self) -> None:
        events = (
            _api_event("{}"),
            _api_event("not-json"),
            _api_event(None),
        )

        for event in events:
            with self.subTest(event=event):
                response = lambda_handler(event, None)
                self.assertIsInstance(response["statusCode"], int)
                self.assertEqual(
                    response["headers"]["content-type"],
                    "application/json",
                )
                self.assertFalse(response["isBase64Encoded"])
                self.assertIsInstance(json.loads(response["body"]), dict)

    def test_lambda_handler_delegates_to_real_publisher_boundary(self) -> None:
        simulator_event = next(
            generate_environmental_events(SimulatorConfig.from_values(seed=42))
        )

        with patch("src.ingestion.handler.publish_event") as publisher:
            response = lambda_handler(
                _api_event(json.dumps(simulator_event)),
                None,
            )

        self.assertEqual(response["statusCode"], 200)
        publisher.assert_called_once_with(simulator_event)


if __name__ == "__main__":
    unittest.main()
