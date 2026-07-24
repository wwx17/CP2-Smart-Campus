"""Unit tests for the energy-meter event schema."""

from copy import deepcopy
from datetime import datetime, timezone
import unittest
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import (
    POWER_VALIDATION_TOLERANCE_WATTS,
    create_energy_meter_event,
    validate_energy_meter_event,
)


class EnergyMeterSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.event = create_energy_meter_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 8, tzinfo=timezone.utc),
            voltage=230.0,
            current=10.0,
            power_consumption=2_070.0,
            device_id="energy-meter-001",
            location_id="building-a",
        )

    def test_valid_event_is_accepted(self) -> None:
        validate_energy_meter_event(self.event)

    def test_exact_source_type_fields_and_units_are_required(self) -> None:
        cases = []
        wrong_source = deepcopy(self.event)
        wrong_source["source"] = "environmental_sensor"
        cases.append(wrong_source)
        wrong_type = deepcopy(self.event)
        wrong_type["event_type"] = "energy_usage"
        cases.append(wrong_type)
        missing_field = deepcopy(self.event)
        del missing_field["data"]["current"]
        cases.append(missing_field)
        wrong_unit = deepcopy(self.event)
        wrong_unit["data"]["voltage"]["unit"] = "kilovolt"
        cases.append(wrong_unit)

        for event in cases:
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_energy_meter_event(event)

    def test_measurement_boundaries_are_accepted(self) -> None:
        lower = deepcopy(self.event)
        lower["data"]["voltage"]["value"] = 220.0
        lower["data"]["current"]["value"] = 0.5
        lower["data"]["power_consumption"]["value"] = 80.0
        upper = deepcopy(self.event)
        upper["data"]["voltage"]["value"] = 240.0
        upper["data"]["current"]["value"] = 20.0
        upper["data"]["power_consumption"]["value"] = 4_800.0

        validate_energy_meter_event(lower)
        validate_energy_meter_event(upper)

    def test_invalid_numeric_values_are_rejected(self) -> None:
        cases = [True, float("inf"), "230"]

        for value in cases:
            event = deepcopy(self.event)
            event["data"]["voltage"]["value"] = value
            with self.subTest(value=value):
                with self.assertRaises(SchemaValidationError):
                    validate_energy_meter_event(event)

    def test_upper_rounding_tolerance_boundary_is_accepted(self) -> None:
        self.event["data"]["power_consumption"]["value"] = (
            2_300.0 + POWER_VALIDATION_TOLERANCE_WATTS
        )

        validate_energy_meter_event(self.event)

    def test_above_upper_rounding_tolerance_is_rejected(self) -> None:
        self.event["data"]["power_consumption"]["value"] = (
            2_300.0 + POWER_VALIDATION_TOLERANCE_WATTS + 0.01
        )

        with self.assertRaisesRegex(SchemaValidationError, "exceeds"):
            validate_energy_meter_event(self.event)

    def test_lower_rounding_tolerance_boundary_is_accepted(self) -> None:
        self.event["data"]["power_consumption"]["value"] = (
            0.70 * 2_300.0 - POWER_VALIDATION_TOLERANCE_WATTS
        )

        validate_energy_meter_event(self.event)

    def test_below_lower_rounding_tolerance_is_rejected(self) -> None:
        self.event["data"]["power_consumption"]["value"] = (
            0.70 * 2_300.0 - POWER_VALIDATION_TOLERANCE_WATTS - 0.01
        )

        with self.assertRaisesRegex(SchemaValidationError, "power factor"):
            validate_energy_meter_event(self.event)


if __name__ == "__main__":
    unittest.main()
