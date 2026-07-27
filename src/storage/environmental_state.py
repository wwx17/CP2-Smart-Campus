"""Maintain latest validated environmental state in DynamoDB."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from simulator.errors import SchemaValidationError
from simulator.schema import (
    ENVIRONMENTAL_SOURCE,
    validate_environmental_event,
)
from src.ingestion.eventbridge import EVENT_DETAIL_TYPE, EVENT_SOURCE
from src.storage.dynamodb_state import (
    StateStorageError,
    StateWriteResult,
    write_current_state,
)

StateWriter = Callable[
    [dict[str, dict[str, str]], str],
    StateWriteResult,
]

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configured_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
if _configured_log_level not in _VALID_LOG_LEVELS:
    _configured_log_level = "INFO"

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(_configured_log_level)


class StateValidationError(ValueError):
    """Raised when a state invocation is not an expected event."""


def lambda_handler(event: dict[str, Any], context: object) -> None:
    """AWS Lambda entry point for environmental current state."""
    del context

    try:
        handle_event(event, writer=write_current_state)
    except StateValidationError:
        LOGGER.warning("environmental_state_rejected reason=invalid_event")
        raise
    except StateStorageError:
        LOGGER.exception("environmental_state_failed reason=storage_error")
        raise


def handle_event(
    event: dict[str, Any],
    writer: StateWriter = write_current_state,
) -> StateWriteResult:
    """Validate one envelope and conditionally store its current state."""
    detail = _validated_detail(event)
    ordering_key = build_ordering_key(detail)
    item = build_state_item(detail, ordering_key)

    try:
        result = writer(item, ordering_key)
    except StateStorageError:
        raise
    except Exception as exc:
        raise StateStorageError("Environmental state write failed") from exc

    LOGGER.info(
        "environmental_state_result result=%s device_id=%s event_id=%s",
        result.value,
        detail["metadata"]["device_id"],
        detail["event_id"],
    )
    return result


def build_ordering_key(event_detail: dict[str, Any]) -> str:
    """Build a UTC, fixed-width total ordering key for one event."""
    try:
        timestamp = datetime.fromisoformat(
            event_detail["event_time"].replace("Z", "+00:00")
        ).astimezone(UTC)
        canonical_event_id = str(UUID(event_detail["event_id"]))
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise StateValidationError(
            "EventBridge envelope is invalid"
        ) from exc

    return (
        timestamp.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        + "#"
        + canonical_event_id
    )


def build_state_item(
    event_detail: dict[str, Any],
    ordering_key: str,
) -> dict[str, dict[str, str]]:
    """Create the documented low-level DynamoDB item."""
    metadata = event_detail["metadata"]
    event_json = json.dumps(
        event_detail,
        sort_keys=True,
        separators=(",", ":"),
    )
    return {
        "device_id": {"S": metadata["device_id"]},
        "ordering_key": {"S": ordering_key},
        "event_id": {"S": event_detail["event_id"]},
        "event_time": {"S": event_detail["event_time"]},
        "source": {"S": event_detail["source"]},
        "event_type": {"S": event_detail["event_type"]},
        "schema_version": {"S": event_detail["schema_version"]},
        "location_id": {"S": metadata["location_id"]},
        "event_json": {"S": event_json},
    }


def _validated_detail(event: Any) -> dict[str, Any]:
    if (
        not isinstance(event, dict)
        or event.get("source") != EVENT_SOURCE
        or event.get("detail-type") != EVENT_DETAIL_TYPE
    ):
        raise StateValidationError("EventBridge envelope is invalid")

    detail = event.get("detail")
    if (
        not isinstance(detail, dict)
        or detail.get("source") != ENVIRONMENTAL_SOURCE
    ):
        raise StateValidationError("EventBridge envelope is invalid")

    try:
        validate_environmental_event(detail)
    except SchemaValidationError as exc:
        raise StateValidationError(
            "EventBridge envelope is invalid"
        ) from exc
    return detail
