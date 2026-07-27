"""Isolated Amazon SNS boundary for environmental alerts."""

from __future__ import annotations

import os
from typing import Any

ENVIRONMENTAL_ALERTS_TOPIC_ENV = "ENVIRONMENTAL_ALERTS_TOPIC"

_sns_client: Any | None = None


class AlertPublishError(RuntimeError):
    """Raised when an alert cannot be published safely."""


def publish_alert(
    subject: str,
    message: str,
    *,
    client: Any | None = None,
) -> str:
    """Publish one alert and return its SNS message identifier."""
    topic_arn = os.getenv(ENVIRONMENTAL_ALERTS_TOPIC_ENV, "").strip()
    if not topic_arn:
        raise AlertPublishError(
            f"{ENVIRONMENTAL_ALERTS_TOPIC_ENV} must be configured"
        )

    sns_client = client if client is not None else _get_client()
    try:
        response = sns_client.publish(
            TopicArn=topic_arn,
            Subject=subject,
            Message=message,
        )
    except Exception as exc:
        raise AlertPublishError("SNS Publish request failed") from exc

    if not isinstance(response, dict):
        raise AlertPublishError("SNS returned a malformed response")
    message_id = response.get("MessageId")
    if not isinstance(message_id, str) or not message_id.strip():
        raise AlertPublishError("SNS returned a malformed response")
    return message_id


def _get_client() -> Any:
    """Create the SDK client lazily and reuse it for warm invocations."""
    global _sns_client

    if _sns_client is None:
        try:
            import boto3

            _sns_client = boto3.client("sns")
        except Exception as exc:
            raise AlertPublishError("SNS client creation failed") from exc
    return _sns_client
