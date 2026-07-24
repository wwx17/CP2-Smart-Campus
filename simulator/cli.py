"""Command-line interface for local simulator execution."""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
import sys

from simulator.config import (
    DEFAULT_START_TIME,
    MIXED_SOURCE,
    SUPPORTED_SOURCES,
    SimulatorConfig,
)
from simulator.errors import ConfigurationError, SimulatorError
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
)
from simulator.sources.access_control import generate_access_control_events
from simulator.sources.energy import generate_energy_meter_events
from simulator.sources.environmental import generate_environmental_events
from simulator.sources.hvac import generate_hvac_events
from simulator.sources.mixed import generate_mixed_events
from simulator.sources.room_booking import generate_room_booking_events

LOGGER_NAME = "smart_campus_simulator"


def build_parser() -> argparse.ArgumentParser:
    """Create the simulator argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m simulator",
        description=(
            "Generate deterministic local smart-campus events as "
            "newline-delimited JSON."
        ),
    )
    parser.add_argument(
        "--source",
        choices=sorted(SUPPORTED_SOURCES),
        default=ENVIRONMENTAL_SOURCE,
    )
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--start-time", default=DEFAULT_START_TIME)
    parser.add_argument("--interval-seconds", type=float, default=1.0)
    parser.add_argument("--device-id")
    parser.add_argument("--source-weights")
    parser.add_argument("--location-id", default="room-a101")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the simulator and return a process exit code."""
    parser = build_parser()
    arguments = parser.parse_args(argv)

    try:
        config = SimulatorConfig.from_values(
            source=arguments.source,
            count=arguments.count,
            seed=arguments.seed,
            start_time=arguments.start_time,
            interval_seconds=arguments.interval_seconds,
            device_id=arguments.device_id,
            location_id=arguments.location_id,
            log_level=arguments.log_level,
            source_weights=arguments.source_weights,
        )
    except ConfigurationError as exc:
        parser.error(str(exc))

    logger = _configure_logger(config.log_level)
    try:
        generated_count = 0
        generator = {
            ACCESS_CONTROL_SOURCE: generate_access_control_events,
            ENVIRONMENTAL_SOURCE: generate_environmental_events,
            ENERGY_METER_SOURCE: generate_energy_meter_events,
            HVAC_SYSTEM_SOURCE: generate_hvac_events,
            ROOM_BOOKING_SOURCE: generate_room_booking_events,
            MIXED_SOURCE: generate_mixed_events,
        }[config.source]
        for event in generator(config):
            print(
                json.dumps(event, sort_keys=True, separators=(",", ":")),
                file=sys.stdout,
            )
            generated_count += 1
    except SimulatorError as exc:
        logger.error("simulation_failed error=%s", exc)
        return 1

    logger.info(
        "simulation_complete source=%s event_count=%d",
        config.source,
        generated_count,
    )
    return 0


def _configure_logger(log_level: str) -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(log_level)
    logger.propagate = False
    return logger
