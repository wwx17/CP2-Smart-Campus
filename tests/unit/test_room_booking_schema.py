"""Unit tests for the room-booking event schema."""

from copy import deepcopy
from datetime import datetime, timezone
import unittest
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import (
    create_room_booking_event,
    validate_room_booking_event,
)


class RoomBookingSchemaTests(unittest.TestCase):
    def create_event(
        self,
        *,
        booking_status: str = "confirmed",
        booking_duration_minutes: int = 60,
        attendee_count: int = 8,
    ) -> dict[str, object]:
        return create_room_booking_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 8, tzinfo=timezone.utc),
            booking_status=booking_status,
            room_id="room-a101",
            booking_duration_minutes=booking_duration_minutes,
            attendee_count=attendee_count,
            device_id="booking-system-001",
            location_id="campus-main",
        )

    def test_all_booking_statuses_accept_valid_cross_fields(self) -> None:
        cases = (
            ("confirmed", 1),
            ("checked_in", 30),
            ("completed", 8),
            ("cancelled", 0),
            ("no_show", 0),
        )

        for status, attendee_count in cases:
            with self.subTest(status=status):
                validate_room_booking_event(
                    self.create_event(
                        booking_status=status,
                        attendee_count=attendee_count,
                    )
                )

    def test_all_approved_durations_are_accepted(self) -> None:
        for duration in (30, 60, 90, 120, 180):
            with self.subTest(duration=duration):
                validate_room_booking_event(
                    self.create_event(booking_duration_minutes=duration)
                )

    def test_duration_requires_strict_python_integer(self) -> None:
        for duration in (True, 60.5, 60.0):
            with self.subTest(duration=duration):
                with self.assertRaisesRegex(
                    SchemaValidationError,
                    "Python integer",
                ):
                    self.create_event(booking_duration_minutes=duration)

    def test_attendee_count_requires_strict_python_integer(self) -> None:
        for attendee_count in (True, 8.5, 8.0):
            with self.subTest(attendee_count=attendee_count):
                with self.assertRaisesRegex(
                    SchemaValidationError,
                    "Python integer",
                ):
                    self.create_event(attendee_count=attendee_count)

    def test_unsupported_duration_and_attendee_boundaries_are_rejected(
        self,
    ) -> None:
        invalid_events = (
            {"booking_duration_minutes": 45},
            {"attendee_count": 0},
            {"attendee_count": 31},
        )

        for values in invalid_events:
            with self.subTest(values=values):
                with self.assertRaises(SchemaValidationError):
                    self.create_event(**values)

    def test_status_attendee_cross_fields_are_enforced(self) -> None:
        cases = (
            ("confirmed", 0),
            ("checked_in", 0),
            ("completed", 0),
            ("cancelled", 1),
            ("no_show", 1),
        )

        for status, attendee_count in cases:
            with self.subTest(status=status):
                with self.assertRaises(SchemaValidationError):
                    self.create_event(
                        booking_status=status,
                        attendee_count=attendee_count,
                    )

    def test_unknown_status_wrong_event_type_and_invalid_room_are_rejected(
        self,
    ) -> None:
        unknown_status = self.create_event()
        unknown_status["data"]["booking_status"] = "pending"
        wrong_event_type = self.create_event()
        wrong_event_type["event_type"] = "occupancy_update"
        invalid_room = self.create_event()
        invalid_room["data"]["room_id"] = "Room A101"

        for event in (unknown_status, wrong_event_type, invalid_room):
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_room_booking_event(event)

    def test_missing_and_unexpected_fields_are_rejected(self) -> None:
        missing = self.create_event()
        del missing["data"]["room_id"]
        unexpected = self.create_event()
        unexpected["data"]["booking_id"] = "booking-001"

        for event in (missing, unexpected):
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_room_booking_event(event)


if __name__ == "__main__":
    unittest.main()
