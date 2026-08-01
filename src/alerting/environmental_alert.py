"""Detect abnormal environmental readings and publish one aggregated alert."""

from __future__ import annotations

import json
import logging
import math
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from simulator.errors import SchemaValidationError
from simulator.schema import (
    ENVIRONMENTAL_SOURCE,
    validate_environmental_event,
)
from src.alerting.sns_alert import AlertPublishError, publish_alert
from src.ingestion.eventbridge import EVENT_DETAIL_TYPE, EVENT_SOURCE

AlertPublisher = Callable[[str, str], str]

ALERT_SUBJECT = "🚨 Smart Campus Environmental Alert"
ALERT_TYPE = "environmental_threshold_breach"
ALERT_ID_NAMESPACE = "edu.smartcampus.alert/environmental"

THRESHOLD_ENVIRONMENT = {
    "temperature_low": "TEMPERATURE_LOW_CELSIUS",
    "temperature_high": "TEMPERATURE_HIGH_CELSIUS",
    "humidity_low": "HUMIDITY_LOW_PERCENT",
    "humidity_high": "HUMIDITY_HIGH_PERCENT",
}
DEFAULT_THRESHOLDS = {
    "temperature_low": 19.0,
    "temperature_high": 28.0,
    "humidity_low": 35.0,
    "humidity_high": 75.0,
}
THRESHOLD_BOUNDS = {
    "temperature": (18.0, 30.0),
    "humidity": (30.0, 80.0),
}

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configured_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
if _configured_log_level not in _VALID_LOG_LEVELS:
    _configured_log_level = "INFO"

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(_configured_log_level)


@dataclass(frozen=True)
class Breach:
    """One threshold breach in deterministic evaluation order."""

    measurement: str
    condition: str
    value: float
    threshold: float
    unit: str

    def as_dict(self) -> dict[str, str | float]:
        """Return the stable JSON representation of this breach."""
        return {
            "measurement": self.measurement,
            "condition": self.condition,
            "value": self.value,
            "threshold": self.threshold,
            "unit": self.unit,
        }


class AlertValidationError(ValueError):
    """Raised when an alert invocation is not an expected event."""


class AlertConfigurationError(RuntimeError):
    """Raised when threshold configuration is unsafe or inconsistent."""


def lambda_handler(event: dict[str, Any], context: object) -> None:
    """AWS Lambda entry point for environmental alert evaluation."""
    del context

    try:
        handle_event(event, publisher=publish_alert)
    except AlertValidationError:
        LOGGER.warning("environmental_alert_rejected reason=invalid_event")
        raise
    except AlertConfigurationError:
        LOGGER.error("environmental_alert_failed reason=configuration_error")
        raise
    except AlertPublishError:
        LOGGER.exception("environmental_alert_failed reason=publish_error")
        raise


def handle_event(
    event: dict[str, Any],
    publisher: AlertPublisher = publish_alert,
) -> list[Breach]:
    """Validate, evaluate, and publish at most one aggregated alert."""
    detail = _validated_detail(event)
    thresholds = load_thresholds()
    breaches = evaluate_thresholds(detail["data"], thresholds)

    if not breaches:
        LOGGER.info(
            "environmental_alert_normal event_id=%s device_id=%s",
            detail["event_id"],
            detail["metadata"]["device_id"],
        )
        return breaches

    serialized_alert = build_alert_message(detail, breaches)
    internal_alert = json.loads(serialized_alert)
    subject = build_alert_subject(internal_alert["severity"])
    message = format_alert_email(internal_alert)
    try:
        publisher(subject, message)
    except AlertPublishError:
        raise
    except Exception as exc:
        raise AlertPublishError("Environmental alert publish failed") from exc

    LOGGER.info(
        "environmental_alert_published event_id=%s device_id=%s "
        "breach_count=%d severity=%s",
        detail["event_id"],
        detail["metadata"]["device_id"],
        len(breaches),
        severity_for(breaches),
    )
    return breaches


def evaluate_thresholds(
    data: Mapping[str, Any],
    thresholds: Mapping[str, float],
) -> list[Breach]:
    """Purely evaluate environmental thresholds in a fixed order."""
    temperature = data["temperature"]
    humidity = data["humidity"]
    checks = (
        (
            "temperature",
            "below_minimum",
            temperature["value"],
            thresholds["temperature_low"],
            temperature["unit"],
            lambda value, threshold: value < threshold,
        ),
        (
            "temperature",
            "above_maximum",
            temperature["value"],
            thresholds["temperature_high"],
            temperature["unit"],
            lambda value, threshold: value > threshold,
        ),
        (
            "humidity",
            "below_minimum",
            humidity["value"],
            thresholds["humidity_low"],
            humidity["unit"],
            lambda value, threshold: value < threshold,
        ),
        (
            "humidity",
            "above_maximum",
            humidity["value"],
            thresholds["humidity_high"],
            humidity["unit"],
            lambda value, threshold: value > threshold,
        ),
    )

    return [
        Breach(measurement, condition, value, threshold, unit)
        for measurement, condition, value, threshold, unit, breached in checks
        if breached(value, threshold)
    ]


