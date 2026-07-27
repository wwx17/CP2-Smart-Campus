"""Unit tests for the environmental EventBridge archive handler."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from src.storage.environmental_archive import (
    ArchiveValidationError,
    build_object_key,
    handle_event,
    lambda_handler,
)
from src.storage.s3_archive import ArchiveStorageError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = PROJECT_ROOT / "tests" / "fixtures" / "eventbridge" / "archive"


class EnvironmentalArchiveTests(unittest.TestCase):
    def _fixture(self, name: str) -> dict[str, object]:
        return json.loads(
            (FIXTURE_ROOT / name).read_text(encoding="utf-8")
        )

    def test_valid_environmental_event_writes_once_without_mutation(
        self,
    ) -> None:
        event = self._fixture("valid-environmental.json")
        original = deepcopy(event)
        writer = Mock()

        handle_event(event, writer=writer)

        writer.assert_called_once_with(
            (
                "raw/source=environmental_sensor/"
                "event_date=2026-07-24/"
                "event_id=46685257-bdd6-40fb-8667-1ad11c80317f.json"
            ),
            event["detail"],
        )
        self.assertEqual(event, original)

    def test_object_key_is_stable_for_same_event_identity(self) -> None:
        detail = self._fixture("valid-environmental.json")["detail"]

        first = build_object_key(detail)
        second = build_object_key(deepcopy(detail))

        self.assertEqual(first, second)

    def test_object_key_partitions_offset_timestamp_by_utc_date(self) -> None:
        detail = self._fixture("valid-environmental.json")["detail"]
        detail["event_time"] = "2026-07-24T00:30:00+08:00"
        writer = Mock()

        handle_event(
            {
                "source": "edu.smartcampus.ingestion",
                "detail-type": "Validated Smart Campus Event",
                "detail": detail,
            },
            writer=writer,
        )

        self.assertIn(
            "event_date=2026-07-23",
            writer.call_args.args[0],
        )

    def test_malformed_wrong_source_and_invalid_events_never_write(
        self,
    ) -> None:
        fixture_names = (
            "wrong-detail-source.json",
            "wrong-application-source.json",
            "wrong-detail-type.json",
            "missing-detail.json",
            "invalid-environmental-detail.json",
        )
        writer = Mock()

        for fixture_name in fixture_names:
            with self.subTest(fixture_name=fixture_name):
                with self.assertRaises(ArchiveValidationError):
                    handle_event(
                        self._fixture(fixture_name),
                        writer=writer,
                    )

        with self.assertRaises(ArchiveValidationError):
            handle_event(
                {
                    "source": "edu.smartcampus.ingestion",
                    "detail-type": "Validated Smart Campus Event",
                    "detail": [],
                },
                writer=writer,
            )
        writer.assert_not_called()

    def test_storage_failures_remain_distinct_from_validation_failures(
        self,
    ) -> None:
        event = self._fixture("valid-environmental.json")

        with self.assertRaises(ArchiveStorageError):
            handle_event(
                event,
                writer=Mock(
                    side_effect=ArchiveStorageError("internal storage detail")
                ),
            )

        with self.assertRaises(ArchiveStorageError) as raised:
            handle_event(
                event,
                writer=Mock(side_effect=RuntimeError("SDK implementation")),
            )
        self.assertNotIn("SDK implementation", str(raised.exception))

    def test_lambda_handler_keeps_two_argument_entry_point(self) -> None:
        event = self._fixture("valid-environmental.json")

        with patch(
            "src.storage.environmental_archive.write_json_object"
        ) as writer:
            result = lambda_handler(event, None)

        self.assertIsNone(result)
        writer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
