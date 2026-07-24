"""Unit tests for simulator configuration."""

import unittest

from simulator.config import SimulatorConfig
from simulator.errors import ConfigurationError


class SimulatorConfigTests(unittest.TestCase):
    def test_defaults_are_valid_and_timezone_aware(self) -> None:
        config = SimulatorConfig.from_values()

        self.assertIsNotNone(config.start_time.tzinfo)
        self.assertEqual(config.start_time.utcoffset().total_seconds(), 0)
        self.assertEqual(config.seed, 0)

    def test_naive_start_time_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "timezone"):
            SimulatorConfig.from_values(
                start_time="2026-07-24T08:00:00"
            )

    def test_invalid_count_interval_and_log_level_are_rejected(self) -> None:
        invalid_values = (
            {"count": 0},
            {"count": 10_001},
            {"interval_seconds": -0.1},
            {"log_level": "VERBOSE"},
        )

        for values in invalid_values:
            with self.subTest(values=values):
                with self.assertRaises(ConfigurationError):
                    SimulatorConfig.from_values(**values)


if __name__ == "__main__":
    unittest.main()
