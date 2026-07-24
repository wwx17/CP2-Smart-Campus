"""Deterministic energy-meter event generation."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Iterator
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    CURRENT_MAX_AMPERES,
    CURRENT_MIN_AMPERES,
    VOLTAGE_MAX_VOLTS,
    VOLTAGE_MIN_VOLTS,
    create_energy_meter_event,
)

POWER_FACTOR_MINIMUM = 0.75
POWER_FACTOR_MAXIMUM = 1.00
MEASUREMENT_DECIMAL_PLACES = 2


def generate_energy_meter_events(
    config: SimulatorConfig,
) -> Iterator[dict[str, object]]:
    """Yield validated energy events using an isolated seeded RNG."""
    random_generator = random.Random(config.seed)

    for index in range(config.count):
        event_id = UUID(int=random_generator.getrandbits(128), version=4)
        unrounded_voltage = random_generator.uniform(
            VOLTAGE_MIN_VOLTS,
            VOLTAGE_MAX_VOLTS,
        )
        unrounded_current = random_generator.uniform(
            CURRENT_MIN_AMPERES,
            CURRENT_MAX_AMPERES,
        )
        power_factor = random_generator.uniform(
            POWER_FACTOR_MINIMUM,
            POWER_FACTOR_MAXIMUM,
        )
        unrounded_power = (
            unrounded_voltage * unrounded_current * power_factor
        )

        voltage = round(unrounded_voltage, MEASUREMENT_DECIMAL_PLACES)
        current = round(unrounded_current, MEASUREMENT_DECIMAL_PLACES)
        power_consumption = round(
            unrounded_power,
            MEASUREMENT_DECIMAL_PLACES,
        )
        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )

        yield create_energy_meter_event(
            event_id=event_id,
            event_time=event_time,
            voltage=voltage,
            current=current,
            power_consumption=power_consumption,
            device_id=config.device_id,
            location_id=config.location_id,
        )
