"""Configuration model for deterministic local simulation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from simulator.errors import ConfigurationError, SchemaValidationError
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
    parse_aware_timestamp,
)

DEFAULT_START_TIME = "2026-01-01T00:00:00Z"
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
MIXED_SOURCE = "mixed"
INDIVIDUAL_SOURCES = (
    ENVIRONMENTAL_SOURCE,
    ENERGY_METER_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ACCESS_CONTROL_SOURCE,
    ROOM_BOOKING_SOURCE,
)
SUPPORTED_SOURCES = set(INDIVIDUAL_SOURCES) | {MIXED_SOURCE}
DEFAULT_MIXED_SOURCE_WEIGHTS = tuple(
    (source, 20) for source in INDIVIDUAL_SOURCES
)
DEFAULT_DEVICE_IDS = {
    ACCESS_CONTROL_SOURCE: "access-controller-001",
    ENVIRONMENTAL_SOURCE: "env-sensor-001",
    ENERGY_METER_SOURCE: "energy-meter-001",
    HVAC_SYSTEM_SOURCE: "hvac-unit-001",
    ROOM_BOOKING_SOURCE: "booking-system-001",
}


@dataclass(frozen=True, slots=True)
class SimulatorConfig:
    """Validated configuration for one local simulation run."""

    source: str
    count: int
    seed: int
    start_time: datetime
    interval_seconds: float
    device_id: str | None
    location_id: str
    log_level: str
    source_weights: tuple[tuple[str, int], ...] | None

    @classmethod
    def from_values(
        cls,
        *,
        source: str = ENVIRONMENTAL_SOURCE,
        count: int = 1,
        seed: int = 0,
        start_time: str = DEFAULT_START_TIME,
        interval_seconds: float = 1.0,
        device_id: str | None = None,
        location_id: str = "room-a101",
        log_level: str = "INFO",
        source_weights: str | None = None,
    ) -> SimulatorConfig:
        """Validate raw values and construct an immutable configuration."""
        if source not in SUPPORTED_SOURCES:
            raise ConfigurationError(
                "source must be one of " + ", ".join(sorted(SUPPORTED_SOURCES))
            )
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise ConfigurationError("count must be a positive integer")
        if count > 10_000:
            raise ConfigurationError("count must not exceed 10000")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ConfigurationError("seed must be an integer")
        if (
            isinstance(interval_seconds, bool)
            or not isinstance(interval_seconds, (int, float))
            or interval_seconds < 0
        ):
            raise ConfigurationError(
                "interval_seconds must be a non-negative number"
            )

        try:
            parsed_start_time = parse_aware_timestamp(start_time)
        except SchemaValidationError as exc:
            raise ConfigurationError(f"invalid start_time: {exc}") from exc

        normalized_level = log_level.upper()
        if normalized_level not in VALID_LOG_LEVELS:
            raise ConfigurationError(
                "log_level must be one of "
                + ", ".join(sorted(VALID_LOG_LEVELS))
            )

        if source == MIXED_SOURCE:
            if device_id is not None:
                raise ConfigurationError(
                    "device_id cannot be set when source is mixed"
                )
            resolved_device_id = None
            normalized_source_weights = _parse_source_weights(source_weights)
        else:
            if source_weights is not None:
                raise ConfigurationError(
                    "source_weights can only be used when source is mixed"
                )
            resolved_device_id = (
                device_id
                if device_id is not None
                else DEFAULT_DEVICE_IDS[source]
            )
            normalized_source_weights = None

        return cls(
            source=source,
            count=count,
            seed=seed,
            start_time=parsed_start_time,
            interval_seconds=float(interval_seconds),
            device_id=resolved_device_id,
            location_id=location_id,
            log_level=normalized_level,
            source_weights=normalized_source_weights,
        )


def _parse_source_weights(
    source_weights: str | None,
) -> tuple[tuple[str, int], ...]:
    if source_weights is None:
        return DEFAULT_MIXED_SOURCE_WEIGHTS

    parsed_weights: dict[str, int] = {}
    for raw_entry in source_weights.split(","):
        entry = raw_entry.strip()
        if entry.count("=") != 1:
            raise ConfigurationError(
                "each source weight must use source=integer syntax"
            )
        source, raw_weight = (part.strip() for part in entry.split("=", 1))
        if source not in INDIVIDUAL_SOURCES:
            raise ConfigurationError(f"unknown weighted source: {source}")
        if source in parsed_weights:
            raise ConfigurationError(f"duplicate weighted source: {source}")
        try:
            weight = int(raw_weight)
        except ValueError as exc:
            raise ConfigurationError(
                f"weight for {source} must be an integer"
            ) from exc
        if str(weight) != raw_weight:
            raise ConfigurationError(
                f"weight for {source} must be an integer"
            )
        if weight < 0:
            raise ConfigurationError(
                f"weight for {source} must be non-negative"
            )
        parsed_weights[source] = weight

    missing_sources = [
        source for source in INDIVIDUAL_SOURCES
        if source not in parsed_weights
    ]
    if missing_sources:
        raise ConfigurationError(
            "source_weights is missing: " + ", ".join(missing_sources)
        )

    normalized = tuple(
        (source, parsed_weights[source]) for source in INDIVIDUAL_SOURCES
    )
    if sum(weight for _, weight in normalized) == 0:
        raise ConfigurationError(
            "source_weights must contain at least one positive weight"
        )
    return normalized
