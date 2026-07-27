"""Pure and subprocess-backed deployment-readiness checks."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

REQUIRED_FILES = (
    "AGENTS.md",
    "README.md",
    "pyproject.toml",
    "template.yaml",
    "simulator/schema.py",
    "src/ingestion/handler.py",
    "analytics/athena/queries.py",
    "infrastructure/environments/dev.example.json",
)
REGION_PATTERN = re.compile(r"^[a-z]{2}(?:-gov)?-[a-z]+-\d+$")
PROFILE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
CommandRunner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class CheckResult:
    """One deterministic readiness check result."""

    name: str
    status: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {
            "detail": self.detail,
            "name": self.name,
            "status": self.status,
        }


def run_command(
    command: Sequence[str],
    cwd: Path,
) -> subprocess.CompletedProcess[str]:
    """Run one bounded local command without a shell."""
    return subprocess.run(
        list(command),
        cwd=cwd,
        capture_output=True,
        check=False,
        text=True,
    )


def load_template(path: Path) -> dict[str, Any]:
    """Parse the JSON-formatted SAM template as an object."""
    parsed = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict) or not isinstance(
        parsed.get("Resources"), dict
    ):
        raise ValueError("template must contain a Resources object")
    return parsed


def load_parameters(
    path: Path,
    template: dict[str, Any],
) -> dict[str, str]:
    """Resolve tracked deployment parameters against template defaults."""
    supplied = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(supplied, dict):
        raise ValueError("parameter file must contain a JSON object")
    declarations = template.get("Parameters")
    if not isinstance(declarations, dict):
        raise ValueError("template parameters are missing")
    unknown = set(supplied) - set(declarations)
    if unknown:
        raise ValueError("parameter file contains unsupported names")

    resolved: dict[str, str] = {}
    for name, declaration in declarations.items():
        if not isinstance(declaration, dict):
            raise ValueError("template parameter declaration is malformed")
        value = supplied.get(name, declaration.get("Default"))
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a string")
        allowed = declaration.get("AllowedValues")
        if allowed is not None and value not in allowed:
            raise ValueError(f"{name} is not allowlisted")
        pattern = declaration.get("AllowedPattern")
        if pattern is not None and re.fullmatch(pattern, value) is None:
            raise ValueError(f"{name} does not match its allowed pattern")
        resolved[name] = value

    if resolved["EnableQuickSight"] == "true":
        if not resolved["QuickSightNamespace"]:
            raise ValueError(
                "QuickSightNamespace is required when QuickSight is enabled"
            )
        if not resolved["QuickSightPrincipalName"]:
            raise ValueError(
                "QuickSightPrincipalName is required when QuickSight is enabled"
            )
    return resolved


def parse_tool_version(output: str) -> str:
    """Return one safe, compact tool-version line."""
    line = " ".join(output.strip().split())
    return line[:160] if line else "unknown"


def local_profile_exists(
    profile: str,
    *,
    project_root: Path,
    runner: CommandRunner = run_command,
) -> bool:
    """Inspect AWS CLI local configuration without contacting AWS."""
    result = runner(
        ("aws", "configure", "list-profiles"),
        project_root,
    )
    if result.returncode != 0:
        return False
    return profile in {line.strip() for line in result.stdout.splitlines()}


def git_version(project_root: Path, runner: CommandRunner = run_command) -> str:
    """Return an exact local tag when available, otherwise the short commit."""
    tag = runner(
        ("git", "describe", "--tags", "--exact-match"),
        project_root,
    )
    if tag.returncode == 0 and tag.stdout.strip():
        return parse_tool_version(tag.stdout)
    commit = runner(("git", "rev-parse", "--short", "HEAD"), project_root)
    if commit.returncode == 0:
        return parse_tool_version(commit.stdout)
    return "unavailable"


def python_is_compatible() -> bool:
    """Return whether the active interpreter satisfies the project floor."""
    return sys.version_info >= (3, 12)
