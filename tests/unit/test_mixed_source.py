"""Unit tests for deterministic multi-source generation."""

from collections import Counter
import hashlib
import json
import unittest
from unittest.mock import patch
from uuid import UUID

from simulator.config import (
    INDIVIDUAL_SOURCES,
    MIXED_SOURCE,
    SimulatorConfig,
)
from simulator.sources.mixed import (
    SOURCE_GENERATORS,
    SOURCE_VALIDATORS,
    generate_mixed_events,
)
from simulator.sources.environmental import generate_environmental_events


class MixedSourceTests(unittest.TestCase):
    def test_same_configuration_produces_identical_events(self) -> None:
        config = SimulatorConfig.from_values(
            source=MIXED_SOURCE,
            count=20,
            seed=42,
            start_time="2026-07-24T08:00:00Z",
            interval_seconds=5,
        )

        first = list(generate_mixed_events(config))
        second = list(generate_mixed_events(config))

        self.assertEqual(first, second)

    def test_different_seed_produces_different_events(self) -> None:
        first = list(
            generate_mixed_events(
                SimulatorConfig.from_values(source=MIXED_SOURCE, seed=1)
            )
        )
        second = list(
            generate_mixed_events(
                SimulatorConfig.from_values(source=MIXED_SOURCE, seed=2)
            )
        )

        self.assertNotEqual(first, second)

    def test_events_use_existing_schemas_defaults_and_shared_timeline(
        self,
    ) -> None:
        config = SimulatorConfig.from_values(
            source=MIXED_SOURCE,
            count=30,
            seed=42,
            start_time="2026-07-24T08:00:00+08:00",
            interval_seconds=2.5,
            location_id="campus-main",
        )
        expected_device_ids = {
            "environmental_sensor": "env-sensor-001",
            "energy_meter": "energy-meter-001",
            "hvac_system": "hvac-unit-001",
            "access_control_system": "access-controller-001",
            "room_booking_system": "booking-system-001",
        }

        events = list(generate_mixed_events(config))

        self.assertEqual(events[0]["event_time"], "2026-07-24T00:00:00Z")
        self.assertEqual(events[1]["event_time"], "2026-07-24T00:00:02.500000Z")
        for event in events:
            source = event["source"]
            self.assertIn(source, INDIVIDUAL_SOURCES)
            SOURCE_VALIDATORS[source](event)
            self.assertEqual(
                event["metadata"]["device_id"],
                expected_device_ids[source],
            )
            event_id = UUID(event["event_id"])
            self.assertEqual(event_id.version, 4)
            self.assertEqual(event_id.variant, "specified in RFC 4122")

    def test_zero_weight_configuration_emits_only_enabled_source(self) -> None:
        weights = (
            "environmental_sensor=100,energy_meter=0,hvac_system=0,"
            "access_control_system=0,room_booking_system=0"
        )
        events = list(
            generate_mixed_events(
                SimulatorConfig.from_values(
                    source=MIXED_SOURCE,
                    count=100,
                    seed=42,
                    source_weights=weights,
                )
            )
        )

        self.assertEqual(
            {event["source"] for event in events},
            {"environmental_sensor"},
        )

    def test_equal_weight_sample_contains_all_sources(self) -> None:
        events = list(
            generate_mixed_events(
                SimulatorConfig.from_values(
                    source=MIXED_SOURCE,
                    count=1_000,
                    seed=2026,
                )
            )
        )
        counts = Counter(event["source"] for event in events)

        self.assertEqual(set(counts), set(INDIVIDUAL_SOURCES))
        for source in INDIVIDUAL_SOURCES:
            self.assertGreater(counts[source], 150)
            self.assertLess(counts[source], 250)

    def test_seed_42_default_weight_complete_output_digest(self) -> None:
        events = list(
            generate_mixed_events(
                SimulatorConfig.from_values(
                    source=MIXED_SOURCE,
                    count=100,
                    seed=42,
                )
            )
        )
        canonical_output = "\n".join(
            json.dumps(event, sort_keys=True, separators=(",", ":"))
            for event in events
        ).encode()

        self.assertEqual(len(events), 100)
        self.assertEqual(
            hashlib.sha256(canonical_output).hexdigest(),
            "84de00cac76f8ab9f744c1a40c3f5f5f833587bc1775eed11147ce809bae50c8",
        )

    def test_each_event_uses_one_fresh_one_event_configuration(self) -> None:
        received_configs: list[SimulatorConfig] = []

        def recording_generator(
            config: SimulatorConfig,
        ):
            received_configs.append(config)
            yield from generate_environmental_events(config)

        weights = (
            "environmental_sensor=100,energy_meter=0,hvac_system=0,"
            "access_control_system=0,room_booking_system=0"
        )
        config = SimulatorConfig.from_values(
            source=MIXED_SOURCE,
            count=5,
            seed=42,
            source_weights=weights,
        )

        with patch.dict(
            SOURCE_GENERATORS,
            {"environmental_sensor": recording_generator},
        ):
            events = list(generate_mixed_events(config))

        self.assertEqual(len(events), 5)
        self.assertEqual(len(received_configs), 5)
        self.assertEqual(
            len({id(event_config) for event_config in received_configs}),
            5,
        )
        self.assertTrue(
            all(event_config.count == 1 for event_config in received_configs)
        )


if __name__ == "__main__":
    unittest.main()
