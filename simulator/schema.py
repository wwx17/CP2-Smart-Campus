"""Shared event schema creation, timestamp handling, and validation."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import re
from typing import Any
from uuid import UUID

from simulator.errors import SchemaValidationError

SCHEMA_VERSION = "1.0"
ENVIRONMENTAL_SOURCE = "environmental_sensor"
ENVIRONMENTAL_EVENT_TYPE = "environmental_reading"
TEMPERATURE_MIN_CELSIUS = 18.0
TEMPERATURE_MAX_CELSIUS = 30.0
HUMIDITY_MIN_PERCENT = 30.0
HUMIDITY_MAX_PERCENT = 80.0
ENERGY_METER_SOURCE = "energy_meter"
ENERGY_METER_EVENT_TYPE = "energy_reading"
VOLTAGE_MIN_VOLTS = 220.0
VOLTAGE_MAX_VOLTS = 240.0
CURRENT_MIN_AMPERES = 0.5
CURRENT_MAX_AMPERES = 20.0
POWER_MIN_WATTS = 80.0
POWER_MAX_WATTS = 4_800.0
MINIMUM_PLAUSIBLE_POWER_FACTOR = 0.70
POWER_VALIDATION_TOLERANCE_WATTS = 1.50
HVAC_SYSTEM_SOURCE = "hvac_system"
HVAC_EVENT_TYPE = "hvac_status"
HVAC_OPERATING_STATUSES = ("off", "cooling", "fan_only")
HVAC_FAN_SPEED_RANGES_RPM = {
    "off": (0, 0),
    "cooling": (600, 1_500),
    "fan_only": (300, 900),
}
HVAC_ROOM_TEMPERATURE_MIN_CELSIUS = 18.0
HVAC_ROOM_TEMPERATURE_MAX_CELSIUS = 32.0
ACCESS_CONTROL_SOURCE = "access_control_system"
ACCESS_CONTROL_EVENT_TYPES = (
    "rfid_access",
    "door_opened",
    "door_closed",
    "door_forced_open",
)
ACCESS_RESULTS = ("granted", "denied", "not_applicable")
CREDENTIAL_TYPES = ("rfid_card", "none")
ROOM_BOOKING_SOURCE = "room_booking_system"
ROOM_BOOKING_EVENT_TYPE = "room_booking_event"
BOOKING_STATUSES = (
    "confirmed",
    "checked_in",
    "completed",
    "cancelled",
    "no_show",
)
BOOKING_DURATIONS_MINUTES = (30, 60, 90, 120, 180)
ATTENDEE_COUNT_MINIMUM = 0
ATTENDEE_COUNT_MAXIMUM = 30

_IDENTIFIER_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_EVENT_FIELDS = {
    "schema_version",
    "event_id",
    "event_time",
    "source",
    "event_type",
    "data",
    "metadata",
}


def parse_aware_timestamp(value: str) -> datetime:
    """Parse an ISO 8601 timestamp and return a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value:
        raise SchemaValidationError("event_time must be a non-empty ISO 8601 string")

    normalized = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    try:
        timestamp = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise SchemaValidationError(
            "event_time must be a valid ISO 8601 timestamp"
        ) from exc

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise SchemaValidationError(
            "event_time must include timezone information"
        )

    return timestamp.astimezone(timezone.utc)


def format_utc_timestamp(timestamp: datetime) -> str:
    """Serialize a timezone-aware datetime in UTC with a trailing ``Z``."""
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise SchemaValidationError(
            "timestamp must include timezone information"
        )

    utc_timestamp = timestamp.astimezone(timezone.utc)
    return utc_timestamp.isoformat().replace("+00:00", "Z")


