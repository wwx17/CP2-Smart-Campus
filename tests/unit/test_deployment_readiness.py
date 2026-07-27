"""Tests for the zero-AWS-by-default readiness command."""

from __future__ import annotations

from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from operations.check_readiness import (
    EXIT_PREREQUISITE,
    EXIT_READY,
    main,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_ARGS = [
    "--profile",
    "approved-profile",
    "--region",
    "ap-southeast-1",
    "--parameters",
    "infrastructure/environments/dev.example.json",
]


def successful_runner(command: object, cwd: Path) -> subprocess.CompletedProcess[str]:
    del cwd
    values = list(command)
    stdout = ""
    stderr = ""
    if values[:3] == ["aws", "configure", "list-profiles"]:
        stdout = "approved-profile\n"
    elif values[:2] == ["git", "status"]:
        stdout = ""
    elif values[:3] == ["git", "describe", "--tags"]:
        stdout = "v0.16-quicksight-foundation\n"
    elif values[:2] == ["aws", "--version"]:
        stderr = "aws-cli/2.20.0"
    elif values[:2] == ["sam", "--version"]:
        stdout = "SAM CLI, version 1.130.0"
    return subprocess.CompletedProcess(values, 0, stdout, stderr)


class DeploymentReadinessTests(unittest.TestCase):
    @patch("operations.check_readiness.python_is_compatible", return_value=True)
    def test_default_success_performs_no_identity_or_aws_sdk_call(
        self,
        compatible: Mock,
    ) -> None:
        del compatible
        identity = Mock()
        output = StringIO()
        result = main(
            BASE_ARGS,
            project_root=PROJECT_ROOT,
            runner=successful_runner,
            which=lambda name: f"/tools/{name}",
            identity_checker=identity,
            stdout=output,
        )
        self.assertEqual(result, EXIT_READY)
        identity.assert_not_called()
        self.assertIn("[SKIP] aws-identity", output.getvalue())

    @patch("operations.check_readiness.python_is_compatible", return_value=True)
    def test_identity_requires_explicit_read_only_option(self, _: Mock) -> None:
        identity = Mock()
        result = main(
            BASE_ARGS + ["--check-identity"],
            project_root=PROJECT_ROOT,
            runner=successful_runner,
            which=lambda name: f"/tools/{name}",
            identity_checker=identity,
            stdout=StringIO(),
        )
        self.assertEqual(result, EXIT_READY)
        identity.assert_called_once_with(
            "approved-profile",
            "ap-southeast-1",
        )

    @patch("operations.check_readiness.python_is_compatible", return_value=True)
    def test_machine_report_has_stable_required_contract(self, _: Mock) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "readiness.json"
            result = main(
                BASE_ARGS + ["--report", str(report)],
                project_root=PROJECT_ROOT,
                runner=successful_runner,
                which=lambda name: f"/tools/{name}",
                now=lambda: datetime(2026, 7, 28, tzinfo=UTC),
                stdout=StringIO(),
            )
            parsed = __import__("json").loads(report.read_text())
        self.assertEqual(result, EXIT_READY)
        self.assertEqual(parsed["overall_status"], "ready")
        self.assertEqual(parsed["exit_code"], 0)
        self.assertEqual(parsed["timestamp"], "2026-07-28T00:00:00Z")
        self.assertIn("python", parsed["tool_versions"])
        self.assertIn("aws", parsed["tool_versions"])
        self.assertIn("sam", parsed["tool_versions"])
        self.assertTrue(parsed["checks"])

    @patch("operations.check_readiness.python_is_compatible", return_value=True)
    def test_missing_tool_fails_before_identity(self, _: Mock) -> None:
        identity = Mock()
        result = main(
            BASE_ARGS + ["--check-identity"],
            project_root=PROJECT_ROOT,
            runner=successful_runner,
            which=lambda name: None if name == "sam" else f"/tools/{name}",
            identity_checker=identity,
            stdout=StringIO(),
        )
        self.assertEqual(result, EXIT_PREREQUISITE)
        identity.assert_not_called()


if __name__ == "__main__":
    unittest.main()
