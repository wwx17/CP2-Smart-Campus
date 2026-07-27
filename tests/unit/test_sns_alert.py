"""Unit tests for the isolated SNS alert adapter."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import Mock, patch

from src.alerting import sns_alert
from src.alerting.sns_alert import AlertPublishError, publish_alert


class SnsAlertAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        sns_alert._sns_client = None

    def tearDown(self) -> None:
        sns_alert._sns_client = None

    def test_exact_publish_request_and_message_id(self) -> None:
        client = Mock()
        client.publish.return_value = {"MessageId": "message-123"}

        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_ALERTS_TOPIC": "arn:aws:sns:test:topic"},
            clear=True,
        ):
            result = publish_alert("Subject", '{"stable":true}', client=client)

        self.assertEqual(result, "message-123")
        client.publish.assert_called_once_with(
            TopicArn="arn:aws:sns:test:topic",
            Subject="Subject",
            Message='{"stable":true}',
        )

    def test_missing_topic_never_calls_sns(self) -> None:
        for environment in ({}, {"ENVIRONMENTAL_ALERTS_TOPIC": "  "}):
            client = Mock()
            with self.subTest(environment=environment):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaises(AlertPublishError):
                        publish_alert("Subject", "Message", client=client)
                client.publish.assert_not_called()

    def test_sdk_failure_is_wrapped_without_raw_detail(self) -> None:
        client = Mock()
        client.publish.side_effect = RuntimeError("sensitive SDK detail")
        with patch.dict(
            "os.environ",
            {"ENVIRONMENTAL_ALERTS_TOPIC": "arn:aws:sns:test:topic"},
            clear=True,
        ):
            with self.assertRaises(AlertPublishError) as raised:
                publish_alert("Subject", "Message", client=client)
        self.assertNotIn("sensitive SDK detail", str(raised.exception))

    def test_malformed_responses_are_rejected(self) -> None:
        for response in (None, {}, {"MessageId": ""}, {"MessageId": 12}):
            client = Mock()
            client.publish.return_value = response
            with self.subTest(response=response):
                with patch.dict(
                    "os.environ",
                    {"ENVIRONMENTAL_ALERTS_TOPIC": "arn:aws:sns:test:topic"},
                    clear=True,
                ):
                    with self.assertRaises(AlertPublishError):
                        publish_alert("Subject", "Message", client=client)

    def test_sdk_client_is_lazy_and_module_cached(self) -> None:
        client = Mock()
        client.publish.return_value = {"MessageId": "message-123"}
        fake_boto3 = Mock()
        fake_boto3.client.return_value = client

        with patch.dict(sys.modules, {"boto3": fake_boto3}):
            self.assertIsNone(sns_alert._sns_client)
            fake_boto3.client.assert_not_called()
            with patch.dict(
                "os.environ",
                {"ENVIRONMENTAL_ALERTS_TOPIC": "arn:aws:sns:test:topic"},
                clear=True,
            ):
                publish_alert("Subject", "One")
                publish_alert("Subject", "Two")

        fake_boto3.client.assert_called_once_with("sns")
        self.assertEqual(client.publish.call_count, 2)


if __name__ == "__main__":
    unittest.main()
