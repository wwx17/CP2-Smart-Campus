"""Deterministic HVAC status event generation."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Iterator
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    HVAC_FAN_SPEED_RANGES_RPM,
    HVAC_OPERATING_STATUSES,
    HVAC_ROOM_TEMPERATURE_MAX_CELSIUS,
    HVAC_ROOM_TEMPERATURE_MIN_CELSIUS,
    create_hvac_event,
)

ROOM_TEMPERATURE_DECIMAL_PLACES = 2


def generate_hvac_events(
    config: SimulatorConfig,
) -> Iterator[dict[str, object]]:
    """Yield validated HVAC events using a fixed seeded random sequence.

    Operating statuses are selected uniformly from the fixed ordered tuple.
    Every event consumes random operations in this order: UUID bits, status
    index, fan-speed draw, then room-temperature draw.
    """
    random_generator = random.Random(config.seed)

    for index in range(config.count):
        event_id = UUID(int=random_generator.getrandbits(128), version=4)
        status_index = random_generator.randrange(len(HVAC_OPERATING_STATUSES))
        operating_status = HVAC_OPERATING_STATUSES[status_index]
        fan_speed_draw = random_generator.random()
        unrounded_room_temperature = random_generator.uniform(
            HVAC_ROOM_TEMPERATURE_MIN_CELSIUS,
            HVAC_ROOM_TEMPERATURE_MAX_CELSIUS,
        )

        minimum_fan_speed, maximum_fan_speed = (
            HVAC_FAN_SPEED_RANGES_RPM[operating_status]
        )
        if minimum_fan_speed == maximum_fan_speed:
            fan_speed = minimum_fan_speed
        else:
            number_of_values = maximum_fan_speed - minimum_fan_speed + 1
            fan_speed = (
                minimum_fan_speed
                + int(fan_speed_draw * number_of_values)
            )

        room_temperature = round(
            unrounded_room_temperature,
            ROOM_TEMPERATURE_DECIMAL_PLACES,
        )
        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )

        yield create_hvac_event(
            event_id=event_id,
            event_time=event_time,
            operating_status=operating_status,
            fan_speed=fan_speed,
            room_temperature=room_temperature,
            device_id=config.device_id,
            location_id=config.location_id,
        )
