"""Unit tests for command-line simulator behaviour."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from simulator.cli import main


class SimulatorCliTests(unittest.TestCase):
    def run_cli(self, arguments: list[str]) -> tuple[int, str, str]:
        stdout = StringIO()
        stderr = StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = main(arguments)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_cli_writes_json_lines_and_logs_to_stderr(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            [
                "--count",
                "2",
                "--seed",
                "42",
                "--start-time",
                "2026-07-24T08:00:00Z",
            ]
        )

        lines = stdout.splitlines()
        self.assertEqual(exit_code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(json.loads(line) for line in lines))
        self.assertNotIn("simulation_complete", stdout)
        self.assertIn("simulation_complete", stderr)

    def test_identical_cli_arguments_produce_identical_json(self) -> None:
        arguments = [
            "--count",
            "2",
            "--seed",
            "99",
            "--start-time",
            "2026-07-24T08:00:00Z",
        ]

        first = self.run_cli(arguments)
        second = self.run_cli(arguments)

        self.assertEqual(first[0], 0)
        self.assertEqual(first[1], second[1])

    def test_invalid_naive_timestamp_exits_with_code_two(self) -> None:
        with self.assertRaises(SystemExit) as context:
            self.run_cli(
                ["--start-time", "2026-07-24T08:00:00"]
            )

        self.assertEqual(context.exception.code, 2)

    def test_expected_generation_failure_returns_one(self) -> None:
        with patch(
            "simulator.cli.generate_environmental_events",
            side_effect=RuntimeSimulatorError("controlled failure"),
        ):
            exit_code, stdout, stderr = self.run_cli([])

        self.assertEqual(exit_code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("controlled failure", stderr)


from simulator.errors import SimulatorError


class RuntimeSimulatorError(SimulatorError):
    """Controlled expected error used by the CLI test."""


if __name__ == "__main__":
    unittest.main()