def create_environmental_event(
    *,
    event_id: UUID,
    event_time: datetime,
    temperature: float,
    humidity: float,
    device_id: str,
    location_id: str,
) -> dict[str, Any]:
    """Create and validate one environmental reading event."""
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "event_time": format_utc_timestamp(event_time),
        "source": ENVIRONMENTAL_SOURCE,
        "event_type": ENVIRONMENTAL_EVENT_TYPE,
        "data": {
            "temperature": {
                "value": temperature,
                "unit": "celsius",
            },
            "humidity": {
                "value": humidity,
                "unit": "percent",
            },
        },
        "metadata": {
            "device_id": device_id,
            "location_id": location_id,
        },
    }
    validate_environmental_event(event)
    return event


def validate_environmental_event(event: dict[str, Any]) -> None:
    """Validate the version 1.0 environmental event contract."""
    _validate_event_envelope(
        event,
        expected_source=ENVIRONMENTAL_SOURCE,
        expected_event_type=ENVIRONMENTAL_EVENT_TYPE,
    )

    data = event["data"]
    if not isinstance(data, dict):
        raise SchemaValidationError("data must be a JSON object")
    _require_exact_fields(data, {"temperature", "humidity"}, "data")
    _validate_measurement(
        data["temperature"],
        name="temperature",
        expected_unit="celsius",
        minimum=TEMPERATURE_MIN_CELSIUS,
        maximum=TEMPERATURE_MAX_CELSIUS,
    )
    _validate_measurement(
        data["humidity"],
        name="humidity",
        expected_unit="percent",
        minimum=HUMIDITY_MIN_PERCENT,
        maximum=HUMIDITY_MAX_PERCENT,
    )

    _validate_metadata(event["metadata"])


def create_energy_meter_event(
    *,
    event_id: UUID,
    event_time: datetime,
    voltage: float,
    current: float,
    power_consumption: float,
    device_id: str,
    location_id: str,
) -> dict[str, Any]:
    """Create and validate one energy-meter reading event."""
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "event_time": format_utc_timestamp(event_time),
        "source": ENERGY_METER_SOURCE,
        "event_type": ENERGY_METER_EVENT_TYPE,
        "data": {
            "voltage": {
                "value": voltage,
                "unit": "volt",
            },
            "current": {
                "value": current,
                "unit": "ampere",
            },
            "power_consumption": {
                "value": power_consumption,
                "unit": "watt",
            },
        },
        "metadata": {
            "device_id": device_id,
            "location_id": location_id,
        },
    }
    validate_energy_meter_event(event)
    return event


def validate_energy_meter_event(event: dict[str, Any]) -> None:
    """Validate the version 1.0 energy-meter event contract."""
    _validate_event_envelope(
        event,
        expected_source=ENERGY_METER_SOURCE,
        expected_event_type=ENERGY_METER_EVENT_TYPE,
    )

    data = event["data"]
    if not isinstance(data, dict):
        raise SchemaValidationError("data must be a JSON object")
    _require_exact_fields(
        data,
        {"voltage", "current", "power_consumption"},
        "data",
    )
    _validate_measurement(
        data["voltage"],
        name="voltage",
        expected_unit="volt",
        minimum=VOLTAGE_MIN_VOLTS,
        maximum=VOLTAGE_MAX_VOLTS,
    )
    _validate_measurement(
        data["current"],
        name="current",
        expected_unit="ampere",
        minimum=CURRENT_MIN_AMPERES,
        maximum=CURRENT_MAX_AMPERES,
    )
    _validate_measurement(
        data["power_consumption"],
        name="power_consumption",
        expected_unit="watt",
        minimum=POWER_MIN_WATTS,
        maximum=POWER_MAX_WATTS,
    )

    voltage = data["voltage"]["value"]
    current = data["current"]["value"]
    power_consumption = data["power_consumption"]["value"]
    apparent_power = voltage * current
    upper_limit = apparent_power + POWER_VALIDATION_TOLERANCE_WATTS
    lower_limit = (
        MINIMUM_PLAUSIBLE_POWER_FACTOR * apparent_power
        - POWER_VALIDATION_TOLERANCE_WATTS
    )
    if power_consumption > upper_limit:
        raise SchemaValidationError(
            "power_consumption.value exceeds voltage times current "
            f"plus the {POWER_VALIDATION_TOLERANCE_WATTS:.2f}-watt tolerance"
        )
    if power_consumption < lower_limit:
        raise SchemaValidationError(
            "power_consumption.value implies a power factor below "
            f"{MINIMUM_PLAUSIBLE_POWER_FACTOR:.2f}, allowing the "
            f"{POWER_VALIDATION_TOLERANCE_WATTS:.2f}-watt tolerance"
        )

    _validate_metadata(event["metadata"])


