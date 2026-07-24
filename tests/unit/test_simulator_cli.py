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

    def test_environmental_source_remains_default(self) -> None:
        exit_code, stdout, stderr = self.run_cli([])
        event = json.loads(stdout)

        self.assertEqual(exit_code, 0)
        self.assertEqual(event["source"], "environmental_sensor")
        self.assertEqual(event["metadata"]["device_id"], "env-sensor-001")
        self.assertIn("source=environmental_sensor", stderr)

    def test_energy_source_uses_implicit_device_default(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            ["--source", "energy_meter"]
        )
        event = json.loads(stdout)

        self.assertEqual(exit_code, 0)
        self.assertEqual(event["source"], "energy_meter")
        self.assertEqual(event["metadata"]["device_id"], "energy-meter-001")
        self.assertIn("source=energy_meter", stderr)

    def test_hvac_source_uses_implicit_device_default(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            ["--source", "hvac_system"]
        )
        event = json.loads(stdout)

        self.assertEqual(exit_code, 0)
        self.assertEqual(event["source"], "hvac_system")
        self.assertEqual(event["metadata"]["device_id"], "hvac-unit-001")
        self.assertIn("source=hvac_system", stderr)

    def test_access_control_source_uses_implicit_device_default(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            ["--source", "access_control_system"]
        )
        event = json.loads(stdout)

        self.assertEqual(exit_code, 0)
        self.assertEqual(event["source"], "access_control_system")
        self.assertEqual(
            event["metadata"]["device_id"],
            "access-controller-001",
        )
        self.assertIn("source=access_control_system", stderr)

    def test_room_booking_source_uses_implicit_device_default(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            ["--source", "room_booking_system"]
        )
        event = json.loads(stdout)

        self.assertEqual(exit_code, 0)
        self.assertEqual(event["source"], "room_booking_system")
        self.assertEqual(
            event["metadata"]["device_id"],
            "booking-system-001",
        )
        self.assertIn("source=room_booking_system", stderr)

    def test_mixed_source_writes_json_lines_and_logs_to_stderr(self) -> None:
        exit_code, stdout, stderr = self.run_cli(
            ["--source", "mixed", "--count", "10", "--seed", "42"]
        )
        events = [json.loads(line) for line in stdout.splitlines()]

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(events), 10)
        self.assertTrue(all(event["source"] != "mixed" for event in events))
        self.assertIn("source=mixed", stderr)

    def test_mixed_custom_weights_select_one_enabled_source(self) -> None:
        weights = (
            "room_booking_system=0,access_control_system=0,hvac_system=0,"
            "energy_meter=0,environmental_sensor=100"
        )
        exit_code, stdout, _ = self.run_cli(
            [
                "--source",
                "mixed",
                "--count",
                "5",
                "--source-weights",
                weights,
            ]
        )
        events = [json.loads(line) for line in stdout.splitlines()]

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            {event["source"] for event in events},
            {"environmental_sensor"},
        )

    def test_invalid_mixed_cli_configuration_exits_with_code_two(self) -> None:
        invalid_cases = (
            ["--source", "mixed", "--device-id", "shared-device-001"],
            [
                "--source",
                "mixed",
                "--source-weights",
                (
                    "environmental_sensor=0,energy_meter=0,hvac_system=0,"
                    "access_control_system=0,room_booking_system=0"
                ),
            ],
            [
                "--source",
                "environmental_sensor",
                "--source-weights",
                (
                    "environmental_sensor=20,energy_meter=20,hvac_system=20,"
                    "access_control_system=20,room_booking_system=20"
                ),
            ],
        )
        for arguments in invalid_cases:
            with self.subTest(arguments=arguments):
                with self.assertRaises(SystemExit) as context:
                    self.run_cli(arguments)
                self.assertEqual(context.exception.code, 2)

    def test_explicit_device_id_overrides_each_source_default(self) -> None:
        for source in (
            "environmental_sensor",
            "energy_meter",
            "hvac_system",
            "access_control_system",
            "room_booking_system",
        ):
            with self.subTest(source=source):
                exit_code, stdout, _ = self.run_cli(
                    [
                        "--source",
                        source,
                        "--device-id",
                        "custom-device-007",
                    ]
                )
                event = json.loads(stdout)
                self.assertEqual(exit_code, 0)
                self.assertEqual(
                    event["metadata"]["device_id"],
                    "custom-device-007",
                )

    def test_invalid_source_exits_with_code_two(self) -> None:
        with self.assertRaises(SystemExit) as context:
            self.run_cli(["--source", "unsupported_source"])

        self.assertEqual(context.exception.code, 2)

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
