"""Lazy, mockable CloudFormation and Athena SDK boundary."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re
import time
from typing import Any

DATABASE_OUTPUT = "EnvironmentalAnalyticsDatabaseName"
TABLE_OUTPUT = "EnvironmentalEventsTableName"
WORKGROUP_OUTPUT = "EnvironmentalAnalyticsWorkGroupName"
REQUIRED_OUTPUTS = frozenset(
    {DATABASE_OUTPUT, TABLE_OUTPUT, WORKGROUP_OUTPUT}
)

AVAILABLE_STACK_STATES = frozenset(
    {
        "CREATE_COMPLETE",
        "IMPORT_COMPLETE",
        "UPDATE_COMPLETE",
        "UPDATE_ROLLBACK_COMPLETE",
    }
)
PENDING_QUERY_STATES = frozenset({"QUEUED", "RUNNING"})
POLL_INTERVAL_SECONDS = 1.0
POLL_TIMEOUT_SECONDS = 60.0
_WORKGROUP_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class AnalyticsAdapterError(RuntimeError):
    """Base class for safe operator-boundary failures."""


class StackDiscoveryError(AnalyticsAdapterError):
    """Raised when an approved deployed stack cannot be discovered."""


class QueryServiceError(AnalyticsAdapterError):
    """Raised for SDK or malformed Athena responses."""


class QueryFailedError(AnalyticsAdapterError):
    """Raised when Athena reports FAILED."""


class QueryCancelledError(AnalyticsAdapterError):
    """Raised when Athena reports CANCELLED."""


class QueryTimeoutError(AnalyticsAdapterError):
    """Raised when query polling exceeds the local timeout."""


@dataclass(frozen=True)
class AnalyticsDeployment:
    """Approved names discovered from CloudFormation outputs."""

    database_name: str
    table_name: str
    workgroup_name: str


@dataclass(frozen=True)
class AthenaResults:
    """Bounded query results in Athena metadata column order."""

    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]


class AnalyticsAwsAdapter:
    """Discover one stack and run bounded Athena operations."""

    def __init__(
        self,
        *,
        profile_name: str,
        region_name: str,
        session_factory: Callable[..., Any] | None = None,
        cloudformation_client: Any | None = None,
        athena_client: Any | None = None,
    ) -> None:
        self._profile_name = profile_name
        self._region_name = region_name
        self._session_factory = session_factory
        self._session: Any | None = None
        self._cloudformation_client = cloudformation_client
        self._athena_client = athena_client

    def discover_deployment(self, stack_name: str) -> AnalyticsDeployment:
        """Resolve exactly the required names from one deployed stack."""
        try:
            response = self._cloudformation().describe_stacks(
                StackName=stack_name
            )
        except Exception as exc:
            raise StackDiscoveryError(
                "stack is unavailable in the confirmed profile and region"
            ) from exc

        if not isinstance(response, dict):
            raise StackDiscoveryError("stack response is malformed")
        stacks = response.get("Stacks")
        if not isinstance(stacks, list) or len(stacks) != 1:
            raise StackDiscoveryError("stack response is malformed")
        stack = stacks[0]
        if not isinstance(stack, dict):
            raise StackDiscoveryError("stack response is malformed")
        if stack.get("StackStatus") not in AVAILABLE_STACK_STATES:
            raise StackDiscoveryError("stack is not in an available state")

        outputs = stack.get("Outputs")
        if not isinstance(outputs, list):
            raise StackDiscoveryError("required stack outputs are missing")
        discovered: dict[str, str] = {}
        for output in outputs:
            if not isinstance(output, dict):
                raise StackDiscoveryError("stack output is malformed")
            key = output.get("OutputKey")
            value = output.get("OutputValue")
            if key in REQUIRED_OUTPUTS:
                if key in discovered:
                    raise StackDiscoveryError("stack output is duplicated")
                if not isinstance(value, str) or not value.strip():
                    raise StackDiscoveryError("stack output is malformed")
                discovered[key] = value

        if set(discovered) != REQUIRED_OUTPUTS:
            raise StackDiscoveryError("required stack outputs are missing")
        if not _WORKGROUP_PATTERN.fullmatch(discovered[WORKGROUP_OUTPUT]):
            raise StackDiscoveryError("workgroup stack output is invalid")
        return AnalyticsDeployment(
            database_name=discovered[DATABASE_OUTPUT],
            table_name=discovered[TABLE_OUTPUT],
            workgroup_name=discovered[WORKGROUP_OUTPUT],
        )

    def start_query(
        self,
        query: str,
        deployment: AnalyticsDeployment,
    ) -> str:
        """Start one query without a client-side result configuration."""
        try:
            response = self._athena().start_query_execution(
                QueryString=query,
                QueryExecutionContext={
                    "Database": deployment.database_name
                },
                WorkGroup=deployment.workgroup_name,
            )
        except Exception as exc:
            raise QueryServiceError("Athena query could not be started") from exc
        if not isinstance(response, dict):
            raise QueryServiceError("Athena start response is malformed")
        execution_id = response.get("QueryExecutionId")
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise QueryServiceError("Athena start response is malformed")
        return execution_id

    def wait_for_query(
        self,
        execution_id: str,
        *,
        timeout_seconds: float = POLL_TIMEOUT_SECONDS,
        poll_interval_seconds: float = POLL_INTERVAL_SECONDS,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Poll through queued/running states until terminal or timeout."""
        deadline = monotonic() + timeout_seconds
        while True:
            state, reason = self._query_status(execution_id)
            if state == "SUCCEEDED":
                return
            if state == "FAILED":
                raise QueryFailedError(_bounded_reason(reason, "query failed"))
            if state == "CANCELLED":
                raise QueryCancelledError(
                    _bounded_reason(reason, "query was cancelled")
                )
            if state not in PENDING_QUERY_STATES:
                raise QueryServiceError("Athena returned an unknown state")
            if monotonic() >= deadline:
                self._stop_query_best_effort(execution_id)
                raise QueryTimeoutError("Athena query polling timed out")
            sleep(poll_interval_seconds)

    def get_results(
        self,
        execution_id: str,
        *,
        row_limit: int,
    ) -> AthenaResults:
        """Retrieve one bounded page in result-metadata column order."""
        try:
            response = self._athena().get_query_results(
                QueryExecutionId=execution_id,
                MaxResults=row_limit + 1,
            )
        except Exception as exc:
            raise QueryServiceError(
                "Athena results could not be retrieved"
            ) from exc
        return _parse_results(response, row_limit)

    def _query_status(self, execution_id: str) -> tuple[str, str | None]:
        try:
            response = self._athena().get_query_execution(
                QueryExecutionId=execution_id
            )
        except Exception as exc:
            raise QueryServiceError(
                "Athena query status could not be retrieved"
            ) from exc
        try:
            status = response["QueryExecution"]["Status"]
            state = status["State"]
            reason = status.get("StateChangeReason")
        except (KeyError, TypeError) as exc:
            raise QueryServiceError(
                "Athena status response is malformed"
            ) from exc
        if not isinstance(state, str):
            raise QueryServiceError("Athena status response is malformed")
        if reason is not None and not isinstance(reason, str):
            reason = None
        return state, reason

    def _stop_query_best_effort(self, execution_id: str) -> None:
        try:
            self._athena().stop_query_execution(
                QueryExecutionId=execution_id
            )
        except Exception:
            return

    def _cloudformation(self) -> Any:
        if self._cloudformation_client is None:
            self._cloudformation_client = self._get_session().client(
                "cloudformation"
            )
        return self._cloudformation_client

    def _athena(self) -> Any:
        if self._athena_client is None:
            self._athena_client = self._get_session().client("athena")
        return self._athena_client

    def _get_session(self) -> Any:
        if self._session is None:
            factory = self._session_factory
            if factory is None:
                try:
                    import boto3

                    factory = boto3.Session
                except Exception as exc:
                    raise AnalyticsAdapterError(
                        "boto3 is unavailable; install the analytics extra"
                    ) from exc
            try:
                self._session = factory(
                    profile_name=self._profile_name,
                    region_name=self._region_name,
                )
            except Exception as exc:
                raise AnalyticsAdapterError(
                    "AWS session could not be created"
                ) from exc
        return self._session