def create_hvac_event(
    *,
    event_id: UUID,
    event_time: datetime,
    operating_status: str,
    fan_speed: int,
    room_temperature: float,
    device_id: str,
    location_id: str,
) -> dict[str, Any]:
    """Create and validate one HVAC status event."""
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "event_time": format_utc_timestamp(event_time),
        "source": HVAC_SYSTEM_SOURCE,
        "event_type": HVAC_EVENT_TYPE,
        "data": {
            "operating_status": operating_status,
            "fan_speed": {
                "value": fan_speed,
                "unit": "rpm",
            },
            "room_temperature": {
                "value": room_temperature,
                "unit": "celsius",
            },
        },
        "metadata": {
            "device_id": device_id,
            "location_id": location_id,
        },
    }
    validate_hvac_event(event)
    return event


def validate_hvac_event(event: dict[str, Any]) -> None:
    """Validate the version 1.0 HVAC status event contract."""
    _validate_event_envelope(
        event,
        expected_source=HVAC_SYSTEM_SOURCE,
        expected_event_type=HVAC_EVENT_TYPE,
    )

    data = event["data"]
    if not isinstance(data, dict):
        raise SchemaValidationError("data must be a JSON object")
    _require_exact_fields(
        data,
        {"operating_status", "fan_speed", "room_temperature"},
        "data",
    )

    operating_status = data["operating_status"]
    if operating_status not in HVAC_OPERATING_STATUSES:
        raise SchemaValidationError(
            "operating_status must be one of "
            + ", ".join(HVAC_OPERATING_STATUSES)
        )

    minimum_fan_speed, maximum_fan_speed = (
        HVAC_FAN_SPEED_RANGES_RPM[operating_status]
    )
    _validate_integer_measurement(
        data["fan_speed"],
        name="fan_speed",
        expected_unit="rpm",
        minimum=minimum_fan_speed,
        maximum=maximum_fan_speed,
    )
    _validate_measurement(
        data["room_temperature"],
        name="room_temperature",
        expected_unit="celsius",
        minimum=HVAC_ROOM_TEMPERATURE_MIN_CELSIUS,
        maximum=HVAC_ROOM_TEMPERATURE_MAX_CELSIUS,
    )
    _validate_metadata(event["metadata"])


def create_access_control_event(
    *,
    event_id: UUID,
    event_time: datetime,
    event_type: str,
    access_result: str,
    credential_type: str,
    door_id: str,
    device_id: str,
    location_id: str,
) -> dict[str, Any]:
    """Create and validate one independent access-control event."""
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "event_time": format_utc_timestamp(event_time),
        "source": ACCESS_CONTROL_SOURCE,
        "event_type": event_type,
        "data": {
            "access_result": access_result,
            "credential_type": credential_type,
            "door_id": door_id,
        },
        "metadata": {
            "device_id": device_id,
            "location_id": location_id,
        },
    }
    validate_access_control_event(event)
    return event


