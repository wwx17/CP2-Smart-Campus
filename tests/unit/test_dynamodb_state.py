"""Unit tests for the isolated DynamoDB current-state adapter."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import Mock, patch

from src.storage import dynamodb_state
from src.storage.dynamodb_state import (
    CONDITION_EXPRESSION,
    StateStorageError,
    StateWriteResult,
    write_current_state,
)


class ConditionalCheckFailed(Exception):
    """Test double for DynamoDB conditional rejection."""

    response = {
        "Error": {
            "Code": "ConditionalCheckFailedException",
            "Message": "conditional request failed",
        }
    }


class StatefulDynamoClient:
    """Minimal conditional-write fake for the exact project contract."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, dict[str, str]]] = {}
        self.call_count = 0

    def put_item(self, **request: object) -> None:
        self.call_count += 1
        item = request["Item"]
        device_id = item["device_id"]["S"]
        incoming = item["ordering_key"]["S"]
        stored = self.items.get(device_id)
        if stored is not None and stored["ordering_key"]["S"] >= incoming:
            raise ConditionalCheckFailed()
        self.items[device_id] = item


class DynamoDBStateAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        dynamodb_state._dynamodb_client = None

    def tearDown(self) -> None:
        dynamodb_state._dynamodb_client = None

    def _item(self, ordering_key: str) -> dict[str, dict[str, str]]:
        return {
            "device_id": {"S": "env-sensor-001"},
            "ordering_key": {"S": ordering_key},
            "event_id": {"S": "11111111-1111-4111-8111-111111111111"},
            "event_time": {"S": "2026-07-24T08:00:00Z"},
            "source": {"S": "environmental_sensor"},
            "event_type": {"S": "environmental_reading"},
            "schema_version": {"S": "1.0"},
            "location_id": {"S": "room-a101"},
            "event_json": {"S": "{}"},
        }

    def test_exact_conditional_put_item_request(self) -> None:
        ordering_key = (
            "2026-07-24T08:00:00.000000Z#"
            "11111111-1111-4111-8111-111111111111"
        )
        item = self._item(ordering_key)
        client = Mock()

        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_STATE_TABLE": "generated-state-table"},
            clear=True,
        ):
            result = write_current_state(
                item,
                ordering_key,
                client=client,
            )

        self.assertEqual(result, StateWriteResult.UPDATED)
        client.put_item.assert_called_once_with(
            TableName="generated-state-table",
            Item=item,
            ConditionExpression=CONDITION_EXPRESSION,
            ExpressionAttributeNames={
                "#device_id": "device_id",
                "#ordering_key": "ordering_key",
            },
            ExpressionAttributeValues={
                ":incoming_ordering_key": {"S": ordering_key}
            },
        )

    def test_conditional_rejection_returns_stale(self) -> None:
        client = Mock()
        client.put_item.side_effect = ConditionalCheckFailed()

        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_STATE_TABLE": "generated-state-table"},
            clear=True,
        ):
            result = write_current_state(
                self._item("order"),
                "order",
                client=client,
            )

        self.assertEqual(result, StateWriteResult.STALE)
        client.put_item.assert_called_once()

    def test_nonconditional_sdk_failure_is_wrapped(self) -> None:
        client = Mock()
        client.put_item.side_effect = RuntimeError("sensitive SDK detail")

        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_STATE_TABLE": "generated-state-table"},
            clear=True,
        ):
            with self.assertRaises(StateStorageError) as raised:
                write_current_state(
                    self._item("order"),
                    "order",
                    client=client,
                )

        self.assertNotIn("sensitive SDK detail", str(raised.exception))

    def test_missing_or_blank_table_never_calls_dynamodb(self) -> None:
        for environment in ({}, {"ENVIRONMENTAL_STATE_TABLE": "  "}):
            client = Mock()
            with self.subTest(environment=environment):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaises(StateStorageError):
                        write_current_state(
                            self._item("order"),
                            "order",
                            client=client,
                        )
                client.put_item.assert_not_called()

    def test_sdk_client_is_lazy_and_module_cached(self) -> None:
        fake_client = Mock()
        fake_boto3 = Mock()
        fake_boto3.client.return_value = fake_client

        with patch.dict(sys.modules, {"boto3": fake_boto3}):
            self.assertIsNone(dynamodb_state._dynamodb_client)
            fake_boto3.client.assert_not_called()
            with patch.dict(
                "os.environ",
                {"ENVIRONMENTAL_STATE_TABLE": "generated-state-table"},
                clear=True,
            ):
                write_current_state(self._item("one"), "one")
                write_current_state(self._item("two"), "two")

        fake_boto3.client.assert_called_once_with("dynamodb")
        self.assertEqual(fake_client.put_item.call_count, 2)

    def test_newer_replaces_older_and_stale_is_no_op(self) -> None:
        client = StatefulDynamoClient()
        older = "2026-07-24T08:00:00.000000Z#11111111"
        newer = "2026-07-24T08:05:00.000000Z#22222222"

        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_STATE_TABLE": "generated-state-table"},
            clear=True,
        ):
            self.assertEqual(
                write_current_state(
                    self._item(older),
                    older,
                    client=client,
                ),
                StateWriteResult.UPDATED,
            )
            newer_item = self._item(newer)
            self.assertEqual(
                write_current_state(newer_item, newer, client=client),
                StateWriteResult.UPDATED,
            )
            self.assertEqual(
                write_current_state(
                    self._item(older),
                    older,
                    client=client,
                ),
                StateWriteResult.STALE,
            )
            self.assertEqual(
                write_current_state(newer_item, newer, client=client),
                StateWriteResult.STALE,
            )

        self.assertEqual(client.call_count, 4)
        self.assertEqual(
            client.items["env-sensor-001"]["ordering_key"]["S"],
            newer,
        )


if __name__ == "__main__":
    unittest.main()
