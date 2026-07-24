"""Deterministic independent access-control event generation."""

from __future__ import annotations

from datetime import timedelta
import random
from typing import Iterator
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import create_access_control_event

ACCESS_EVENT_TYPE_WEIGHTS = (
    ("rfid_access", 80),
    ("door_opened", 9),
    ("door_closed", 9),
    ("door_forced_open", 2),
)
RFID_OUTCOME_WEIGHTS = (
    ("granted", 92),
    ("denied", 8),
)
SYNTHETIC_DOOR_IDS = ("door-001", "door-002", "door-003")

ACCESS_EVENT_TYPE_WEIGHT_TOTAL = sum(
    weight for _, weight in ACCESS_EVENT_TYPE_WEIGHTS
)
RFID_OUTCOME_WEIGHT_TOTAL = sum(
    weight for _, weight in RFID_OUTCOME_WEIGHTS
)


def generate_access_control_events(
    config: SimulatorConfig,
) -> Iterator[dict[str, object]]:
    """Yield deterministic, independent access-control event samples.

    Every event consumes random operations in this fixed order: UUID bits,
    event-type draw, RFID-outcome draw, then door-selection draw. No result
    depends on an earlier event and no door state is retained or inferred.
    """
    random_generator = random.Random(config.seed)

    for index in range(config.count):
        event_id = UUID(int=random_generator.getrandbits(128), version=4)
        event_type_draw = random_generator.random()
        access_result_draw = random_generator.random()
        door_selection_draw = random_generator.random()

        event_type = _select_weighted(
            event_type_draw,
            ACCESS_EVENT_TYPE_WEIGHTS,
        )
        if event_type == "rfid_access":
            access_result = _select_weighted(
                access_result_draw,
                RFID_OUTCOME_WEIGHTS,
            )
            credential_type = "rfid_card"
        else:
            access_result = "not_applicable"
            credential_type = "none"

        door_index = min(
            int(door_selection_draw * len(SYNTHETIC_DOOR_IDS)),
            len(SYNTHETIC_DOOR_IDS) - 1,
        )
        event_time = config.start_time + timedelta(
            seconds=index * config.interval_seconds
        )

        yield create_access_control_event(
            event_id=event_id,
            event_time=event_time,
            event_type=event_type,
            access_result=access_result,
            credential_type=credential_type,
            door_id=SYNTHETIC_DOOR_IDS[door_index],
            device_id=config.device_id,
            location_id=config.location_id,
        )


def _select_weighted(
    draw: float,
    weighted_values: tuple[tuple[str, int], ...],
) -> str:
    """Select from ordered weights using cumulative derived thresholds."""
    total_weight = sum(weight for _, weight in weighted_values)
    cumulative_weight = 0
    for value, weight in weighted_values:
        cumulative_weight += weight
        if draw < cumulative_weight / total_weight:
            return value
    return weighted_values[-1][0]
