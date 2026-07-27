"""Isolated Amazon S3 boundary for raw event archival."""

from __future__ import annotations

import json
import os
from typing import Any

RAW_EVENTS_BUCKET_ENV = "RAW_EVENTS_BUCKET"

_s3_client: Any | None = None


class ArchiveStorageError(RuntimeError):
    """Raised when an event cannot be stored safely."""


def write_json_object(
    object_key: str,
    event_detail: dict[str, Any],
    *,
    client: Any | None = None,
) -> None:
    """Write one deterministically serialized event detail to S3."""
    bucket_name = os.getenv(RAW_EVENTS_BUCKET_ENV, "").strip()
    if not bucket_name:
        raise ArchiveStorageError(
            f"{RAW_EVENTS_BUCKET_ENV} must be configured"
        )

    body = json.dumps(
        event_detail,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    s3_client = client if client is not None else _get_client()

    try:
        s3_client.put_object(
            Bucket=bucket_name,
            Key=object_key,
            Body=body,
            ContentType="application/json",
            ContentEncoding="utf-8",
        )
    except Exception as exc:
        raise ArchiveStorageError("S3 PutObject request failed") from exc


def _get_client() -> Any:
    """Create the S3 SDK client lazily and reuse it for warm invocations."""
    global _s3_client

    if _s3_client is None:
        try:
            import boto3

            _s3_client = boto3.client("s3")
        except Exception as exc:
            raise ArchiveStorageError("S3 client creation failed") from exc
    return _s3_client
