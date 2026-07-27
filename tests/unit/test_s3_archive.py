"""Unit tests for the isolated S3 archival adapter."""

from __future__ import annotations

import json
import sys
import unittest
from unittest.mock import Mock, patch

from src.storage import s3_archive
from src.storage.s3_archive import ArchiveStorageError, write_json_object


class S3ArchiveAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        s3_archive._s3_client = None

    def tearDown(self) -> None:
        s3_archive._s3_client = None

    def test_exact_put_object_request_contains_unchanged_json(self) -> None:
        event_detail = {
            "schema_version": "1.0",
            "event_id": "46685257-bdd6-40fb-8667-1ad11c80317f",
            "event_time": "2026-07-24T08:00:00Z",
            "source": "environmental_sensor",
            "event_type": "environmental_reading",
            "data": {"humidity": {"unit": "percent", "value": 43.75}},
            "metadata": {"device_id": "env-sensor-001"},
        }
        client = Mock()
        object_key = (
            "raw/source=environmental_sensor/event_date=2026-07-24/"
            "event_id=46685257-bdd6-40fb-8667-1ad11c80317f.json"
        )

        with patch.dict(
            "os.environ",
            {"RAW_EVENTS_BUCKET": "generated-development-bucket"},
            clear=True,
        ):
            write_json_object(object_key, event_detail, client=client)

        expected_body = json.dumps(
            event_detail,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        client.put_object.assert_called_once_with(
            Bucket="generated-development-bucket",
            Key=object_key,
            Body=expected_body,
            ContentType="application/json",
            ContentEncoding="utf-8",
        )
        stored_body = client.put_object.call_args.kwargs["Body"]
        self.assertEqual(json.loads(stored_body.decode("utf-8")), event_detail)

    def test_missing_or_blank_bucket_never_calls_s3(self) -> None:
        for environment in ({}, {"RAW_EVENTS_BUCKET": "  "}):
            client = Mock()
            with self.subTest(environment=environment):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaises(ArchiveStorageError):
                        write_json_object("raw/event.json", {}, client=client)
                client.put_object.assert_not_called()

    def test_sdk_failure_is_wrapped_without_raw_detail(self) -> None:
        client = Mock()
        client.put_object.side_effect = RuntimeError("sensitive SDK detail")

        with patch.dict(
            "os.environ",
            {"RAW_EVENTS_BUCKET": "generated-development-bucket"},
            clear=True,
        ):
            with self.assertRaises(ArchiveStorageError) as raised:
                write_json_object("raw/event.json", {}, client=client)

        self.assertNotIn("sensitive SDK detail", str(raised.exception))

    def test_sdk_client_is_lazy_and_module_cached(self) -> None:
        fake_client = Mock()
        fake_boto3 = Mock()
        fake_boto3.client.return_value = fake_client

        with patch.dict(sys.modules, {"boto3": fake_boto3}):
            self.assertIsNone(s3_archive._s3_client)
            fake_boto3.client.assert_not_called()
            with patch.dict(
                "os.environ",
                {"RAW_EVENTS_BUCKET": "generated-development-bucket"},
                clear=True,
            ):
                write_json_object("raw/one.json", {})
                write_json_object("raw/two.json", {})

        fake_boto3.client.assert_called_once_with("s3")
        self.assertEqual(fake_client.put_object.call_count, 2)


if __name__ == "__main__":
    unittest.main()
