"""Deterministic weighted orchestration of existing source generators."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Callable, Iterator

from simulator.config import (
    INDIVIDUAL_SOURCES,
    MIXED_SOURCE,
    SimulatorConfig,
)
from simulator.errors import ConfigurationError, SchemaValidationError
from simulator.schema import (
    ACCESS_CONTROL_SOURCE,
    ENERGY_METER_SOURCE,
    ENVIRONMENTAL_SOURCE,
    HVAC_SYSTEM_SOURCE,
    ROOM_BOOKING_SOURCE,
    format_utc_timestamp,
    validate_access_control_event,
    validate_energy_meter_event,
    validate_environmental_event,
    validate_hvac_event,
    validate_room_booking_event,
)
from simulator.sources.access_control import generate_access_control_events
from simulator.sources.energy import generate_energy_meter_events
from simulator.sources.environmental import generate_environmental_events
from simulator.sources.hvac import generate_hvac_events
from simulator.sources.room_booking import generate_room_booking_events

Event = dict[str, object]
GeneratorFunction = Callable[[SimulatorConfig], Iterator[Event]]
ValidatorFunction = Callable[[dict[str, object]], None]

SOURCE_GENERATORS: dict[str, GeneratorFunction] = {
    ENVIRONMENTAL_SOURCE: generate_environmental_events,
    ENERGY_METER_SOURCE: generate_energy_meter_events,
    HVAC_SYSTEM_SOURCE: generate_hvac_events,
    ACCESS_CONTROL_SOURCE: generate_access_control_events,
    ROOM_BOOKING_SOURCE: generate_room_booking_events,
}
SOURCE_VALIDATORS: dict[str, ValidatorFunction] = {
    ENVIRONMENTAL_SOURCE: validate_environmental_event,
    ENERGY_METER_SOURCE: validate_energy_meter_event,
    HVAC_SYSTEM_SOURCE: validate_hvac_event,
    ACCESS_CONTROL_SOURCE: validate_access_control_event,
    ROOM_BOOKING_SOURCE: validate_room_booking_event,
}


def generate_mixed_events(
    config: SimulatorConfig,
) -> Iterator[Event]:
    """Yield weighted events by invoking a fresh one-event generator each time."""
    if config.source != MIXED_SOURCE or config.source_weights is None:
        raise ConfigurationError(
            "mixed generation requires normalized source weights"
        )
    if tuple(source for source, _ in config.source_weights) != INDIVIDUAL_SOURCES:
        raise ConfigurationError(
            "mixed source weights are not in canonical source order"
        )
    total_weight = sum(weight for _, weight in config.source_weights)
    if total_weight == 0:
        raise ConfigurationError(
            "mixed source weights must have a positive total"
        )

    selector_rng = random.Random(config.seed)
    for index in range(config.count):
        source_draw = selector_rng.random()
        derived_event_seed = selector_rng.getrandbits(128)
        selected_source = _select_source(
            source_draw,
            config.source_weights,
            total_weight,
        )
        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )
        one_event_config = SimulatorConfig.from_values(
            source=selected_source,
            count=1,
            seed=derived_event_seed,
            start_time=format_utc_timestamp(event_time),
            interval_seconds=config.interval_seconds,
            device_id=None,
            location_id=config.location_id,
            log_level=config.log_level,
        )
        selected_generator = SOURCE_GENERATORS[selected_source]
        event = next(selected_generator(one_event_config))
        if event.get("source") != selected_source:
            raise SchemaValidationError(
                "mixed generator emitted an event with a mismatched source"
            )
        SOURCE_VALIDATORS[selected_source](event)
        yield event


def _select_source(
    draw: float,
    normalized_weights: tuple[tuple[str, int], ...],
    total_weight: int,
) -> str:
    cumulative_weight = 0
    for source, weight in normalized_weights:
        cumulative_weight += weight
        if draw < cumulative_weight / total_weight:
            return source
    return normalized_weights[-1][0]