def validate_access_control_event(event: dict[str, Any]) -> None:
    """Validate the version 1.0 access-control event contract."""
    _validate_event_envelope(
        event,
        expected_source=ACCESS_CONTROL_SOURCE,
        expected_event_type=ACCESS_CONTROL_EVENT_TYPES,
    )

    data = event["data"]
    if not isinstance(data, dict):
        raise SchemaValidationError("data must be a JSON object")
    _require_exact_fields(
        data,
        {"access_result", "credential_type", "door_id"},
        "data",
    )

    access_result = data["access_result"]
    credential_type = data["credential_type"]
    if access_result not in ACCESS_RESULTS:
        raise SchemaValidationError(
            "access_result must be one of " + ", ".join(ACCESS_RESULTS)
        )
    if credential_type not in CREDENTIAL_TYPES:
        raise SchemaValidationError(
            "credential_type must be one of " + ", ".join(CREDENTIAL_TYPES)
        )
    _validate_identifier(data["door_id"], "door_id")

    if event["event_type"] == "rfid_access":
        if access_result not in ("granted", "denied"):
            raise SchemaValidationError(
                "rfid_access requires access_result granted or denied"
            )
        if credential_type != "rfid_card":
            raise SchemaValidationError(
                "rfid_access requires credential_type 'rfid_card'"
            )
    else:
        if access_result != "not_applicable":
            raise SchemaValidationError(
                "door events require access_result 'not_applicable'"
            )
        if credential_type != "none":
            raise SchemaValidationError(
                "door events require credential_type 'none'"
            )

    _validate_metadata(event["metadata"])


def create_room_booking_event(
    *,
    event_id: UUID,
    event_time: datetime,
    booking_status: str,
    room_id: str,
    booking_duration_minutes: int,
    attendee_count: int,
    device_id: str,
    location_id: str,
) -> dict[str, Any]:
    """Create and validate one independent room-booking event."""
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "event_time": format_utc_timestamp(event_time),
        "source": ROOM_BOOKING_SOURCE,
        "event_type": ROOM_BOOKING_EVENT_TYPE,
        "data": {
            "booking_status": booking_status,
            "room_id": room_id,
            "booking_duration_minutes": booking_duration_minutes,
            "attendee_count": attendee_count,
        },
        "metadata": {
            "device_id": device_id,
            "location_id": location_id,
        },
    }
    validate_room_booking_event(event)
    return event


def validate_room_booking_event(event: dict[str, Any]) -> None:
    """Validate the version 1.0 room-booking event contract."""
    _validate_event_envelope(
        event,
        expected_source=ROOM_BOOKING_SOURCE,
        expected_event_type=ROOM_BOOKING_EVENT_TYPE,
    )

    data = event["data"]
    if not isinstance(data, dict):
        raise SchemaValidationError("data must be a JSON object")
    _require_exact_fields(
        data,
        {
            "booking_status",
            "room_id",
            "booking_duration_minutes",
            "attendee_count",
        },
        "data",
    )

    booking_status = data["booking_status"]
    if booking_status not in BOOKING_STATUSES:
        raise SchemaValidationError(
            "booking_status must be one of " + ", ".join(BOOKING_STATUSES)
        )
    _validate_identifier(data["room_id"], "room_id")
    _validate_strict_integer(
        data["booking_duration_minutes"],
        name="booking_duration_minutes",
        minimum=min(BOOKING_DURATIONS_MINUTES),
        maximum=max(BOOKING_DURATIONS_MINUTES),
    )
    if data["booking_duration_minutes"] not in BOOKING_DURATIONS_MINUTES:
        allowed = ", ".join(str(value) for value in BOOKING_DURATIONS_MINUTES)
        raise SchemaValidationError(
            f"booking_duration_minutes must be one of {allowed}"
        )
    _validate_strict_integer(
        data["attendee_count"],
        name="attendee_count",
        minimum=ATTENDEE_COUNT_MINIMUM,
        maximum=ATTENDEE_COUNT_MAXIMUM,
    )

    attendee_count = data["attendee_count"]
    if booking_status in ("cancelled", "no_show"):
        if attendee_count != 0:
            raise SchemaValidationError(
                f"{booking_status} requires attendee_count 0"
            )
    elif attendee_count == 0:
        raise SchemaValidationError(
            f"{booking_status} requires attendee_count between 1 and "
            f"{ATTENDEE_COUNT_MAXIMUM}"
        )

    _validate_metadata(event["metadata"])


