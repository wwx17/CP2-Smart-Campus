"""Tests for the immutable environmental Athena query allowlist."""

from __future__ import annotations

from datetime import date
import unittest

from analytics.athena.queries import (
    APPROVED_QUERIES,
    QueryDefinition,
    QueryValidationError,
    render_query,
    validate_event_date,
    validate_hive_identifier,
    validate_row_limit,
)


class AthenaQueryTests(unittest.TestCase):
    def test_approved_query_mapping_is_immutable_and_exact(self) -> None:
        self.assertEqual(
            tuple(APPROVED_QUERIES),
            (
                "count-by-date",
                "daily-average",
                "location-summary",
                "threshold-breaches",
            ),
        )
        with self.assertRaises(TypeError):
            APPROVED_QUERIES["arbitrary"] = QueryDefinition(  # type: ignore[index]
                "arbitrary",
                "SELECT 1",
            )

    def test_every_approved_query_is_filtered_bounded_select(self) -> None:
        for name in APPROVED_QUERIES:
            with self.subTest(name=name):
                query = render_query(
                    name,
                    database_name="smart_campus_dev_analytics",
                    table_name="environmental_events",
                    event_date="2026-07-24",
                    row_limit=25,
                )
                self.assertTrue(query.startswith("SELECT "))
                self.assertEqual(query.upper().count("SELECT "), 1)
                self.assertIn(
                    "WHERE event_date = '2026-07-24'",
                    query,
                )
                self.assertTrue(query.endswith("LIMIT 25"))
                self.assertIn(
                    '"smart_campus_dev_analytics"."environmental_events"',
                    query,
                )
                for forbidden in (
                    ";",
                    " INSERT ",
                    " UPDATE ",
                    " DELETE ",
                    " CREATE ",
                    " DROP ",
                    " ALTER ",
                ):
                    self.assertNotIn(forbidden, f" {query.upper()} ")

    def test_arbitrary_query_name_is_rejected(self) -> None:
        with self.assertRaises(QueryValidationError):
            render_query(
                "SELECT * FROM secrets",
                database_name="smart_campus_dev_analytics",
                table_name="environmental_events",
                event_date="2026-07-24",
                row_limit=10,
            )

    def test_event_date_validation_is_exact_and_projected(self) -> None:
        self.assertEqual(
            validate_event_date("2026-01-01"),
            date(2026, 1, 1),
        )
        for invalid in (
            "2025-12-31",
            "2026-7-24",
            "2026-02-30",
            "2026-07-24' OR '1'='1",
            "",
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(QueryValidationError):
                    validate_event_date(invalid)

    def test_row_limit_accepts_only_bounded_python_integers(self) -> None:
        self.assertEqual(validate_row_limit(1), 1)
        self.assertEqual(validate_row_limit(100), 100)
        for invalid in (True, False, 0, 101, -1, 1.0, "10"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(QueryValidationError):
                    validate_row_limit(invalid)  # type: ignore[arg-type]

    def test_stack_identifiers_must_be_safe_hive_names(self) -> None:
        self.assertEqual(
            validate_hive_identifier(
                "smart_campus_dev_analytics",
                "database",
            ),
            "smart_campus_dev_analytics",
        )
        for invalid in (
            "SmartCampus",
            "smart-campus",
            "1database",
            'database"."other',
            "database;DROP",
            "",
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(QueryValidationError):
                    validate_hive_identifier(invalid, "database")


if __name__ == "__main__":
    unittest.main()
