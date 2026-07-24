"""Unit tests for the HVAC event schema."""

from copy import deepcopy
from datetime import datetime, timezone
import unittest
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import create_hvac_event, validate_hvac_event


class HvacSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.event = create_hvac_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 8, tzinfo=timezone.utc),
            operating_status="cooling",
            fan_speed=1_000,
            room_temperature=24.3,
            device_id="hvac-unit-001",
            location_id="room-a101",
        )

    def test_valid_event_is_accepted(self) -> None:
        validate_hvac_event(self.event)

    def test_exact_source_type_fields_and_units_are_required(self) -> None:
        cases = []
        wrong_source = deepcopy(self.event)
        wrong_source["source"] = "environmental_sensor"
        cases.append(wrong_source)
        wrong_type = deepcopy(self.event)
        wrong_type["event_type"] = "hvac_reading"
        cases.append(wrong_type)
        missing_field = deepcopy(self.event)
        del missing_field["data"]["fan_speed"]
        cases.append(missing_field)
        wrong_unit = deepcopy(self.event)
        wrong_unit["data"]["fan_speed"]["unit"] = "percent"
        cases.append(wrong_unit)

        for event in cases:
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_hvac_event(event)

    def test_unknown_operating_status_is_rejected(self) -> None:
        self.event["data"]["operating_status"] = "heating"

        with self.assertRaisesRegex(SchemaValidationError, "operating_status"):
            validate_hvac_event(self.event)

    def test_fan_speed_accepts_python_integer(self) -> None:
        self.event["data"]["fan_speed"]["value"] = 600

        validate_hvac_event(self.event)

    def test_fan_speed_rejects_boolean(self) -> None:
        self.event["data"]["fan_speed"]["value"] = True

        with self.assertRaisesRegex(SchemaValidationError, "Python integer"):
            validate_hvac_event(self.event)

    def test_fan_speed_rejects_fractional_float(self) -> None:
        self.event["data"]["fan_speed"]["value"] = 600.5

        with self.assertRaisesRegex(SchemaValidationError, "Python integer"):
            validate_hvac_event(self.event)

    def test_fan_speed_rejects_whole_number_float(self) -> None:
        self.event["data"]["fan_speed"]["value"] = 600.0

        with self.assertRaisesRegex(SchemaValidationError, "Python integer"):
            validate_hvac_event(self.event)

    def test_fan_speed_strict_integer_regression_after_helper_reuse(
        self,
    ) -> None:
        accepted = deepcopy(self.event)
        accepted["data"]["fan_speed"]["value"] = 600
        validate_hvac_event(accepted)

        for value in (True, 600.5, 600.0):
            rejected = deepcopy(self.event)
            rejected["data"]["fan_speed"]["value"] = value
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    SchemaValidationError,
                    "Python integer",
                ):
                    validate_hvac_event(rejected)

    def test_status_specific_fan_speed_boundaries_are_accepted(self) -> None:
        cases = (
            ("off", 0),
            ("cooling", 600),
            ("cooling", 1_500),
            ("fan_only", 300),
            ("fan_only", 900),
        )

        for status, fan_speed in cases:
            event = deepcopy(self.event)
            event["data"]["operating_status"] = status
            event["data"]["fan_speed"]["value"] = fan_speed
            with self.subTest(status=status, fan_speed=fan_speed):
                validate_hvac_event(event)

    def test_status_specific_invalid_fan_speeds_are_rejected(self) -> None:
        cases = (
            ("off", 1),
            ("cooling", 599),
            ("cooling", 1_501),
            ("fan_only", 299),
            ("fan_only", 901),
        )

        for status, fan_speed in cases:
            event = deepcopy(self.event)
            event["data"]["operating_status"] = status
            event["data"]["fan_speed"]["value"] = fan_speed
            with self.subTest(status=status, fan_speed=fan_speed):
                with self.assertRaises(SchemaValidationError):
                    validate_hvac_event(event)

    def test_room_temperature_boundaries_are_accepted(self) -> None:
        for temperature in (18.0, 32.0):
            event = deepcopy(self.event)
            event["data"]["room_temperature"]["value"] = temperature
            with self.subTest(temperature=temperature):
                validate_hvac_event(event)

    def test_invalid_room_temperature_values_are_rejected(self) -> None:
        for temperature in (17.99, 32.01, True, float("inf")):
            event = deepcopy(self.event)
            event["data"]["room_temperature"]["value"] = temperature
            with self.subTest(temperature=temperature):
                with self.assertRaises(SchemaValidationError):
                    validate_hvac_event(event)


if __name__ == "__main__":
    unittest.main()
