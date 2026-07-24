"""Configuration model for deterministic local simulation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from simulator.errors import ConfigurationError, SchemaValidationError
from simulator.schema import parse_aware_timestamp

DEFAULT_START_TIME = "2026-01-01T00:00:00Z"
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


@dataclass(frozen=True, slots=True)
class SimulatorConfig:
    """Validated configuration for one environmental simulation run."""

    count: int
    seed: int
    start_time: datetime
    interval_seconds: float
    device_id: str
    location_id: str
    log_level: str

    @classmethod
    def from_values(
        cls,
        *,
        count: int = 1,
        seed: int = 0,
        start_time: str = DEFAULT_START_TIME,
        interval_seconds: float = 1.0,
        device_id: str = "env-sensor-001",
        location_id: str = "room-a101",
        log_level: str = "INFO",
    ) -> SimulatorConfig:
        """Validate raw values and construct an immutable configuration."""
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

        return cls(
            count=count,
            seed=seed,
            start_time=parsed_start_time,
            interval_seconds=float(interval_seconds),
            device_id=device_id,
            location_id=location_id,
            log_level=normalized_level,
        )
