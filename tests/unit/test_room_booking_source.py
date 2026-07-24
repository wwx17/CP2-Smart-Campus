"""Unit tests for deterministic room-booking generation."""

from collections import Counter
import hashlib
import json
import unittest
from uuid import UUID

from simulator.config import SimulatorConfig
from simulator.schema import (
    ROOM_BOOKING_SOURCE,
    validate_room_booking_event,
)
from simulator.sources.room_booking import (
    ATTENDEE_BAND_WEIGHTS,
    ATTENDEE_BAND_WEIGHT_TOTAL,
    BOOKING_DURATION_WEIGHTS,
    BOOKING_DURATION_WEIGHT_TOTAL,
    BOOKING_STATUS_WEIGHTS,
    BOOKING_STATUS_WEIGHT_TOTAL,
    SYNTHETIC_ROOM_IDS,
    generate_room_booking_events,
)


class RoomBookingSourceTests(unittest.TestCase):
    def test_configured_weights_sum_to_one_hundred(self) -> None:
        cases = (
            (BOOKING_STATUS_WEIGHTS, BOOKING_STATUS_WEIGHT_TOTAL),
            (BOOKING_DURATION_WEIGHTS, BOOKING_DURATION_WEIGHT_TOTAL),
            (ATTENDEE_BAND_WEIGHTS, ATTENDEE_BAND_WEIGHT_TOTAL),
        )
        for weights, total in cases:
            with self.subTest(weights=weights):
                self.assertEqual(total, sum(weight for _, weight in weights))
                self.assertEqual(total, 100)

    def test_complete_sequence_with_zero_attendee_statuses_is_stable(
        self,
    ) -> None:
        config = SimulatorConfig.from_values(
            source=ROOM_BOOKING_SOURCE,
            count=20,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
            location_id="campus-main",
        )

        first = list(generate_room_booking_events(config))
        second = list(generate_room_booking_events(config))

        self.assertEqual(first, second)
        self.assertTrue(
            any(
                event["data"]["booking_status"] in ("cancelled", "no_show")
                for event in first
            )
        )
        canonical_sequence = json.dumps(
            first,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        self.assertEqual(
            hashlib.sha256(canonical_sequence).hexdigest(),
            "e20a4dedf580439cd006bb156514c06bce40dad5a5838b45eaf53f69d272058d",
        )

    def test_different_seeds_produce_different_sequences(self) -> None:
        first = list(
            generate_room_booking_events(
                SimulatorConfig.from_values(
                    source=ROOM_BOOKING_SOURCE,
                    seed=1,
                )
            )
        )
        second = list(
            generate_room_booking_events(
                SimulatorConfig.from_values(
                    source=ROOM_BOOKING_SOURCE,
                    seed=2,
                )
            )
        )

        self.assertNotEqual(first, second)

    def test_events_are_valid_independent_samples(self) -> None:
        events = list(
            generate_room_booking_events(
                SimulatorConfig.from_values(
                    source=ROOM_BOOKING_SOURCE,
                    count=20,
                    seed=42,
                    start_time="2026-07-24T08:00:00+08:00",
                    interval_seconds=2.5,
                )
            )
        )

        self.assertEqual(events[0]["event_time"], "2026-07-24T00:00:00Z")
        self.assertEqual(events[1]["event_time"], "2026-07-24T00:00:02.500000Z")
        for event in events:
            validate_room_booking_event(event)
            event_id = UUID(event["event_id"])
            self.assertEqual(event_id.version, 4)
            self.assertEqual(event_id.variant, "specified in RFC 4122")
            self.assertIn(event["data"]["room_id"], SYNTHETIC_ROOM_IDS)
            status = event["data"]["booking_status"]
            if status in ("cancelled", "no_show"):
                self.assertEqual(event["data"]["attendee_count"], 0)

    def test_seeded_distribution_matches_documented_ranges(self) -> None:
        events = list(
            generate_room_booking_events(
                SimulatorConfig.from_values(
                    source=ROOM_BOOKING_SOURCE,
                    count=10_000,
                    seed=2026,
                )
            )
        )
        statuses = Counter(
            event["data"]["booking_status"] for event in events
        )

        self.assertGreater(statuses["confirmed"] / 10_000, 0.42)
        self.assertLess(statuses["confirmed"] / 10_000, 0.48)
        self.assertGreater(statuses["no_show"] / 10_000, 0.025)
        self.assertLess(statuses["no_show"] / 10_000, 0.055)


if __name__ == "__main__":
    unittest.main()
