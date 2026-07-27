"""Archive validated environmental events received from EventBridge."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from simulator.errors import SchemaValidationError
from simulator.schema import (
    ENVIRONMENTAL_SOURCE,
    validate_environmental_event,
)
from src.ingestion.eventbridge import EVENT_DETAIL_TYPE, EVENT_SOURCE
from src.storage.s3_archive import ArchiveStorageError, write_json_object

ArchiveWriter = Callable[[str, dict[str, Any]], None]

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configured_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
if _configured_log_level not in _VALID_LOG_LEVELS:
    _configured_log_level = "INFO"

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(_configured_log_level)


class ArchiveValidationError(ValueError):
    """Raised when an archival invocation is not an expected event."""


def lambda_handler(event: dict[str, Any], context: object) -> None:
    """AWS Lambda entry point for environmental event archival."""
    del context

    try:
        handle_event(event, writer=write_json_object)
    except ArchiveValidationError:
        LOGGER.warning("environmental_archive_rejected reason=invalid_event")
        raise
    except ArchiveStorageError:
        LOGGER.exception("environmental_archive_failed reason=storage_error")
        raise


def handle_event(
    event: dict[str, Any],
    writer: ArchiveWriter = write_json_object,
) -> None:
    """Validate one EventBridge envelope and archive its unchanged detail."""
    detail = _validated_detail(event)
    object_key = build_object_key(detail)

    try:
        writer(object_key, detail)
    except ArchiveStorageError:
        raise
    except Exception as exc:
        raise ArchiveStorageError("Event archival write failed") from exc

    LOGGER.info(
        "environmental_event_archived event_id=%s object_key=%s",
        detail["event_id"],
        object_key,
    )


def build_object_key(event_detail: dict[str, Any]) -> str:
    """Build a deterministic partitioned key from a validated event."""
    try:
        timestamp = datetime.fromisoformat(
            event_detail["event_time"].replace("Z", "+00:00")
        )
        event_date = timestamp.astimezone(UTC).date().isoformat()
        event_id = event_detail["event_id"]
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ArchiveValidationError(
            "EventBridge envelope is invalid"
        ) from exc

    return (
        "raw/source=environmental_sensor/"
        f"event_date={event_date}/event_id={event_id}.json"
    )


def _validated_detail(event: Any) -> dict[str, Any]:
    if (
        not isinstance(event, dict)
        or event.get("source") != EVENT_SOURCE
        or event.get("detail-type") != EVENT_DETAIL_TYPE
    ):
        raise ArchiveValidationError("EventBridge envelope is invalid")

    detail = event.get("detail")
    if (
        not isinstance(detail, dict)
        or detail.get("source") != ENVIRONMENTAL_SOURCE
    ):
        raise ArchiveValidationError("EventBridge envelope is invalid")

    try:
        validate_environmental_event(detail)
    except SchemaValidationError as exc:
        raise ArchiveValidationError(
            "EventBridge envelope is invalid"
        ) from exc
    return detail
