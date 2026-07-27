"""Deterministic deployment-readiness CLI with no AWS calls by default."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
import sys
from typing import Any, TextIO

from operations.readiness import (
    CheckResult,
    CommandRunner,
    PROFILE_PATTERN,
    REGION_PATTERN,
    REQUIRED_FILES,
    git_version,
    load_parameters,
    load_template,
    local_profile_exists,
    parse_tool_version,
    python_is_compatible,
    run_command,
)

EXIT_READY = 0
EXIT_USAGE = 2
EXIT_PREREQUISITE = 3
EXIT_TEMPLATE = 4
EXIT_TESTS = 5
EXIT_WORKTREE = 6
EXIT_IDENTITY = 7


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(description="Check deployment readiness.")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--parameters", required=True, type=Path)
    parser.add_argument("--allow-dirty", action="store_true")
    parser.add_argument("--check-identity", action="store_true")
    parser.add_argument("--report", type=Path)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    project_root: Path | None = None,
    runner: CommandRunner = run_command,
    which: Callable[[str], str | None] = shutil.which,
    identity_checker: Callable[[str, str], None] | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run local checks and optionally one explicitly approved identity read."""
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    root = project_root or Path(__file__).resolve().parents[1]
    checks: list[CheckResult] = []
    versions: dict[str, str] = {}
    exit_code = EXIT_READY

    try:
        args = build_parser().parse_args(argv)
    except (SystemExit, ValueError):
        return EXIT_USAGE

    if (
        PROFILE_PATTERN.fullmatch(args.profile) is None
        or REGION_PATTERN.fullmatch(args.region) is None
    ):
        checks.append(CheckResult("arguments", "FAIL", "profile or region invalid"))
        exit_code = EXIT_USAGE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("arguments", "PASS", "operator context is valid"))

    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        checks.append(CheckResult("project-files", "FAIL", "required files missing"))
        exit_code = EXIT_PREREQUISITE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("project-files", "PASS", "required files found"))

    versions["python"] = parse_tool_version(sys.version)
    if not python_is_compatible():
        checks.append(CheckResult("python", "FAIL", "Python 3.12 or later required"))
        exit_code = EXIT_PREREQUISITE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("python", "PASS", versions["python"]))

    for tool, command in (
        ("aws", ("aws", "--version")),
        ("sam", ("sam", "--version")),
    ):
        if which(tool) is None:
            versions[tool] = "unavailable"
            checks.append(CheckResult(tool, "FAIL", f"{tool} CLI is unavailable"))
            exit_code = EXIT_PREREQUISITE
            return _finish(args.report, checks, versions, exit_code, now, output)
        version_result = runner(command, root)
        version_text = version_result.stdout or version_result.stderr
        versions[tool] = parse_tool_version(version_text)
        if version_result.returncode != 0:
            checks.append(CheckResult(tool, "FAIL", f"{tool} version check failed"))
            exit_code = EXIT_PREREQUISITE
            return _finish(args.report, checks, versions, exit_code, now, output)
        checks.append(CheckResult(tool, "PASS", versions[tool]))

    if not local_profile_exists(args.profile, project_root=root, runner=runner):
        checks.append(CheckResult("aws-profile", "FAIL", "profile not configured"))
        exit_code = EXIT_PREREQUISITE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("aws-profile", "PASS", "profile configured locally"))
    checks.append(CheckResult("aws-region", "PASS", "region supplied explicitly"))

    try:
        template = load_template(root / "template.yaml")
        parameters = load_parameters(
            (root / args.parameters).resolve()
            if not args.parameters.is_absolute()
            else args.parameters,
            template,
        )
    except (OSError, ValueError, json.JSONDecodeError):
        checks.append(CheckResult("template-parameters", "FAIL", "configuration invalid"))
        exit_code = EXIT_TEMPLATE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("template-parameters", "PASS", "template and parameters valid"))
    quicksight = parameters["EnableQuickSight"]
    checks.append(
        CheckResult(
            "quicksight",
            "PASS",
            f"explicit setting is {quicksight}",
        )
    )

    dirty = runner(("git", "status", "--porcelain"), root)
    if dirty.returncode != 0 or (dirty.stdout.strip() and not args.allow_dirty):
        checks.append(CheckResult("git-worktree", "FAIL", "worktree is not clean"))
        exit_code = EXIT_WORKTREE
        return _finish(args.report, checks, versions, exit_code, now, output)
    detail = "dirty state acknowledged" if dirty.stdout.strip() else "worktree clean"
    checks.append(CheckResult("git-worktree", "PASS", detail))
    versions["project"] = git_version(root, runner)

    for name, command in (
        (
            "unit-tests",
            (sys.executable, "-m", "unittest", "discover", "-s", "tests/unit", "-p", "test_*.py"),
        ),
        (
            "infrastructure-tests",
            (
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests/infrastructure",
                "-p",
                "test_*.py",
            ),
        ),
    ):
        result = runner(command, root)
        if result.returncode != 0:
            checks.append(CheckResult(name, "FAIL", "test suite failed"))
            exit_code = EXIT_TESTS
            return _finish(args.report, checks, versions, exit_code, now, output)
        checks.append(CheckResult(name, "PASS", "test suite passed"))

    sam_result = runner(
        ("sam", "validate", "--template-file", "template.yaml", "--lint"),
        root,
    )
    if sam_result.returncode != 0:
        checks.append(CheckResult("sam-validation", "FAIL", "SAM validation failed"))
        exit_code = EXIT_TEMPLATE
        return _finish(args.report, checks, versions, exit_code, now, output)
    checks.append(CheckResult("sam-validation", "PASS", "template validated locally"))

    if args.check_identity:
        try:
            checker = identity_checker or _default_identity_check
            checker(args.profile, args.region)
        except Exception:
            checks.append(CheckResult("aws-identity", "FAIL", "identity unavailable"))
            exit_code = EXIT_IDENTITY
            return _finish(args.report, checks, versions, exit_code, now, output)
        checks.append(CheckResult("aws-identity", "PASS", "read-only identity confirmed"))
    else:
        checks.append(CheckResult("aws-identity", "SKIP", "not explicitly requested"))

    return _finish(args.report, checks, versions, EXIT_READY, now, output)


def _default_identity_check(profile: str, region: str) -> None:
    """Perform the sole optional readiness AWS operation."""
    try:
        import boto3
    except Exception as exc:
        raise RuntimeError("boto3 unavailable") from exc
    boto3.Session(profile_name=profile, region_name=region).client(
        "sts"
    ).get_caller_identity()


def _finish(
    report_path: Path | None,
    checks: list[CheckResult],
    versions: dict[str, str],
    exit_code: int,
    now: Callable[[], datetime],
    output: TextIO,
) -> int:
    for check in checks:
        output.write(f"[{check.status}] {check.name}: {check.detail}\n")
    status = "ready" if exit_code == EXIT_READY else "not-ready"
    output.write(f"overall: {status} (exit_code={exit_code})\n")
    if report_path is not None:
        report = {
            "checks": [check.as_dict() for check in checks],
            "exit_code": exit_code,
            "overall_status": status,
            "timestamp": now().astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "tool_versions": dict(sorted(versions.items())),
        }
        report_path.write_text(
            json.dumps(report, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
