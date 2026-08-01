"""AWS Lambda handler for validated HTTP event ingestion."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
from collections.abc import Callable
from typing import Any

from src.ingestion.eventbridge import publish_event
from simulator.errors import SchemaValidationError
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
    validate_access_control_event,
    validate_energy_meter_event,
    validate_environmental_event,
    validate_hvac_event,
    validate_room_booking_event,
)

Validator = Callable[[dict[str, Any]], None]
Publisher = Callable[[dict[str, Any]], None]

VALIDATORS: dict[str, Validator] = {
    ENVIRONMENTAL_SOURCE: validate_environmental_event,
    ENERGY_METER_SOURCE: validate_energy_meter_event,
    HVAC_SYSTEM_SOURCE: validate_hvac_event,
    ACCESS_CONTROL_SOURCE: validate_access_control_event,
    ROOM_BOOKING_SOURCE: validate_room_booking_event,
}

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configured_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
if _configured_log_level not in _VALID_LOG_LEVELS:
    _configured_log_level = "INFO"

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(_configured_log_level)


def lambda_handler(
    event: dict[str, Any],
    context: object,
) -> dict[str, Any]:
    """Process one simulator event from an API Gateway HTTP API request."""
    del context
    return handle_request(event, publisher=publish_event)


def handle_request(
    event: dict[str, Any],
    publisher: Publisher = publish_event,
) -> dict[str, Any]:
    """Parse, validate, and publish one simulator event."""
    try:
        parsed_body, error_response = _parse_request_body(event)
        if error_response is not None:
            return error_response

        source = parsed_body.get("source")
        if not isinstance(source, str) or source not in VALIDATORS:
            LOGGER.info("event_rejected reason=unsupported_source")
            return _error_response(
                422,
                "unsupported_source",
                "Event source is missing or unsupported.",
            )

        try:
            VALIDATORS[source](parsed_body)
        except SchemaValidationError as exc:
            LOGGER.info(
                "event_rejected source=%s reason=schema_validation_failed "
                "validation_detail=%s",
                source,
                exc,
            )
            return _error_response(
                422,
                "schema_validation_failed",
                "Event does not match the declared source schema.",
            )

        try:
            LOGGER.info(
                "event_publication_start source=%s event_type=%s event_id=%s",
                source,
                parsed_body["event_type"],
                parsed_body["event_id"],
            )
            publisher(parsed_body)
        except Exception:
            LOGGER.exception(
                "event_publication_failed source=%s event_type=%s event_id=%s",
                source,
                parsed_body["event_type"],
                parsed_body["event_id"],
            )
            return _error_response(
                503,
                "event_publication_failed",
                "The validated event could not be published.",
            )

        LOGGER.info(
            "event_published source=%s event_type=%s event_id=%s",
            source,
            parsed_body["event_type"],
            parsed_body["event_id"],
        )
        return _json_response(
            200,
            {
                "accepted": True,
                "message": "Event validated and published.",
                "pipeline_stage": "eventbridge",
                "schema_version": parsed_body["schema_version"],
                "event_id": parsed_body["event_id"],
                "source": source,
                "event_type": parsed_body["event_type"],
            },
        )
    except Exception:
        LOGGER.exception("ingestion_failed reason=unexpected_error")
        return _error_response(
            500,
            "internal_error",
            "The event could not be processed.",
        )


def _parse_request_body(
    event: Any,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if not isinstance(event, dict):
        return {}, _error_response(
            400,
            "invalid_request",
            "API Gateway request must be a JSON object.",
        )

    body = event.get("body")
    if body is None or body == "":
        return {}, _error_response(
            400,
            "missing_body",
            "Request body is required.",
        )
    if not isinstance(body, str):
        return {}, _error_response(
            400,
            "invalid_body_type",
            "Request body must be a string.",
        )

    if event.get("isBase64Encoded") is True:
        try:
            decoded_bytes = base64.b64decode(body, validate=True)
        except (binascii.Error, ValueError):
            return {}, _error_response(
                400,
                "invalid_base64",
                "Request body is not valid Base64.",
            )
        try:
            body = decoded_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return {}, _error_response(
                400,
                "invalid_utf8",
                "Decoded request body must be UTF-8.",
            )

    try:
        parsed_body = json.loads(body)
    except json.JSONDecodeError:
        return {}, _error_response(
            400,
            "malformed_json",
            "Request body must contain valid JSON.",
        )

    if not isinstance(parsed_body, dict):
        return {}, _error_response(
            400,
            "json_object_required",
            "Request body must contain one JSON object.",
        )
    return parsed_body, None


def _error_response(
    status_code: int,
    code: str,
    message: str,
) -> dict[str, Any]:
    return _json_response(
        status_code,
        {
            "accepted": False,
            "error": {
                "code": code,
                "message": message,
            },
        },
    )


def _json_response(
    status_code: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"content-type": "application/json"},
        "isBase64Encoded": False,
        "body": json.dumps(payload, sort_keys=True, separators=(",", ":")),
    }
