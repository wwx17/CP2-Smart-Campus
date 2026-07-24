"""Unit tests for the shared environmental event schema."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import (
    create_energy_meter_event,
    create_environmental_event,
    create_hvac_event,
    format_utc_timestamp,
    parse_aware_timestamp,
    validate_energy_meter_event,
    validate_environmental_event,
    validate_hvac_event,
)


class EventSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.event = create_environmental_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 8, tzinfo=timezone.utc),
            temperature=24.5,
            humidity=58.2,
            device_id="env-sensor-001",
            location_id="room-a101",
        )

    def test_valid_event_is_accepted(self) -> None:
        validate_environmental_event(self.event)

    def test_missing_field_is_rejected(self) -> None:
        del self.event["data"]["humidity"]

        with self.assertRaisesRegex(SchemaValidationError, "missing fields"):
            validate_environmental_event(self.event)

    def test_invalid_uuid_is_rejected(self) -> None:
        self.event["event_id"] = "not-a-uuid"

        with self.assertRaisesRegex(SchemaValidationError, "valid UUID"):
            validate_environmental_event(self.event)

    def test_naive_timestamp_is_rejected(self) -> None:
        self.event["event_time"] = "2026-07-24T08:00:00"

        with self.assertRaisesRegex(
            SchemaValidationError, "timezone information"
        ):
            validate_environmental_event(self.event)

    def test_utc_z_timestamp_is_accepted(self) -> None:
        parsed = parse_aware_timestamp("2026-07-24T08:00:00Z")

        self.assertEqual(parsed.tzinfo, timezone.utc)
        self.assertEqual(format_utc_timestamp(parsed), "2026-07-24T08:00:00Z")

    def test_offset_timestamp_is_normalised_to_utc(self) -> None:
        parsed = parse_aware_timestamp("2026-07-24T16:00:00+08:00")

        self.assertEqual(format_utc_timestamp(parsed), "2026-07-24T08:00:00Z")

    def test_naive_datetime_cannot_be_serialized(self) -> None:
        with self.assertRaisesRegex(
            SchemaValidationError, "timezone information"
        ):
            format_utc_timestamp(datetime(2026, 7, 24, 8))

    def test_measurement_boundaries_are_accepted(self) -> None:
        lower = deepcopy(self.event)
        lower["data"]["temperature"]["value"] = 18.0
        lower["data"]["humidity"]["value"] = 30.0
        upper = deepcopy(self.event)
        upper["data"]["temperature"]["value"] = 30.0
        upper["data"]["humidity"]["value"] = 80.0

        validate_environmental_event(lower)
        validate_environmental_event(upper)

    def test_out_of_range_measurement_is_rejected(self) -> None:
        self.event["data"]["humidity"]["value"] = 80.1

        with self.assertRaisesRegex(SchemaValidationError, "between"):
            validate_environmental_event(self.event)

    def test_boolean_and_non_finite_measurements_are_rejected(self) -> None:
        boolean_event = deepcopy(self.event)
        boolean_event["data"]["temperature"]["value"] = True
        infinite_event = deepcopy(self.event)
        infinite_event["data"]["temperature"]["value"] = float("inf")

        with self.assertRaisesRegex(SchemaValidationError, "numeric"):
            validate_environmental_event(boolean_event)
        with self.assertRaisesRegex(SchemaValidationError, "finite"):
            validate_environmental_event(infinite_event)

    def test_wrong_source_type_and_unit_are_rejected(self) -> None:
        cases = []
        wrong_source = deepcopy(self.event)
        wrong_source["source"] = "energy_meter"
        cases.append(wrong_source)
        wrong_type = deepcopy(self.event)
        wrong_type["event_type"] = "temperature_only"
        cases.append(wrong_type)
        wrong_unit = deepcopy(self.event)
        wrong_unit["data"]["temperature"]["unit"] = "fahrenheit"
        cases.append(wrong_unit)

        for event in cases:
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_environmental_event(event)

    def test_timezone_aware_datetime_serializes_as_utc_z(self) -> None:
        local_timezone = timezone(timedelta(hours=8))
        event = create_environmental_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 16, tzinfo=local_timezone),
            temperature=24.5,
            humidity=58.2,
            device_id="env-sensor-001",
            location_id="room-a101",
        )

        self.assertEqual(event["event_time"], "2026-07-24T08:00:00Z")

    def test_single_event_type_validators_reject_wrong_types(self) -> None:
        event_id = UUID("12345678-1234-4234-8234-123456789abc")
        event_time = datetime(2026, 7, 24, 8, tzinfo=timezone.utc)
        environmental = create_environmental_event(
            event_id=event_id,
            event_time=event_time,
            temperature=24.5,
            humidity=58.2,
            device_id="env-sensor-001",
            location_id="room-a101",
        )
        energy = create_energy_meter_event(
            event_id=event_id,
            event_time=event_time,
            voltage=230.0,
            current=10.0,
            power_consumption=2_070.0,
            device_id="energy-meter-001",
            location_id="building-a",
        )
        hvac = create_hvac_event(
            event_id=event_id,
            event_time=event_time,
            operating_status="cooling",
            fan_speed=1_000,
            room_temperature=24.3,
            device_id="hvac-unit-001",
            location_id="room-a101",
        )

        cases = (
            (environmental, validate_environmental_event),
            (energy, validate_energy_meter_event),
            (hvac, validate_hvac_event),
        )
        for event, validator in cases:
            event["event_type"] = "rfid_access"
            with self.subTest(source=event["source"]):
                with self.assertRaisesRegex(
                    SchemaValidationError,
                    "event_type must be",
                ):
                    validator(event)


if __name__ == "__main__":
    unittest.main()
