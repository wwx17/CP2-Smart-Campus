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
    "Resources": "f7415d38282729d496edd77b1063e83676f79d3f9101ccc9251f8512441d84c8",
    "Outputs": "5b799b098b4aca1e3b847fa92e73f268a91a2bf9db09300ff59ea905ef8d84fd",
    "Parameters": "3c2f982b0d1a488cf5847bfd92a4603543ea80df922710534fba9ea04c792bca",
    "Rules": "c37bac025933141fc5b27fe1f0419cf095ea1b2aa3f56d2678add022591db60b",
    "Conditions": "f9be7438a09321c443d3d04d88b6cab5866fbad464541ee8ba00e646bd643e25",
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

    def test_approved_resource_route_target_and_iam_boundary(self) -> None:
        resources = TEMPLATE["Resources"]
        self.assertEqual(len(resources), 24)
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
