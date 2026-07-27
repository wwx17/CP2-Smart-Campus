"""Lock infrastructure while adding local deployment operator tooling."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = json.loads(
    (PROJECT_ROOT / "template.yaml").read_text(encoding="utf-8")
)
EXPECTED_DIGESTS = {
    "Resources": "36f8783c498bcbcfa83e3fd73f945b442a9777f25aab3eb4ab038ac6280c7fc9",
    "Outputs": "5b799b098b4aca1e3b847fa92e73f268a91a2bf9db09300ff59ea905ef8d84fd",
    "Parameters": "04683b21cf561c39d0485cc625a8c46ce96b49cce9488ad0861396f760ae279a",
    "Rules": "c37bac025933141fc5b27fe1f0419cf095ea1b2aa3f56d2678add022591db60b",
    "Conditions": "8db80cb30f56b4fe059e44ed3896e65ffc1129afe1554550ce1a2bf27d9d4f22",
}


class DeploymentVerificationBoundaryTests(unittest.TestCase):
    def test_complete_infrastructure_contract_is_unchanged(self) -> None:
        for section, expected in EXPECTED_DIGESTS.items():
            canonical = json.dumps(
                TEMPLATE[section],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            with self.subTest(section=section):
                self.assertEqual(
                    hashlib.sha256(canonical).hexdigest(),
                    expected,
                )

    def test_no_new_resource_route_target_or_iam_policy_exists(self) -> None:
        resources = TEMPLATE["Resources"]
        self.assertEqual(len(resources), 23)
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
        self.assertFalse(
            any(
                resource["Type"].startswith("AWS::IAM::")
                for resource in resources.values()
            )
        )


if __name__ == "__main__":
    unittest.main()
