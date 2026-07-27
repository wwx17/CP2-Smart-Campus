"""Tests for offline cost calculation with external prices."""

from __future__ import annotations

from datetime import UTC, datetime
import unittest

from evaluation.cost import REQUIRED_SERVICES, calculate_cost_report

TAG = "v0.17-deployment-readiness"


def inputs() -> tuple[dict[str, object], dict[str, object]]:
    dimensions = {
        "api_gateway": {"requests": 1},
        "lambda": {"requests": 1, "gb_seconds": 1},
        "eventbridge": {"custom_events": 1},
        "s3": {
            "put_requests": 1,
            "get_requests": 1,
            "storage_gb_month": 1,
        },
        "dynamodb": {
            "write_request_units": 1,
            "read_request_units": 1,
        },
        "sns": {"publishes": 1},
        "glue": {"catalog_object_months": 1},
        "athena": {"tb_scanned": 1},
        "cloudwatch": {
            "log_ingestion_gb": 1,
            "log_storage_gb_month": 1,
        },
        "quicksight": {"author_months": 1},
    }
    scenarios = {
        "scenarios": {
            name: {
                **dimensions,
                "quicksight_enabled": name == "high",
            }
            for name in ("low", "medium", "high")
        }
    }
    pricing = {
        "metadata": {
            "pricing_date": "2026-07-28",
            "region": "ap-southeast-1",
            "currency": "USD",
            "source_references": {"aws": "https://aws.amazon.com/pricing/"},
        },
        "rates": {
            service: {dimension: 1 for dimension in dimensions[service]}
            for service in (*REQUIRED_SERVICES, "quicksight")
        },
    }
    return scenarios, pricing


class CostEvaluationTests(unittest.TestCase):
    def test_report_contains_tag_metadata_and_conditional_quicksight(self) -> None:
        scenarios, pricing = inputs()
        report = calculate_cost_report(
            scenarios,
            pricing,
            milestone_tag=TAG,
            generated_at=datetime(2026, 7, 28, tzinfo=UTC),
        )
        self.assertEqual(report["milestone_tag"], TAG)
        self.assertEqual(report["pricing_date"], "2026-07-28")
        self.assertEqual(report["region"], "ap-southeast-1")
        self.assertEqual(
            report["scenarios"]["low"]["services"]["quicksight"][
                "monthly_cost"
            ],
            "0.000000",
        )
        self.assertEqual(
            report["scenarios"]["high"]["services"]["quicksight"][
                "monthly_cost"
            ],
            "1.000000",
        )

    def test_missing_or_non_numeric_external_price_is_rejected(self) -> None:
        scenarios, pricing = inputs()
        pricing["rates"]["api_gateway"]["requests"] = None
        with self.assertRaises(ValueError):
            calculate_cost_report(
                scenarios,
                pricing,
                milestone_tag=TAG,
                generated_at=datetime.now(UTC),
            )


if __name__ == "__main__":
    unittest.main()
