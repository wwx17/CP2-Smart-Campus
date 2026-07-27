"""Tests for offline measured-performance summarisation."""

from __future__ import annotations

from datetime import UTC, datetime
import unittest

from evaluation.performance import METRICS, percentile, summarise_reports

TAG = "v0.17-deployment-readiness"


class PerformanceEvaluationTests(unittest.TestCase):
    def test_linear_percentile_and_complete_statistics(self) -> None:
        self.assertEqual(percentile([10, 20, 30, 40, 50], 95), 48.0)
        reports = []
        for index in range(5):
            reports.append(
                {
                    "milestone_tag": TAG,
                    "run_id": f"verify-{index:016x}",
                    "metrics": {
                        metric: float((index + 1) * 10)
                        for metric in METRICS
                    },
                }
            )
        summary = summarise_reports(
            reports,
            milestone_tag=TAG,
            generated_at=datetime(2026, 7, 28, tzinfo=UTC),
        )
        self.assertEqual(summary["milestone_tag"], TAG)
        self.assertEqual(summary["report_type"], "measured_performance")
        for metric in METRICS:
            values = summary["statistics"][metric]
            self.assertEqual(values["count"], 5)
            self.assertEqual(values["minimum"], 10.0)
            self.assertEqual(values["median"], 30.0)
            self.assertEqual(values["maximum"], 50.0)
            self.assertEqual(values["p95"], 48.0)
            self.assertEqual(values["classification"], "measured")

    def test_mismatched_tag_or_invalid_metric_is_rejected(self) -> None:
        valid_metrics = {metric: 1.0 for metric in METRICS}
        with self.assertRaises(ValueError):
            summarise_reports(
                [
                    {
                        "milestone_tag": "other",
                        "run_id": "verify-0000000000000000",
                        "metrics": valid_metrics,
                    }
                ],
                milestone_tag=TAG,
                generated_at=datetime.now(UTC),
            )
        invalid = dict(valid_metrics)
        invalid["api_normal_latency_ms"] = -1
        with self.assertRaises(ValueError):
            summarise_reports(
                [
                    {
                        "milestone_tag": TAG,
                        "run_id": "verify-0000000000000000",
                        "metrics": invalid,
                    }
                ],
                milestone_tag=TAG,
                generated_at=datetime.now(UTC),
            )


if __name__ == "__main__":
    unittest.main()
