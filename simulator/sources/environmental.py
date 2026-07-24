"""Deterministic environmental-sensor event generation."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Iterator
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    HUMIDITY_MAX_PERCENT,
    HUMIDITY_MIN_PERCENT,
    TEMPERATURE_MAX_CELSIUS,
    TEMPERATURE_MIN_CELSIUS,
    create_environmental_event,
)


def generate_environmental_events(
    config: SimulatorConfig,
) -> Iterator[dict[str, object]]:
    """Yield validated environmental events using an isolated seeded RNG."""
    random_generator = random.Random(config.seed)

    for index in range(config.count):
        event_id = UUID(int=random_generator.getrandbits(128), version=4)
        temperature = round(
            random_generator.uniform(
                TEMPERATURE_MIN_CELSIUS,
                TEMPERATURE_MAX_CELSIUS,
            ),
            2,
        )
        humidity = round(
            random_generator.uniform(
                HUMIDITY_MIN_PERCENT,
                HUMIDITY_MAX_PERCENT,
            ),
            2,
        )
        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )

        yield create_environmental_event(
            event_id=event_id,
            event_time=event_time,
            temperature=temperature,
            humidity=humidity,
            device_id=config.device_id,
            location_id=config.location_id,
        )
