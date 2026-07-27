"""Tests for local evidence-manifest provenance."""

from __future__ import annotations

from datetime import UTC, datetime
import unittest

from evaluation.evidence import build_manifest


class EvidenceManifestTests(unittest.TestCase):
    def test_draft_contains_current_tag_and_cannot_claim_evidence(self) -> None:
        manifest = build_manifest(
            milestone_tag="v0.17-deployment-readiness",
            generated_at=datetime(2026, 7, 28, tzinfo=UTC),
        )
        self.assertEqual(
            manifest,
            {
                "evidence_items": [],
                "generated_at": "2026-07-28T00:00:00Z",
                "milestone_tag": "v0.17-deployment-readiness",
                "status": "DRAFT-NOT-EVIDENCE",
            },
        )


if __name__ == "__main__":
    unittest.main()
