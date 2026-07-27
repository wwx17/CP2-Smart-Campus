"""Tests for synthetic deployment verification events."""

from __future__ import annotations

from datetime import UTC, datetime
import unittest

from simulator.schema import validate_environmental_event
from operations.verification_events import create_verification_events


class VerificationEventTests(unittest.TestCase):
    def test_complete_sequence_is_deterministic_and_schema_valid(self) -> None:
        arguments = {
            "run_id": "verify-0123456789abcdef",
            "start_time": datetime(2026, 7, 28, 1, 2, 3, tzinfo=UTC),
        }
        first = create_verification_events(**arguments)
        second = create_verification_events(**arguments)

        self.assertEqual(first, second)
        self.assertNotEqual(first.normal["event_id"], first.breach["event_id"])
        for event in (first.normal, first.breach):
            validate_environmental_event(event)
            self.assertTrue(event["metadata"]["device_id"].startswith("verify-"))
            self.assertTrue(event["metadata"]["location_id"].startswith("verify-"))
        self.assertEqual(first.normal["data"]["temperature"]["value"], 24.0)
        self.assertEqual(first.breach["data"]["temperature"]["value"], 30.0)
        self.assertEqual(first.breach["data"]["humidity"]["value"], 80.0)

    def test_invalid_run_id_and_naive_timestamp_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            create_verification_events(
                "not-prefixed",
                start_time=datetime(2026, 7, 28, tzinfo=UTC),
            )
        with self.assertRaises(ValueError):
            create_verification_events(
                "verify-0123456789abcdef",
                start_time=datetime(2026, 7, 28),
            )


if __name__ == "__main__":
    unittest.main()
