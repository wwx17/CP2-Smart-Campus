"""Unit tests for deterministic HVAC generation."""

import unittest
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    HVAC_FAN_SPEED_RANGES_RPM,
    HVAC_SYSTEM_SOURCE,
    validate_hvac_event,
)
from simulator.sources.hvac import generate_hvac_events


class HvacSourceTests(unittest.TestCase):
    def test_complete_generated_sequence_is_reproducible(self) -> None:
        config = SimulatorConfig.from_values(
            source=HVAC_SYSTEM_SOURCE,
            count=3,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
        )

        events = list(generate_hvac_events(config))

        self.assertEqual(
            events,
            [
                {
                    "schema_version": "1.0",
                    "event_id": "bdd640fb-0667-4ad1-9c80-317fa3b1799d",
                    "event_time": "2026-07-24T08:00:00Z",
                    "source": "hvac_system",
                    "event_type": "hvac_status",
                    "data": {
                        "operating_status": "cooling",
                        "fan_speed": {"value": 820, "unit": "rpm"},
                        "room_temperature": {
                            "value": 19.95,
                            "unit": "celsius",
                        },
                    },
                    "metadata": {
                        "device_id": "hvac-unit-001",
                        "location_id": "room-a101",
                    },
                },
                {
                    "schema_version": "1.0",
                    "event_id": "e465e150-bd9c-46b3-ad3c-2d6d1a3d1fa7",
                    "event_time": "2026-07-24T08:00:05Z",
                    "source": "hvac_system",
                    "event_type": "hvac_status",
                    "data": {
                        "operating_status": "fan_only",
                        "fan_speed": {"value": 352, "unit": "rpm"},
                        "room_temperature": {
                            "value": 23.91,
                            "unit": "celsius",
                        },
                    },
                    "metadata": {
                        "device_id": "hvac-unit-001",
                        "location_id": "room-a101",
                    },
                },
                {
                    "schema_version": "1.0",
                    "event_id": "3b8faa18-37f8-488b-97fc-695a07a0ca6e",
                    "event_time": "2026-07-24T08:00:10Z",
                    "source": "hvac_system",
                    "event_type": "hvac_status",
                    "data": {
                        "operating_status": "fan_only",
                        "fan_speed": {"value": 661, "unit": "rpm"},
                        "room_temperature": {
                            "value": 25.86,
                            "unit": "celsius",
                        },
                    },
                    "metadata": {
                        "device_id": "hvac-unit-001",
                        "location_id": "room-a101",
                    },
                },
            ],
        )

    def test_different_seeds_produce_different_sequences(self) -> None:
        first = list(
            generate_hvac_events(
                SimulatorConfig.from_values(
                    source=HVAC_SYSTEM_SOURCE,
                    seed=1,
                )
            )
        )
        second = list(
            generate_hvac_events(
                SimulatorConfig.from_values(
                    source=HVAC_SYSTEM_SOURCE,
                    seed=2,
                )
            )
        )

        self.assertNotEqual(first, second)

    def test_events_have_valid_values_uuids_and_timestamps(self) -> None:
        config = SimulatorConfig.from_values(
            source=HVAC_SYSTEM_SOURCE,
            count=8,
            seed=42,
            start_time="2026-07-24T08:00:00+08:00",
            interval_seconds=2.5,
        )

        events = list(generate_hvac_events(config))

        self.assertEqual(len(events), 8)
        self.assertEqual(events[0]["event_time"], "2026-07-24T00:00:00Z")
        self.assertEqual(events[1]["event_time"], "2026-07-24T00:00:02.500000Z")
        for event in events:
            validate_hvac_event(event)
            event_id = UUID(event["event_id"])
            self.assertEqual(event_id.version, 4)
            self.assertEqual(event_id.variant, "specified in RFC 4122")
            status = event["data"]["operating_status"]
            fan_speed = event["data"]["fan_speed"]["value"]
            temperature = event["data"]["room_temperature"]["value"]
            minimum, maximum = HVAC_FAN_SPEED_RANGES_RPM[status]
            self.assertIs(type(fan_speed), int)
            self.assertGreaterEqual(fan_speed, minimum)
            self.assertLessEqual(fan_speed, maximum)
            self.assertGreaterEqual(temperature, 18.0)
            self.assertLessEqual(temperature, 32.0)
            self.assertEqual(temperature, round(temperature, 2))


if __name__ == "__main__":
    unittest.main()
