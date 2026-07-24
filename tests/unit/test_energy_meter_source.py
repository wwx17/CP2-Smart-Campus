"""Unit tests for deterministic energy-meter generation."""

import unittest
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    ENERGY_METER_SOURCE,
    validate_energy_meter_event,
)
from simulator.sources.energy import generate_energy_meter_events


class EnergyMeterSourceTests(unittest.TestCase):
    def test_same_configuration_produces_identical_events(self) -> None:
        config = SimulatorConfig.from_values(
            source=ENERGY_METER_SOURCE,
            count=3,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
        )

        first = list(generate_energy_meter_events(config))
        second = list(generate_energy_meter_events(config))

        self.assertEqual(first, second)

    def test_different_seeds_produce_different_events(self) -> None:
        first = list(
            generate_energy_meter_events(
                SimulatorConfig.from_values(
                    source=ENERGY_METER_SOURCE,
                    seed=1,
                )
            )
        )
        second = list(
            generate_energy_meter_events(
                SimulatorConfig.from_values(
                    source=ENERGY_METER_SOURCE,
                    seed=2,
                )
            )
        )

        self.assertNotEqual(first, second)

    def test_events_have_valid_measurements_uuids_and_timestamps(self) -> None:
        config = SimulatorConfig.from_values(
            source=ENERGY_METER_SOURCE,
            count=3,
            seed=42,
            start_time="2026-07-24T08:00:00+08:00",
            interval_seconds=2.5,
        )

        events = list(generate_energy_meter_events(config))

        self.assertEqual(
            [event["event_time"] for event in events],
            [
                "2026-07-24T00:00:00Z",
                "2026-07-24T00:00:02.500000Z",
                "2026-07-24T00:00:05Z",
            ],
        )
        for event in events:
            validate_energy_meter_event(event)
            event_id = UUID(event["event_id"])
            self.assertEqual(event_id.version, 4)
            self.assertEqual(event_id.variant, "specified in RFC 4122")
            voltage = event["data"]["voltage"]["value"]
            current = event["data"]["current"]["value"]
            power = event["data"]["power_consumption"]["value"]
            self.assertGreaterEqual(voltage, 220.0)
            self.assertLessEqual(voltage, 240.0)
            self.assertGreaterEqual(current, 0.5)
            self.assertLessEqual(current, 20.0)
            self.assertGreaterEqual(power, 80.0)
            self.assertLessEqual(power, 4_800.0)
            self.assertEqual(voltage, round(voltage, 2))
            self.assertEqual(current, round(current, 2))
            self.assertEqual(power, round(power, 2))


if __name__ == "__main__":
    unittest.main()
