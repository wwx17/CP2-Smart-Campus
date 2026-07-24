"""Unit tests for deterministic access-control generation."""

from collections import Counter
import hashlib
import json
import unittest
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    validate_access_control_event,
)
from simulator.sources.access_control import (
    ACCESS_EVENT_TYPE_WEIGHTS,
    ACCESS_EVENT_TYPE_WEIGHT_TOTAL,
    RFID_OUTCOME_WEIGHTS,
    RFID_OUTCOME_WEIGHT_TOTAL,
    SYNTHETIC_DOOR_IDS,
    generate_access_control_events,
)


class AccessControlSourceTests(unittest.TestCase):
    def test_configured_weights_sum_to_one_hundred(self) -> None:
        self.assertEqual(
            ACCESS_EVENT_TYPE_WEIGHT_TOTAL,
            sum(weight for _, weight in ACCESS_EVENT_TYPE_WEIGHTS),
        )
        self.assertEqual(ACCESS_EVENT_TYPE_WEIGHT_TOTAL, 100)
        self.assertEqual(
            RFID_OUTCOME_WEIGHT_TOTAL,
            sum(weight for _, weight in RFID_OUTCOME_WEIGHTS),
        )
        self.assertEqual(RFID_OUTCOME_WEIGHT_TOTAL, 100)

    def test_complete_generated_sequence_is_reproducible(self) -> None:
        config = SimulatorConfig.from_values(
            source=ACCESS_CONTROL_SOURCE,
            count=5,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
            location_id="building-a",
        )

        first = list(generate_access_control_events(config))
        second = list(generate_access_control_events(config))
        canonical_sequence = json.dumps(
            first,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()

        self.assertEqual(first, second)
        self.assertEqual(len(first), 5)
        self.assertEqual(
            hashlib.sha256(canonical_sequence).hexdigest(),
            "8e8ff6f13bdac93ef74a40fdf92fc6f937f10d5024a14fddcc6c736ddcfc85b9",
        )

    def test_different_seeds_produce_different_sequences(self) -> None:
        first = list(
            generate_access_control_events(
                SimulatorConfig.from_values(
                    source=ACCESS_CONTROL_SOURCE,
                    seed=1,
                )
            )
        )
        second = list(
            generate_access_control_events(
                SimulatorConfig.from_values(
                    source=ACCESS_CONTROL_SOURCE,
                    seed=2,
                )
            )
        )

        self.assertNotEqual(first, second)

    def test_events_are_valid_independent_samples(self) -> None:
        config = SimulatorConfig.from_values(
            source=ACCESS_CONTROL_SOURCE,
            count=12,
            seed=42,
            start_time="2026-07-24T08:00:00+08:00",
            interval_seconds=2.5,
        )

        events = list(generate_access_control_events(config))

        self.assertEqual(events[0]["event_time"], "2026-07-24T00:00:00Z")
        self.assertEqual(events[1]["event_time"], "2026-07-24T00:00:02.500000Z")
        for event in events:
            validate_access_control_event(event)
            event_id = UUID(event["event_id"])
            self.assertEqual(event_id.version, 4)
            self.assertEqual(event_id.variant, "specified in RFC 4122")
            self.assertIn(event["data"]["door_id"], SYNTHETIC_DOOR_IDS)

    def test_seeded_distribution_matches_documented_ranges(self) -> None:
        events = list(
            generate_access_control_events(
                SimulatorConfig.from_values(
                    source=ACCESS_CONTROL_SOURCE,
                    count=10_000,
                    seed=2026,
                )
            )
        )
        event_counts = Counter(event["event_type"] for event in events)
        rfid_events = [
            event for event in events
            if event["event_type"] == "rfid_access"
        ]
        granted_count = sum(
            event["data"]["access_result"] == "granted"
            for event in rfid_events
        )

        self.assertGreater(event_counts["rfid_access"] / 10_000, 0.77)
        self.assertLess(event_counts["rfid_access"] / 10_000, 0.83)
        self.assertGreater(event_counts["door_forced_open"] / 10_000, 0.01)
        self.assertLess(event_counts["door_forced_open"] / 10_000, 0.03)
        self.assertGreater(granted_count / len(rfid_events), 0.90)
        self.assertLess(granted_count / len(rfid_events), 0.94)


if __name__ == "__main__":
    unittest.main()
