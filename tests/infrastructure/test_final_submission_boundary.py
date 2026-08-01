"""Prove the final local submission package does not change infrastructure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = json.loads((ROOT / "template.yaml").read_text(encoding="utf-8"))
RESOURCE_DIGEST = (
    "f7415d38282729d496edd77b1063e83676f79d3f9101ccc9251f8512441d84c8"
)


class FinalSubmissionBoundaryTests(unittest.TestCase):
    def test_all_twenty_four_resources_and_iam_are_unchanged(self) -> None:
        resources = TEMPLATE["Resources"]
        canonical = json.dumps(
            resources,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        self.assertEqual(len(resources), 24)
        self.assertEqual(
            hashlib.sha256(canonical).hexdigest(),
            RESOURCE_DIGEST,
        )
        self.assertFalse(
            any(
                resource["Type"].startswith("AWS::IAM::")
                for resource in resources.values()
            )
        )

    def test_no_new_runtime_route_target_or_analytics_service_exists(
        self,
    ) -> None:
        resources = TEMPLATE["Resources"]
        self.assertEqual(
            sum(
                resource["Type"] == "AWS::Serverless::Function"
                for resource in resources.values()
            ),
            4,
        )
        self.assertEqual(
            sum(
                resource["Type"] == "AWS::Serverless::HttpApi"
                for resource in resources.values()
            ),
            1,
        )
        self.assertEqual(
            len(
                resources["EnvironmentalRoutingRule"]["Properties"][
                    "Targets"
                ]
            ),
            3,
        )


if __name__ == "__main__":
    unittest.main()