def load_thresholds() -> dict[str, float]:
    """Read and validate threshold configuration."""
    thresholds: dict[str, float] = {}
    for name, environment_name in THRESHOLD_ENVIRONMENT.items():
        raw_value = os.getenv(
            environment_name,
            str(DEFAULT_THRESHOLDS[name]),
        )
        try:
            value = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise AlertConfigurationError(
                f"{environment_name} must be numeric"
            ) from exc
        if not math.isfinite(value):
            raise AlertConfigurationError(
                f"{environment_name} must be finite"
            )
        thresholds[name] = value

    _validate_threshold_pair(
        "temperature",
        thresholds["temperature_low"],
        thresholds["temperature_high"],
    )
    _validate_threshold_pair(
        "humidity",
        thresholds["humidity_low"],
        thresholds["humidity_high"],
    )
    return thresholds


def severity_for(breaches: list[Breach]) -> str:
    """Apply the initial count-based severity model."""
    return "critical" if len(breaches) >= 2 else "warning"


def build_alert_message(
    event_detail: dict[str, Any],
    breaches: list[Breach],
) -> str:
    """Build the deterministic SNS JSON message."""
    metadata = event_detail["metadata"]
    alert_id = str(
        uuid5(
            NAMESPACE_URL,
            f"{ALERT_ID_NAMESPACE}/{UUID(event_detail['event_id'])}",
        )
    )
    message = {
        "alert_id": alert_id,
        "alert_type": ALERT_TYPE,
        "breaches": [breach.as_dict() for breach in breaches],
        "device_id": metadata["device_id"],
        "event_id": event_detail["event_id"],
        "event_time": event_detail["event_time"],
        "event_type": event_detail["event_type"],
        "location_id": metadata["location_id"],
        "schema_version": event_detail["schema_version"],
        "severity": severity_for(breaches),
        "source": event_detail["source"],
    }
    return json.dumps(message, sort_keys=True, separators=(",", ":"))


def build_alert_subject(severity: str) -> str:
    """Build the human-readable SNS subject from internal severity."""
    return f"{ALERT_SUBJECT} [{severity.upper()}]"


def format_alert_email(alert: Mapping[str, Any]) -> str:
    """Render the unchanged internal alert object as a plain-text email."""
    separator = "=" * 50
    measurement_lines = [
        _format_breach_line(breach)
        for breach in alert["breaches"]
    ]
    return "\n".join(
        [
            separator,
            "         SMART CAMPUS ALERT NOTIFICATION",
            separator,
            "",
            f"Status      : {str(alert['severity']).upper()}",
            "Alert Type  : Environmental Threshold Breach",
            "",
            "Sensor",
            "------",
            f"Device ID   : {alert['device_id']}",
            f"Location    : {alert['location_id']}",
            "",
            "Measurements",
            "------------",
            *measurement_lines,
            "",
            "Event",
            "-----",
            f"Event ID    : {alert['event_id']}",
            f"Timestamp   : {alert['event_time']}",
            f"Source      : {alert['source']}",
            "",
            "Action Required",
            "---------------",
            "Please inspect the monitored location and verify",
            "environmental conditions immediately.",
            "",
            separator,
            "Generated automatically by AWS Lambda via Amazon SNS",
            "Smart Campus Serverless Environmental Monitoring System",
            separator,
        ]
    )


def _format_breach_line(breach: Mapping[str, Any]) -> str:
    measurement = breach["measurement"]
    labels = {
        "temperature": "Temperature",
        "humidity": "Humidity",
    }
    units = {
        "celsius": "°C",
        "percent": "%",
    }
    conditions = {
        "below_minimum": "Below Minimum",
        "above_maximum": "Above Maximum",
    }
    label = labels[measurement]
    unit = units[breach["unit"]]
    condition = conditions[breach["condition"]]
    value = float(breach["value"])
    threshold = float(breach["threshold"])
    return (
        f"{label:<12}: {value:.2f} {unit} "
        f"({condition} {threshold:.2f} {unit})"
    )


def _validate_threshold_pair(
    measurement: str,
    low: float,
    high: float,
) -> None:
    minimum, maximum = THRESHOLD_BOUNDS[measurement]
    if not minimum <= low < high <= maximum:
        raise AlertConfigurationError(
            f"{measurement} thresholds are invalid"
        )


def _validated_detail(event: Any) -> dict[str, Any]:
    if (
        not isinstance(event, dict)
        or event.get("source") != EVENT_SOURCE
        or event.get("detail-type") != EVENT_DETAIL_TYPE
    ):
        raise AlertValidationError("EventBridge envelope is invalid")

    detail = event.get("detail")
    if (
        not isinstance(detail, dict)
        or detail.get("source") != ENVIRONMENTAL_SOURCE
    ):
        raise AlertValidationError("EventBridge envelope is invalid")

    try:
        validate_environmental_event(detail)
    except SchemaValidationError as exc:
        raise AlertValidationError(
            "EventBridge envelope is invalid"
        ) from exc
    return detail
