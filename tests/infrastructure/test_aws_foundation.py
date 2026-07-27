"""Structural tests for the resource-free AWS SAM foundation."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "template.yaml"
DEV_CONFIG_PATH = (
    PROJECT_ROOT / "infrastructure" / "environments" / "dev.example.json"
)


class AwsFoundationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cls.dev_config = json.loads(
            DEV_CONFIG_PATH.read_text(encoding="utf-8")
        )

    def test_template_declares_cloudformation_and_sam_versions(self) -> None:
        self.assertEqual(
            self.template["AWSTemplateFormatVersion"],
            "2010-09-09",
        )
        self.assertEqual(
            self.template["Transform"],
            "AWS::Serverless-2016-10-31",
        )

    def test_template_parameters_match_safe_development_config(self) -> None:
        parameters = self.template["Parameters"]

        self.assertEqual(
            set(parameters),
            {"ProjectName", "EnvironmentName"},
        )
        self.assertEqual(set(self.dev_config), set(parameters))
        self.assertEqual(self.dev_config["ProjectName"], "smart-campus")
        self.assertEqual(self.dev_config["EnvironmentName"], "dev")

    def test_resources_is_a_parsed_empty_mapping(self) -> None:
        resources = self.template.get("Resources")

        self.assertIsInstance(resources, dict)
        self.assertEqual(resources, {})

    def test_template_contains_no_resource_declarations(self) -> None:
        serialized = json.dumps(self.template)

        self.assertNotRegex(
            serialized,
            r'"Type"\s*:\s*"AWS::(?:Serverless::)?',
        )

    def test_environment_example_contains_no_credential_like_data(self) -> None:
        serialized = json.dumps(self.dev_config).lower()
        prohibited_terms = (
            "access_key",
            "secret_key",
            "session_token",
            "password",
            "private_key",
            "account_id",
            "profile",
        )

        for term in prohibited_terms:
            with self.subTest(term=term):
                self.assertNotIn(term, serialized)
        self.assertNotRegex(
            json.dumps(self.dev_config),
            r"(?:AKIA|ASIA)[A-Z0-9]{16}",
        )

    def test_sam_generated_artifacts_are_ignored(self) -> None:
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")

        self.assertRegex(gitignore, r"(?m)^\.aws-sam/$")
        self.assertRegex(gitignore, r"(?m)^samconfig\.toml$")

    def test_simulator_has_no_aws_sdk_or_network_imports(self) -> None:
        prohibited_import = re.compile(
            r"^\s*(?:from|import)\s+"
            r"(?:boto3|botocore|requests|urllib|http\.client|socket)\b",
            re.MULTILINE,
        )

        for source_file in (PROJECT_ROOT / "simulator").rglob("*.py"):
            with self.subTest(source_file=source_file):
                source = source_file.read_text(encoding="utf-8")
                self.assertIsNone(prohibited_import.search(source))

    def test_project_has_no_aws_runtime_dependency(self) -> None:
        project_metadata = (
            PROJECT_ROOT / "pyproject.toml"
        ).read_text(encoding="utf-8").lower()

        self.assertNotIn("boto3", project_metadata)
        self.assertNotIn("botocore", project_metadata)


if __name__ == "__main__":
    unittest.main()
