"""Deterministic independent room-booking event generation."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Iterator, TypeVar
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import create_room_booking_event

WeightedValue = TypeVar("WeightedValue")

BOOKING_STATUS_WEIGHTS = (
    ("confirmed", 45),
    ("checked_in", 25),
    ("completed", 18),
    ("cancelled", 8),
    ("no_show", 4),
)
BOOKING_DURATION_WEIGHTS = (
    (30, 20),
    (60, 45),
    (90, 20),
    (120, 10),
    (180, 5),
)
ATTENDEE_BAND_WEIGHTS = (
    ((1, 5), 55),
    ((6, 15), 35),
    ((16, 30), 10),
)
SYNTHETIC_ROOM_IDS = (
    "room-a101",
    "room-a102",
    "room-b201",
    "room-b202",
)

BOOKING_STATUS_WEIGHT_TOTAL = sum(
    weight for _, weight in BOOKING_STATUS_WEIGHTS
)
BOOKING_DURATION_WEIGHT_TOTAL = sum(
    weight for _, weight in BOOKING_DURATION_WEIGHTS
)
ATTENDEE_BAND_WEIGHT_TOTAL = sum(
    weight for _, weight in ATTENDEE_BAND_WEIGHTS
)


def generate_room_booking_events(
    config: SimulatorConfig,
) -> Iterator[dict[str, object]]:
    """Yield deterministic, independent room-booking event samples.

    Every event consumes random operations in this fixed order: UUID bits,
    booking-status draw, duration draw, attendee-band draw, attendee-within-
    band draw, then room-selection draw. No lifecycle or room state is kept.
    """
    random_generator = random.Random(config.seed)

    for index in range(config.count):
        event_id = UUID(int=random_generator.getrandbits(128), version=4)
        booking_status_draw = random_generator.random()
        booking_duration_draw = random_generator.random()
        attendee_band_draw = random_generator.random()
        attendee_within_band_draw = random_generator.random()
        room_selection_draw = random_generator.random()

        booking_status = _select_weighted(
            booking_status_draw,
            BOOKING_STATUS_WEIGHTS,
        )
        booking_duration_minutes = _select_weighted(
            booking_duration_draw,
            BOOKING_DURATION_WEIGHTS,
        )
        attendee_minimum, attendee_maximum = _select_weighted(
            attendee_band_draw,
            ATTENDEE_BAND_WEIGHTS,
        )
        attendee_value_count = attendee_maximum - attendee_minimum + 1
        generated_attendee_count = (
            attendee_minimum
            + int(attendee_within_band_draw * attendee_value_count)
        )
        room_index = min(
            int(room_selection_draw * len(SYNTHETIC_ROOM_IDS)),
            len(SYNTHETIC_ROOM_IDS) - 1,
        )

        attendee_count = generated_attendee_count
        if booking_status in ("cancelled", "no_show"):
            attendee_count = 0

        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )
        yield create_room_booking_event(
            event_id=event_id,
            event_time=event_time,
            booking_status=booking_status,
            room_id=SYNTHETIC_ROOM_IDS[room_index],
            booking_duration_minutes=booking_duration_minutes,
            attendee_count=attendee_count,
            device_id=config.device_id,
            location_id=config.location_id,
        )


def _select_weighted(
    draw: float,
    weighted_values: tuple[tuple[WeightedValue, int], ...],
) -> WeightedValue:
    """Select from ordered weights using cumulative derived thresholds."""
    total_weight = sum(weight for _, weight in weighted_values)
    cumulative_weight = 0
    for value, weight in weighted_values:
        cumulative_weight += weight
        if draw < cumulative_weight / total_weight:
            return value
    return weighted_values[-1][0]
