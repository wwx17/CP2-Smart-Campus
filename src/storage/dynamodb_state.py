"""Isolated DynamoDB boundary for environmental current state."""

from __future__ import annotations

from enum import Enum
import os
from typing import Any

ENVIRONMENTAL_STATE_TABLE_ENV = "ENVIRONMENTAL_STATE_TABLE"
CONDITION_EXPRESSION = (
    "attribute_not_exists(#device_id) "
    "OR #ordering_key < :incoming_ordering_key"
)

_dynamodb_client: Any | None = None


class StateWriteResult(str, Enum):
    """Outcome of a conditional current-state write."""

    UPDATED = "updated"
    STALE = "stale"


class StateStorageError(RuntimeError):
    """Raised when current state cannot be stored safely."""


def write_current_state(
    item: dict[str, dict[str, str]],
    ordering_key: str,
    *,
    client: Any | None = None,
) -> StateWriteResult:
    """Conditionally replace current state only with a newer event."""
    table_name = os.getenv(ENVIRONMENTAL_STATE_TABLE_ENV, "").strip()
    if not table_name:
        raise StateStorageError(
            f"{ENVIRONMENTAL_STATE_TABLE_ENV} must be configured"
        )

    dynamodb_client = client if client is not None else _get_client()
    try:
        dynamodb_client.put_item(
            TableName=table_name,
            Item=item,
            ConditionExpression=CONDITION_EXPRESSION,
            ExpressionAttributeNames={
                "#device_id": "device_id",
                "#ordering_key": "ordering_key",
            },
            ExpressionAttributeValues={
                ":incoming_ordering_key": {"S": ordering_key}
            },
        )
    except Exception as exc:
        if _error_code(exc) == "ConditionalCheckFailedException":
            return StateWriteResult.STALE
        raise StateStorageError("DynamoDB PutItem request failed") from exc

    return StateWriteResult.UPDATED


def _get_client() -> Any:
    """Create the SDK client lazily and reuse it for warm invocations."""
    global _dynamodb_client

    if _dynamodb_client is None:
        try:
            import boto3

            _dynamodb_client = boto3.client("dynamodb")
        except Exception as exc:
            raise StateStorageError(
                "DynamoDB client creation failed"
            ) from exc
    return _dynamodb_client


def _error_code(exc: Exception) -> str | None:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return None
    error = response.get("Error")
    if not isinstance(error, dict):
        return None
    code = error.get("Code")
    return code if isinstance(code, str) else None
