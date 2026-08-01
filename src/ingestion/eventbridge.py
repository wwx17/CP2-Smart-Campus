"""Isolated Amazon EventBridge publication boundary for ingestion."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

EVENT_SOURCE = "edu.smartcampus.ingestion"
EVENT_DETAIL_TYPE = "Validated Smart Campus Event"
EVENT_BUS_NAME_ENV = "EVENT_BUS_NAME"

_eventbridge_client: Any | None = None

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configured_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
if _configured_log_level not in _VALID_LOG_LEVELS:
    _configured_log_level = "INFO"

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(_configured_log_level)


class EventPublicationError(RuntimeError):
    """Raised when a validated event cannot be accepted by EventBridge."""


def publish_event(
    event: dict[str, Any],
    *,
    client: Any | None = None,
) -> None:
    """Publish one unchanged validated event to the configured event bus."""
    event_bus_name = os.getenv(EVENT_BUS_NAME_ENV, "").strip()
    if not event_bus_name:
        raise EventPublicationError(
            f"{EVENT_BUS_NAME_ENV} must be configured"
        )

    eventbridge_client = client if client is not None else _get_client()
    try:
        LOGGER.info(
            "eventbridge_put_events_start event_bus_name=%s",
            event_bus_name,
        )
        response = eventbridge_client.put_events(
            Entries=[
                {
                    "EventBusName": event_bus_name,
                    "Source": EVENT_SOURCE,
                    "DetailType": EVENT_DETAIL_TYPE,
                    "Detail": json.dumps(
                        event,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                }
            ]
        )
    except Exception as exc:
        raise EventPublicationError(
            "EventBridge PutEvents request failed"
        ) from exc

    failed_entry_count = (
        response.get("FailedEntryCount")
        if isinstance(response, dict)
        else None
    )
    event_id: Any = None
    if isinstance(response, dict):
        entries = response.get("Entries")
        if (
            isinstance(entries, list)
            and entries
            and isinstance(entries[0], dict)
        ):
            event_id = entries[0].get("EventId")
    LOGGER.info(
        "eventbridge_put_events_response failed_entry_count=%s event_id=%s",
        failed_entry_count,
        event_id,
    )
    _validate_put_events_response(response)


def _get_client() -> Any:
    """Create the SDK client lazily and reuse it for warm invocations."""
    global _eventbridge_client

    if _eventbridge_client is None:
        try:
            import boto3

            _eventbridge_client = boto3.client("events")
        except Exception as exc:
            raise EventPublicationError(
                "EventBridge client creation failed"
            ) from exc
    return _eventbridge_client


def _validate_put_events_response(response: Any) -> None:
    if not isinstance(response, dict):
        raise EventPublicationError("Malformed EventBridge response")

    failed_entry_count = response.get("FailedEntryCount")
    if (
        isinstance(failed_entry_count, bool)
        or not isinstance(failed_entry_count, int)
        or failed_entry_count != 0
    ):
        raise EventPublicationError("EventBridge rejected an event entry")

    entries = response.get("Entries")
    if not isinstance(entries, list) or len(entries) != 1:
        raise EventPublicationError("Malformed EventBridge entry response")

    entry = entries[0]
    if not isinstance(entry, dict):
        raise EventPublicationError("Malformed EventBridge entry response")
    if "ErrorCode" in entry or "ErrorMessage" in entry:
        raise EventPublicationError("EventBridge rejected an event entry")
    if not isinstance(entry.get("EventId"), str) or not entry["EventId"]:
        raise EventPublicationError("Incomplete EventBridge entry response")
