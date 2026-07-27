"""Create identifiable, schema-valid deployment verification events."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import re
import secrets
from uuid import NAMESPACE_URL, uuid5

from simulator.schema import create_environmental_event

VERIFY_PREFIX = "verify-"
RUN_ID_PATTERN = re.compile(r"^verify-[a-f0-9]{16}$")


@dataclass(frozen=True)
class VerificationEvents:
    """The two deterministic events belonging to one verification run."""

    run_id: str
    normal: dict[str, object]
    breach: dict[str, object]


def new_run_id() -> str:
    """Generate a collision-resistant prefixed verification run ID."""
    return f"{VERIFY_PREFIX}{secrets.token_hex(8)}"


def create_verification_events(
    run_id: str,
    *,
    start_time: datetime,
) -> VerificationEvents:
    """Create stable normal and breach events for a supplied run identity."""
    if RUN_ID_PATTERN.fullmatch(run_id) is None:
        raise ValueError("verification run ID is invalid")
    if start_time.tzinfo is None or start_time.utcoffset() is None:
        raise ValueError("verification start time must be timezone-aware")
    start_utc = start_time.astimezone(UTC).replace(microsecond=0)
    device_id = run_id
    location_id = f"{VERIFY_PREFIX}lab"
    normal = create_environmental_event(
        event_id=uuid5(NAMESPACE_URL, f"{run_id}/normal"),
        event_time=start_utc,
        temperature=24.0,
        humidity=50.0,
        device_id=device_id,
        location_id=location_id,
    )
    breach = create_environmental_event(
        event_id=uuid5(NAMESPACE_URL, f"{run_id}/breach"),
        event_time=start_utc + timedelta(seconds=1),
        temperature=30.0,
        humidity=80.0,
        device_id=device_id,
        location_id=location_id,
    )
    return VerificationEvents(run_id=run_id, normal=normal, breach=breach)
