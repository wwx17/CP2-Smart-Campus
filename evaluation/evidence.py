"""Generate an empty, provenance-labelled evidence manifest locally."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

from evaluation.performance import current_milestone_tag


def build_manifest(
    *,
    milestone_tag: str,
    generated_at: datetime,
) -> dict[str, Any]:
    """Create a draft that cannot be mistaken for collected evidence."""
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("manifest timestamp must be timezone-aware")
    return {
        "evidence_items": [],
        "generated_at": generated_at.astimezone(UTC).isoformat().replace(
            "+00:00", "Z"
        ),
        "milestone_tag": milestone_tag,
        "status": "DRAFT-NOT-EVIDENCE",
    }


def main(
    argv: Sequence[str] | None = None,
    *,
    milestone_resolver: Any = current_milestone_tag,
    now: Any = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(description="Create an evidence manifest.")
    parser.add_argument("--output", required=True, type=Path)
    try:
        arguments = parser.parse_args(argv)
        root = Path(__file__).resolve().parents[1]
        manifest = build_manifest(
            milestone_tag=milestone_resolver(root),
            generated_at=now(),
        )
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    except (OSError, ValueError):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
