"""Unit tests for the isolated EventBridge publishing adapter."""

from __future__ import annotations

import json
import sys
import unittest
from unittest.mock import Mock, patch

from src.ingestion import eventbridge
from src.ingestion.eventbridge import (
    EVENT_DETAIL_TYPE,
    EVENT_SOURCE,
    EventPublicationError,
    publish_event,
)


class EventBridgePublisherTests(unittest.TestCase):
    def setUp(self) -> None:
        eventbridge._eventbridge_client = None

    def tearDown(self) -> None:
        eventbridge._eventbridge_client = None

    def test_exact_put_events_request_preserves_original_event(self) -> None:
        original_event = {
            "schema_version": "1.0",
            "event_id": "12345678-1234-4234-8234-123456789abc",
            "event_time": "2026-07-24T08:00:00Z",
            "source": "environmental_sensor",
            "event_type": "environmental_reading",
            "data": {
                "temperature": {"value": 24.3, "unit": "celsius"},
                "humidity": {"value": 50.0, "unit": "percent"},
            },
            "metadata": {
                "device_id": "env-sensor-001",
                "location_id": "room-a101",
            },
        }
        before = json.loads(json.dumps(original_event))
        client = Mock()
        client.put_events.return_value = {
            "FailedEntryCount": 0,
            "Entries": [{"EventId": "eventbridge-id"}],
        }

        with self.assertLogs(
            "src.ingestion.eventbridge",
            level="INFO",
        ) as captured:
            with patch.dict(
                "os.environ",
                {"EVENT_BUS_NAME": "smart-campus-dev-ingestion"},
                clear=True,
            ):
                publish_event(original_event, client=client)

        client.put_events.assert_called_once_with(
            Entries=[
                {
                    "EventBusName": "smart-campus-dev-ingestion",
                    "Source": EVENT_SOURCE,
                    "DetailType": EVENT_DETAIL_TYPE,
                    "Detail": json.dumps(
                        original_event,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                }
            ]
        )
        emitted_detail = json.loads(
            client.put_events.call_args.kwargs["Entries"][0]["Detail"]
        )
        self.assertEqual(emitted_detail, before)
        self.assertEqual(original_event, before)
        messages = "\n".join(captured.output)
        self.assertIn(
            "eventbridge_put_events_start "
            "event_bus_name=smart-campus-dev-ingestion",
            messages,
        )
        self.assertIn(
            "eventbridge_put_events_response "
            "failed_entry_count=0 event_id=eventbridge-id",
            messages,
        )

    def test_missing_or_blank_bus_name_never_calls_client(self) -> None:
        for environment in ({}, {"EVENT_BUS_NAME": "  "}):
            client = Mock()
            with self.subTest(environment=environment):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaises(EventPublicationError):
                        publish_event({}, client=client)
                client.put_events.assert_not_called()

    def test_sdk_failure_is_wrapped(self) -> None:
        client = Mock()
        client.put_events.side_effect = RuntimeError("secret SDK detail")

        with patch.dict(
            "os.environ",
            {"EVENT_BUS_NAME": "test-bus"},
            clear=True,
        ):
            with self.assertRaises(EventPublicationError) as raised:
                publish_event({}, client=client)

        self.assertNotIn("secret SDK detail", str(raised.exception))

    def test_partial_rejected_and_malformed_responses_fail(self) -> None:
        responses = (
            None,
            {},
            {"FailedEntryCount": False, "Entries": [{"EventId": "id"}]},
            {"FailedEntryCount": 1, "Entries": [{"ErrorCode": "Denied"}]},
            {"FailedEntryCount": 0},
            {"FailedEntryCount": 0, "Entries": {}},
            {"FailedEntryCount": 0, "Entries": []},
            {
                "FailedEntryCount": 0,
                "Entries": [{"EventId": "one"}, {"EventId": "two"}],
            },
            {"FailedEntryCount": 0, "Entries": [None]},
            {
                "FailedEntryCount": 0,
                "Entries": [{"ErrorCode": "InternalFailure"}],
            },
            {
                "FailedEntryCount": 0,
                "Entries": [{"ErrorMessage": "rejected"}],
            },
            {"FailedEntryCount": 0, "Entries": [{}]},
            {"FailedEntryCount": 0, "Entries": [{"EventId": ""}]},
        )

        for response in responses:
            client = Mock()
            client.put_events.return_value = response
            with self.subTest(response=response):
                with patch.dict(
                    "os.environ",
                    {"EVENT_BUS_NAME": "test-bus"},
                    clear=True,
                ):
                    with self.assertRaises(EventPublicationError):
                        publish_event({}, client=client)

    def test_sdk_client_is_lazy_and_module_cached(self) -> None:
        fake_client = Mock()
        fake_client.put_events.return_value = {
            "FailedEntryCount": 0,
            "Entries": [{"EventId": "id"}],
        }
        fake_boto3 = Mock()
        fake_boto3.client.return_value = fake_client

        with patch.dict(sys.modules, {"boto3": fake_boto3}):
            self.assertIsNone(eventbridge._eventbridge_client)
            fake_boto3.client.assert_not_called()
            with patch.dict(
                "os.environ",
                {"EVENT_BUS_NAME": "test-bus"},
                clear=True,
            ):
                eventbridge.publish_event({})
                eventbridge.publish_event({})

        fake_boto3.client.assert_called_once_with("events")
        self.assertEqual(fake_client.put_events.call_count, 2)


if __name__ == "__main__":
    unittest.main()