def _parse_results(response: Any, row_limit: int) -> AthenaResults:
    try:
        result_set = response["ResultSet"]
        metadata = result_set["ResultSetMetadata"]["ColumnInfo"]
        rows = result_set["Rows"]
    except (KeyError, TypeError) as exc:
        raise QueryServiceError("Athena results response is malformed") from exc
    if not isinstance(metadata, list) or not isinstance(rows, list):
        raise QueryServiceError("Athena results response is malformed")

    columns: list[str] = []
    for column in metadata:
        if not isinstance(column, dict):
            raise QueryServiceError("Athena results response is malformed")
        name = column.get("Name")
        if not isinstance(name, str) or not name:
            raise QueryServiceError("Athena results response is malformed")
        columns.append(name)

    parsed_rows = [_parse_row(row, len(columns)) for row in rows]
    if parsed_rows and parsed_rows[0] == tuple(columns):
        parsed_rows = parsed_rows[1:]
    return AthenaResults(
        columns=tuple(columns),
        rows=tuple(parsed_rows[:row_limit]),
    )


def _parse_row(row: Any, column_count: int) -> tuple[str | None, ...]:
    if not isinstance(row, dict) or not isinstance(row.get("Data"), list):
        raise QueryServiceError("Athena results response is malformed")
    values: list[str | None] = []
    for cell in row["Data"]:
        if not isinstance(cell, dict):
            raise QueryServiceError("Athena results response is malformed")
        value = cell.get("VarCharValue")
        if value is not None and not isinstance(value, str):
            raise QueryServiceError("Athena results response is malformed")
        values.append(value)
    if len(values) > column_count:
        raise QueryServiceError("Athena results response is malformed")
    values.extend([None] * (column_count - len(values)))
    return tuple(values)


def _bounded_reason(reason: str | None, fallback: str) -> str:
    if not reason:
        return fallback
    compact = " ".join(reason.split())
    return compact[:300]
