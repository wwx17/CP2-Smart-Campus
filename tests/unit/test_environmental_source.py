"""Unit tests for deterministic environmental generation."""

import unittest
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import validate_environmental_event
from simulator.sources.environmental import generate_environmental_events


class EnvironmentalSourceTests(unittest.TestCase):
    def test_same_configuration_produces_identical_events(self) -> None:
        config = SimulatorConfig.from_values(
            count=3,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
        )

        first = list(generate_environmental_events(config))
        second = list(generate_environmental_events(config))

        self.assertEqual(first, second)

    def test_different_seeds_produce_different_events(self) -> None:
        first = list(
            generate_environmental_events(
                SimulatorConfig.from_values(seed=1)
            )
        )
        second = list(
            generate_environmental_events(
                SimulatorConfig.from_values(seed=2)
            )
        )

        self.assertNotEqual(first, second)

    def test_generated_uuid_is_standard_version_four(self) -> None:
        event = next(
            generate_environmental_events(
                SimulatorConfig.from_values(seed=42)
            )
        )
        event_id = UUID(event["event_id"])

        self.assertEqual(event_id.version, 4)
        self.assertEqual(event_id.variant, "specified in RFC 4122")

    def test_count_timestamps_ranges_and_schema(self) -> None:
        config = SimulatorConfig.from_values(
            count=3,
            seed=42,
            start_time="2026-07-24T08:00:00+08:00",
            interval_seconds=2.5,
        )

        events = list(generate_environmental_events(config))

        self.assertEqual(len(events), 3)
        self.assertEqual(
            [event["event_time"] for event in events],
            [
                "2026-07-24T00:00:00Z",
                "2026-07-24T00:00:02.500000Z",
                "2026-07-24T00:00:05Z",
            ],
        )
        for event in events:
            validate_environmental_event(event)
            self.assertGreaterEqual(
                event["data"]["temperature"]["value"], 18.0
            )
            self.assertLessEqual(
                event["data"]["temperature"]["value"], 30.0
            )
            self.assertGreaterEqual(event["data"]["humidity"]["value"], 30.0)
            self.assertLessEqual(event["data"]["humidity"]["value"], 80.0)


if __name__ == "__main__":
    unittest.main()
