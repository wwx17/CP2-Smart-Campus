"""Unit tests for the environmental current-state handler."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from src.storage.dynamodb_state import StateStorageError, StateWriteResult
from src.storage.environmental_state import (
    StateValidationError,
    build_ordering_key,
    handle_event,
    lambda_handler,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_FIXTURES = (
    PROJECT_ROOT / "tests" / "fixtures" / "eventbridge" / "archive"
)
STATE_FIXTURES = (
    PROJECT_ROOT / "tests" / "fixtures" / "eventbridge" / "state"
)


class EnvironmentalStateTests(unittest.TestCase):
    def _fixture(
        self,
        root: Path,
        name: str,
    ) -> dict[str, object]:
        return json.loads((root / name).read_text(encoding="utf-8"))

    def test_valid_event_writes_expected_item_once_without_mutation(
        self,
    ) -> None:
        event = self._fixture(ARCHIVE_FIXTURES, "valid-environmental.json")
        original = deepcopy(event)
        writer = Mock(return_value=StateWriteResult.UPDATED)

        result = handle_event(event, writer=writer)

        self.assertEqual(result, StateWriteResult.UPDATED)
        writer.assert_called_once()
        item, ordering_key = writer.call_args.args
        detail = event["detail"]
        self.assertEqual(item["device_id"], {"S": "env-sensor-001"})
        self.assertEqual(item["event_id"], {"S": detail["event_id"]})
        self.assertEqual(item["event_time"], {"S": detail["event_time"]})
        self.assertEqual(item["source"], {"S": detail["source"]})
        self.assertEqual(item["event_type"], {"S": detail["event_type"]})
        self.assertEqual(
            item["schema_version"],
            {"S": detail["schema_version"]},
        )
        self.assertEqual(item["location_id"], {"S": "room-a101"})
        self.assertEqual(item["ordering_key"], {"S": ordering_key})
        self.assertEqual(json.loads(item["event_json"]["S"]), detail)
        self.assertEqual(event, original)

    def test_ordering_key_is_stable_utc_and_fixed_width(self) -> None:
        detail = self._fixture(
            ARCHIVE_FIXTURES,
            "valid-environmental.json",
        )["detail"]
        detail["event_time"] = "2026-07-24T00:30:00+08:00"

        first = build_ordering_key(detail)
        second = build_ordering_key(deepcopy(detail))

        self.assertEqual(first, second)
        self.assertEqual(
            first,
            (
                "2026-07-23T16:30:00.000000Z#"
                "46685257-bdd6-40fb-8667-1ad11c80317f"
            ),
        )

    def test_stale_result_is_intentional_no_op_with_concise_log(self) -> None:
        event = self._fixture(ARCHIVE_FIXTURES, "valid-environmental.json")
        writer = Mock(return_value=StateWriteResult.STALE)

        with self.assertLogs(
            "src.storage.environmental_state",
            level="INFO",
        ) as logs:
            result = handle_event(event, writer=writer)

        combined_logs = "\n".join(logs.output)
        self.assertEqual(result, StateWriteResult.STALE)
        writer.assert_called_once()
        self.assertIn("device_id=env-sensor-001", combined_logs)
        self.assertIn(event["detail"]["event_id"], combined_logs)
        self.assertNotIn(json.dumps(event["detail"]), combined_logs)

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
                with self.assertRaises(StateValidationError):
                    handle_event(
                        self._fixture(ARCHIVE_FIXTURES, fixture_name),
                        writer=writer,
                    )

        with self.assertRaises(StateValidationError):
            handle_event(
                {
                    "source": "edu.smartcampus.ingestion",
                    "detail-type": "Validated Smart Campus Event",
                    "detail": [],
                },
                writer=writer,
            )
        writer.assert_not_called()

    def test_newer_fixture_has_greater_ordering_key(self) -> None:
        older = self._fixture(
            STATE_FIXTURES,
            "environmental-older.json",
        )
        newer = self._fixture(
            STATE_FIXTURES,
            "environmental-newer.json",
        )

        self.assertLess(
            build_ordering_key(older["detail"]),
            build_ordering_key(newer["detail"]),
        )

    def test_storage_failures_remain_distinct(self) -> None:
        event = self._fixture(ARCHIVE_FIXTURES, "valid-environmental.json")

        with self.assertRaises(StateStorageError):
            handle_event(
                event,
                writer=Mock(side_effect=StateStorageError("storage")),
            )

        with self.assertRaises(StateStorageError) as raised:
            handle_event(
                event,
                writer=Mock(side_effect=RuntimeError("SDK implementation")),
            )
        self.assertNotIn("SDK implementation", str(raised.exception))

    def test_lambda_handler_keeps_two_argument_entry_point(self) -> None:
        event = self._fixture(ARCHIVE_FIXTURES, "valid-environmental.json")

        with patch(
            "src.storage.environmental_state.write_current_state",
            return_value=StateWriteResult.UPDATED,
        ) as writer:
            result = lambda_handler(event, None)

        self.assertIsNone(result)
        writer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
