"""Unit tests for simulator configuration."""

import unittest

from simulator.config import SimulatorConfig
from simulator.errors import ConfigurationError
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
)


class SimulatorConfigTests(unittest.TestCase):
    def test_defaults_are_valid_and_timezone_aware(self) -> None:
        config = SimulatorConfig.from_values()

        self.assertIsNotNone(config.start_time.tzinfo)
        self.assertEqual(config.start_time.utcoffset().total_seconds(), 0)
        self.assertEqual(config.seed, 0)

    def test_naive_start_time_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "timezone"):
            SimulatorConfig.from_values(
                start_time="2026-07-24T08:00:00"
            )

    def test_invalid_count_interval_and_log_level_are_rejected(self) -> None:
        invalid_values = (
            {"count": 0},
            {"count": 10_001},
            {"interval_seconds": -0.1},
            {"log_level": "VERBOSE"},
        )

        for values in invalid_values:
            with self.subTest(values=values):
                with self.assertRaises(ConfigurationError):
                    SimulatorConfig.from_values(**values)

    def test_source_specific_implicit_device_defaults(self) -> None:
        environmental = SimulatorConfig.from_values(
            source=ENVIRONMENTAL_SOURCE
        )
        energy = SimulatorConfig.from_values(source=ENERGY_METER_SOURCE)
        hvac = SimulatorConfig.from_values(source=HVAC_SYSTEM_SOURCE)
        access_control = SimulatorConfig.from_values(
            source=ACCESS_CONTROL_SOURCE
        )
        room_booking = SimulatorConfig.from_values(
            source=ROOM_BOOKING_SOURCE
        )

        self.assertEqual(environmental.device_id, "env-sensor-001")
        self.assertEqual(energy.device_id, "energy-meter-001")
        self.assertEqual(hvac.device_id, "hvac-unit-001")
        self.assertEqual(
            access_control.device_id,
            "access-controller-001",
        )
        self.assertEqual(room_booking.device_id, "booking-system-001")

    def test_explicit_device_id_is_never_overwritten(self) -> None:
        for source in (
            ENVIRONMENTAL_SOURCE,
            ENERGY_METER_SOURCE,
            HVAC_SYSTEM_SOURCE,
            ACCESS_CONTROL_SOURCE,
            ROOM_BOOKING_SOURCE,
        ):
            with self.subTest(source=source):
                config = SimulatorConfig.from_values(
                    source=source,
                    device_id="custom-device-007",
                )
                self.assertEqual(config.device_id, "custom-device-007")

    def test_unsupported_source_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "source"):
            SimulatorConfig.from_values(source="unsupported_source")


if __name__ == "__main__":
    unittest.main()
