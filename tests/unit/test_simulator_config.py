"""Unit tests for simulator configuration."""

import unittest

from simulator.config import (
    INDIVIDUAL_SOURCES,
    MIXED_SOURCE,
    SimulatorConfig,
)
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

    def test_mixed_default_weights_use_canonical_order(self) -> None:
        config = SimulatorConfig.from_values(source=MIXED_SOURCE)

        self.assertEqual(
            tuple(source for source, _ in config.source_weights),
            INDIVIDUAL_SOURCES,
        )
        self.assertEqual(
            tuple(weight for _, weight in config.source_weights),
            (20, 20, 20, 20, 20),
        )
        self.assertIsNone(config.device_id)

    def test_custom_weights_are_normalized_to_canonical_order(self) -> None:
        weights = (
            "room_booking_system=10,access_control_system=15,"
            "hvac_system=20,energy_meter=25,environmental_sensor=30"
        )

        config = SimulatorConfig.from_values(
            source=MIXED_SOURCE,
            source_weights=weights,
        )

        self.assertEqual(
            config.source_weights,
            (
                ("environmental_sensor", 30),
                ("energy_meter", 25),
                ("hvac_system", 20),
                ("access_control_system", 15),
                ("room_booking_system", 10),
            ),
        )

    def test_invalid_mixed_weights_are_rejected(self) -> None:
        valid_prefix = (
            "environmental_sensor=20,energy_meter=20,hvac_system=20,"
            "access_control_system=20,"
        )
        invalid_weights = (
            valid_prefix + "room_booking_system=-1",
            valid_prefix + "room_booking_system=20.5",
            valid_prefix + "unknown_source=20",
            (
                "environmental_sensor=20,environmental_sensor=20,"
                "energy_meter=20,hvac_system=20,"
                "access_control_system=20,room_booking_system=20"
            ),
            "environmental_sensor=100",
            (
                "environmental_sensor=0,energy_meter=0,hvac_system=0,"
                "access_control_system=0,room_booking_system=0"
            ),
        )

        for weights in invalid_weights:
            with self.subTest(weights=weights):
                with self.assertRaises(ConfigurationError):
                    SimulatorConfig.from_values(
                        source=MIXED_SOURCE,
                        source_weights=weights,
                    )

    def test_mixed_rejects_device_id_and_single_rejects_weights(self) -> None:
        with self.assertRaises(ConfigurationError):
            SimulatorConfig.from_values(
                source=MIXED_SOURCE,
                device_id="shared-device-001",
            )
        with self.assertRaises(ConfigurationError):
            SimulatorConfig.from_values(
                source=ENVIRONMENTAL_SOURCE,
                source_weights=(
                    "environmental_sensor=20,energy_meter=20,hvac_system=20,"
                    "access_control_system=20,room_booking_system=20"
                ),
            )


if __name__ == "__main__":
    unittest.main()
