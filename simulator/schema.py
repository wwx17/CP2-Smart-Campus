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
    if not isinstance(event, dict):
        raise SchemaValidationError("event must be a JSON object")

    _require_exact_fields(event, _EVENT_FIELDS, "event")

    if event["schema_version"] != SCHEMA_VERSION:
        raise SchemaValidationError(
            f"schema_version must be {SCHEMA_VERSION!r}"
        )
    if event["source"] != ENVIRONMENTAL_SOURCE:
        raise SchemaValidationError(
            f"source must be {ENVIRONMENTAL_SOURCE!r}"
        )
    if event["event_type"] != ENVIRONMENTAL_EVENT_TYPE:
        raise SchemaValidationError(
            f"event_type must be {ENVIRONMENTAL_EVENT_TYPE!r}"
        )

    try:
        UUID(event["event_id"])
    except (AttributeError, TypeError, ValueError) as exc:
        raise SchemaValidationError("event_id must be a valid UUID") from exc

    parse_aware_timestamp(event["event_time"])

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

    metadata = event["metadata"]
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


def _validate_identifier(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not _IDENTIFIER_PATTERN.fullmatch(value):
        raise SchemaValidationError(
            f"{field_name} must contain 1-64 lowercase letters, digits, or hyphens"
        )