def _validate_event_envelope(
    event: Any,
    *,
    expected_source: str,
    expected_event_type: str | tuple[str, ...],
) -> None:
    if not isinstance(event, dict):
        raise SchemaValidationError("event must be a JSON object")

    _require_exact_fields(event, _EVENT_FIELDS, "event")
    if event["schema_version"] != SCHEMA_VERSION:
        raise SchemaValidationError(
            f"schema_version must be {SCHEMA_VERSION!r}"
        )
    if event["source"] != expected_source:
        raise SchemaValidationError(
            f"source must be {expected_source!r}"
        )
    if isinstance(expected_event_type, str):
        if event["event_type"] != expected_event_type:
            raise SchemaValidationError(
                f"event_type must be {expected_event_type!r}"
            )
    elif event["event_type"] not in expected_event_type:
        raise SchemaValidationError(
            "event_type must be one of " + ", ".join(expected_event_type)
        )

    try:
        UUID(event["event_id"])
    except (AttributeError, TypeError, ValueError) as exc:
        raise SchemaValidationError("event_id must be a valid UUID") from exc

    parse_aware_timestamp(event["event_time"])


def _validate_metadata(metadata: Any) -> None:
    if not isinstance(metadata, dict):
        raise SchemaValidationError("metadata must be a JSON object")
    _require_exact_fields(metadata, {"device_id", "location_id"}, "metadata")
    _validate_identifier(metadata["device_id"], "device_id")
    _validate_identifier(metadata["location_id"], "location_id")


def _require_exact_fields(
    value: dict[str, Any],
    expected: set[str],
    field_name: str,
) -> None:
    actual = set(value)
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    if missing:
        raise SchemaValidationError(
            f"{field_name} is missing fields: {', '.join(missing)}"
        )
    if unexpected:
        raise SchemaValidationError(
            f"{field_name} has unexpected fields: {', '.join(unexpected)}"
        )


def _validate_measurement(
    measurement: Any,
    *,
    name: str,
    expected_unit: str,
    minimum: float,
    maximum: float,
) -> None:
    if not isinstance(measurement, dict):
        raise SchemaValidationError(f"{name} must be a JSON object")
    _require_exact_fields(measurement, {"value", "unit"}, name)

    value = measurement["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaValidationError(f"{name}.value must be numeric")
    if not math.isfinite(value):
        raise SchemaValidationError(f"{name}.value must be finite")
    if not minimum <= value <= maximum:
        raise SchemaValidationError(
            f"{name}.value must be between {minimum} and {maximum}"
        )
    if measurement["unit"] != expected_unit:
        raise SchemaValidationError(
            f"{name}.unit must be {expected_unit!r}"
        )


def _validate_integer_measurement(
    measurement: Any,
    *,
    name: str,
    expected_unit: str,
    minimum: int,
    maximum: int,
) -> None:
    if not isinstance(measurement, dict):
        raise SchemaValidationError(f"{name} must be a JSON object")
    _require_exact_fields(measurement, {"value", "unit"}, name)

    _validate_strict_integer(
        measurement["value"],
        name=f"{name}.value",
        minimum=minimum,
        maximum=maximum,
    )
    if measurement["unit"] != expected_unit:
        raise SchemaValidationError(
            f"{name}.unit must be {expected_unit!r}"
        )


def _validate_strict_integer(
    value: Any,
    *,
    name: str,
    minimum: int,
    maximum: int,
) -> None:
    if type(value) is not int:
        raise SchemaValidationError(f"{name} must be a Python integer")
    if not minimum <= value <= maximum:
        raise SchemaValidationError(
            f"{name} must be between {minimum} and {maximum}"
        )


def _validate_identifier(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not _IDENTIFIER_PATTERN.fullmatch(value):
        raise SchemaValidationError(
            f"{field_name} must contain 1-64 lowercase letters, digits, or hyphens"
        )
