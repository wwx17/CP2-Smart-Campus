"""Unit tests for the access-control event schema."""

from copy import deepcopy
from datetime import datetime, timezone
import unittest
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import (
    create_access_control_event,
    validate_access_control_event,
)


class AccessControlSchemaTests(unittest.TestCase):
    def create_event(
        self,
        *,
        event_type: str = "rfid_access",
        access_result: str = "granted",
        credential_type: str = "rfid_card",
    ) -> dict[str, object]:
        return create_access_control_event(
            event_id=UUID("12345678-1234-4234-8234-123456789abc"),
            event_time=datetime(2026, 7, 24, 8, tzinfo=timezone.utc),
            event_type=event_type,
            access_result=access_result,
            credential_type=credential_type,
            door_id="door-001",
            device_id="access-controller-001",
            location_id="building-a",
        )

    def test_granted_and_denied_rfid_events_are_valid(self) -> None:
        for result in ("granted", "denied"):
            with self.subTest(result=result):
                validate_access_control_event(
                    self.create_event(access_result=result)
                )

    def test_all_door_event_types_are_valid(self) -> None:
        for event_type in (
            "door_opened",
            "door_closed",
            "door_forced_open",
        ):
            with self.subTest(event_type=event_type):
                validate_access_control_event(
                    self.create_event(
                        event_type=event_type,
                        access_result="not_applicable",
                        credential_type="none",
                    )
                )

    def test_unknown_enums_are_rejected(self) -> None:
        cases = (
            ("badge_scan", "granted", "rfid_card"),
            ("rfid_access", "pending", "rfid_card"),
            ("rfid_access", "granted", "biometric"),
        )

        for event_type, result, credential in cases:
            with self.subTest(
                event_type=event_type,
                result=result,
                credential=credential,
            ):
                with self.assertRaises(SchemaValidationError):
                    self.create_event(
                        event_type=event_type,
                        access_result=result,
                        credential_type=credential,
                    )

    def test_rfid_cross_field_combinations_are_enforced(self) -> None:
        cases = (
            ("not_applicable", "rfid_card"),
            ("granted", "none"),
        )

        for result, credential in cases:
            with self.subTest(result=result, credential=credential):
                with self.assertRaises(SchemaValidationError):
                    self.create_event(
                        access_result=result,
                        credential_type=credential,
                    )

    def test_door_cross_field_combinations_are_enforced(self) -> None:
        cases = (
            ("granted", "none"),
            ("not_applicable", "rfid_card"),
        )

        for result, credential in cases:
            with self.subTest(result=result, credential=credential):
                with self.assertRaises(SchemaValidationError):
                    self.create_event(
                        event_type="door_opened",
                        access_result=result,
                        credential_type=credential,
                    )

    def test_missing_unexpected_and_invalid_door_fields_are_rejected(
        self,
    ) -> None:
        missing = self.create_event()
        del missing["data"]["door_id"]
        unexpected = self.create_event()
        unexpected["data"]["credential_id"] = "card-001"
        invalid_door = self.create_event()
        invalid_door["data"]["door_id"] = "Door 001"

        for event in (missing, unexpected, invalid_door):
            with self.subTest(event=event):
                with self.assertRaises(SchemaValidationError):
                    validate_access_control_event(event)


if __name__ == "__main__":
    unittest.main()
