"""Lazy, allowlisted AWS and HTTP boundary for approved verification runs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import time
from typing import Any
from urllib import error, request

from analytics.athena.aws_adapter import AnalyticsDeployment
from analytics.athena.queries import render_query

AVAILABLE_STACK_STATES = {
    "CREATE_COMPLETE",
    "UPDATE_COMPLETE",
    "UPDATE_ROLLBACK_COMPLETE",
}
REQUIRED_LOGICAL_IDS = {
    "IngestionHttpApi",
    "RawEventsBucket",
    "EnvironmentalStateTable",
    "EnvironmentalAlertFunction",
    "EnvironmentalAnalyticsDatabase",
    "EnvironmentalEventsTable",
    "EnvironmentalAnalyticsWorkGroup",
}
MAX_RESOURCE_PAGES = 5


class VerificationServiceError(RuntimeError):
    """Safe failure at the verification service boundary."""


@dataclass(frozen=True)
class DeploymentMetadata:
    """Approved stack metadata and discovered physical identifiers."""

    stack_name: str
    stack_status: str
    stack_timestamp: datetime
    quicksight_enabled: bool
    resources: dict[str, str]
    analytics: AnalyticsDeployment


@dataclass(frozen=True)
class HttpResult:
    status_code: int
    body: dict[str, Any] | None


class VerificationAwsAdapter:
    """Expose only operations required by the approved verification workflow."""

    def __init__(
        self,
        *,
        profile_name: str,
        region_name: str,
        session_factory: Any | None = None,
        clients: dict[str, Any] | None = None,
        http_open: Any = request.urlopen,
    ) -> None:
        self.profile_name = profile_name
        self.region_name = region_name
        self._session_factory = session_factory
        self._session: Any | None = None
        self._clients = dict(clients or {})
        self._http_open = http_open

    def discover(self, stack_name: str) -> DeploymentMetadata:
        try:
            response = self._client("cloudformation").describe_stacks(
                StackName=stack_name
            )
            stack = response["Stacks"][0]
            status = stack["StackStatus"]
            timestamp = stack.get("LastUpdatedTime") or stack["CreationTime"]
            parameters = {
                item["ParameterKey"]: item["ParameterValue"]
                for item in stack.get("Parameters", [])
            }
            outputs = {
                item["OutputKey"]: item["OutputValue"]
                for item in stack.get("Outputs", [])
            }
        except Exception as exc:
            raise VerificationServiceError("stack discovery failed") from exc
        if status not in AVAILABLE_STACK_STATES or not isinstance(
            timestamp, datetime
        ):
            raise VerificationServiceError("stack is not ready")
        resources = self._list_resources(stack_name)
        if not REQUIRED_LOGICAL_IDS.issubset(resources):
            raise VerificationServiceError("required stack resources are missing")
        required_outputs = {
            "EnvironmentalAnalyticsDatabaseName",
            "EnvironmentalEventsTableName",
            "EnvironmentalAnalyticsWorkGroupName",
        }
        if not required_outputs.issubset(outputs):
            raise VerificationServiceError("analytics outputs are missing")
        quicksight_enabled = parameters.get("EnableQuickSight", "false") == "true"
        quicksight_ids = {
            "EnvironmentalQuickSightDataSource",
            "EnvironmentalQuickSightDataSet",
        }
        present = quicksight_ids.intersection(resources)
        if (quicksight_enabled and present != quicksight_ids) or (
            not quicksight_enabled and present
        ):
            raise VerificationServiceError("QuickSight resource state is inconsistent")
        return DeploymentMetadata(
            stack_name=stack_name,
            stack_status=status,
            stack_timestamp=timestamp,
            quicksight_enabled=quicksight_enabled,
            resources=resources,
            analytics=AnalyticsDeployment(
                database_name=outputs[
                    "EnvironmentalAnalyticsDatabaseName"
                ],
                table_name=outputs["EnvironmentalEventsTableName"],
                workgroup_name=outputs[
                    "EnvironmentalAnalyticsWorkGroupName"
                ],
            ),
        )

    def post(self, api_id: str, body: bytes) -> HttpResult:
        url = (
            f"https://{api_id}.execute-api.{self.region_name}."
            "amazonaws.com/events"
        )
        http_request = request.Request(
            url,
            data=body,
            headers={"content-type": "application/json"},
            method="POST",
        )
        try:
            response = self._http_open(http_request, timeout=10)
            status = response.status
            payload = response.read()
        except error.HTTPError as exc:
            status = exc.code
            payload = exc.read()
        except Exception as exc:
            raise VerificationServiceError("API request failed") from exc
        try:
            parsed = json.loads(payload.decode("utf-8")) if payload else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed = None
        return HttpResult(status_code=status, body=parsed)

    def read_object(self, bucket: str, key: str) -> dict[str, Any] | None:
        try:
            response = self._client("s3").get_object(Bucket=bucket, Key=key)
            return json.loads(response["Body"].read().decode("utf-8"))
        except Exception as exc:
            if _error_code(exc) in {"NoSuchKey", "404"}:
                return None
            raise VerificationServiceError("S3 verification failed") from exc

    def read_state(
        self,
        table: str,
        device_id: str,
    ) -> dict[str, Any] | None:
        try:
            response = self._client("dynamodb").get_item(
                TableName=table,
                Key={"device_id": {"S": device_id}},
                ConsistentRead=True,
            )
        except Exception as exc:
            raise VerificationServiceError("DynamoDB verification failed") from exc
        item = response.get("Item")
        return item if isinstance(item, dict) else None

    def alert_was_published(
        self,
        function_name: str,
        event_id: str,
    ) -> bool:
        try:
            response = self._client("logs").filter_log_events(
                logGroupName=f"/aws/lambda/{function_name}",
                filterPattern=f'"environmental_alert_published" "{event_id}"',
                limit=1,
            )
        except Exception as exc:
            if _error_code(exc) == "ResourceNotFoundException":
                return False
            raise VerificationServiceError("alert log verification failed") from exc
        return bool(response.get("events"))

    def count_by_date(
        self,
        deployment: AnalyticsDeployment,
        event_date: str,
        *,
        timeout_seconds: float,
        poll_interval_seconds: float,
    ) -> int:
        query_text = render_query(
            "count-by-date",
            database_name=deployment.database_name,
            table_name=deployment.table_name,
            event_date=event_date,
            row_limit=1,
        )
        athena = self._client("athena")
        try:
            response = athena.start_query_execution(
                QueryString=query_text,
                QueryExecutionContext={"Database": deployment.database_name},
                WorkGroup=deployment.workgroup_name,
            )
            execution_id = response["QueryExecutionId"]
            deadline = time.monotonic() + timeout_seconds
            while True:
                status = athena.get_query_execution(
                    QueryExecutionId=execution_id
                )["QueryExecution"]["Status"]["State"]
                if status == "SUCCEEDED":
                    break
                if status in {"FAILED", "CANCELLED"}:
                    raise VerificationServiceError("Athena query did not succeed")
                if time.monotonic() >= deadline:
                    athena.stop_query_execution(QueryExecutionId=execution_id)
                    raise VerificationServiceError("Athena query timed out")
                time.sleep(poll_interval_seconds)
            result = athena.get_query_results(
                QueryExecutionId=execution_id,
                MaxResults=2,
            )
            rows = result["ResultSet"]["Rows"]
            if len(rows) < 2:
                return 0
            return int(rows[1]["Data"][1]["VarCharValue"])
        except VerificationServiceError:
            raise
        except Exception as exc:
            raise VerificationServiceError("Athena verification failed") from exc

    def _list_resources(self, stack_name: str) -> dict[str, str]:
        resources: dict[str, str] = {}
        token: str | None = None
        for _ in range(MAX_RESOURCE_PAGES):
            kwargs = {"StackName": stack_name}
            if token is not None:
                kwargs["NextToken"] = token
            try:
                response = self._client(
                    "cloudformation"
                ).list_stack_resources(**kwargs)
                summaries = response["StackResourceSummaries"]
            except Exception as exc:
                raise VerificationServiceError(
                    "stack resource discovery failed"
                ) from exc
            for summary in summaries:
                if summary.get("ResourceStatus", "").endswith("_COMPLETE"):
                    physical_id = summary.get("PhysicalResourceId")
                    if isinstance(physical_id, str) and physical_id:
                        resources[summary["LogicalResourceId"]] = physical_id
            token = response.get("NextToken")
            if token is None:
                return resources
        raise VerificationServiceError("stack resource pagination exceeded")

    def _client(self, service: str) -> Any:
        if service not in self._clients:
            if self._session is None:
                factory = self._session_factory
                if factory is None:
                    try:
                        import boto3

                        factory = boto3.Session
                    except Exception as exc:
                        raise VerificationServiceError(
                            "install the verification dependency"
                        ) from exc
                try:
                    self._session = factory(
                        profile_name=self.profile_name,
                        region_name=self.region_name,
                    )
                except Exception as exc:
                    raise VerificationServiceError(
                        "AWS session creation failed"
                    ) from exc
            self._clients[service] = self._session.client(service)
        return self._clients[service]


def _error_code(exc: Exception) -> str | None:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error_data = response.get("Error")
        if isinstance(error_data, dict):
            code = error_data.get("Code")
            return code if isinstance(code, str) else None
    return None
