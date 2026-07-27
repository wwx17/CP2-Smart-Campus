"""Immutable allowlist of environmental Athena SELECT queries."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
import re
from types import MappingProxyType

PROJECTION_START_DATE = date(2026, 1, 1)
DEFAULT_ROW_LIMIT = 100
MIN_ROW_LIMIT = 1
MAX_ROW_LIMIT = 100

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HIVE_IDENTIFIER_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,254}$")


class QueryValidationError(ValueError):
    """Raised when local query input is unsafe or unsupported."""


@dataclass(frozen=True)
class QueryDefinition:
    """One approved query template."""

    name: str
    template: str


APPROVED_QUERIES: Mapping[str, QueryDefinition] = MappingProxyType(
    {
        "count-by-date": QueryDefinition(
            name="count-by-date",
            template=(
                "SELECT event_date, COUNT(*) AS event_count\n"
                "FROM {qualified_table}\n"
                "WHERE event_date = '{event_date}'\n"
                "GROUP BY event_date\n"
                "ORDER BY event_date\n"
                "LIMIT {limit}"
            ),
        ),
        "daily-average": QueryDefinition(
            name="daily-average",
            template=(
                "SELECT event_date,\n"
                "       AVG(data.temperature.value) "
                "AS average_temperature_celsius,\n"
                "       AVG(data.humidity.value) "
                "AS average_humidity_percent\n"
                "FROM {qualified_table}\n"
                "WHERE event_date = '{event_date}'\n"
                "GROUP BY event_date\n"
                "ORDER BY event_date\n"
                "LIMIT {limit}"
            ),
        ),
        "location-summary": QueryDefinition(
            name="location-summary",
            template=(
                "SELECT event_date,\n"
                "       metadata.location_id AS location_id,\n"
                "       COUNT(*) AS reading_count,\n"
                "       AVG(data.temperature.value) "
                "AS average_temperature_celsius,\n"
                "       AVG(data.humidity.value) "
                "AS average_humidity_percent\n"
                "FROM {qualified_table}\n"
                "WHERE event_date = '{event_date}'\n"
                "GROUP BY event_date, metadata.location_id\n"
                "ORDER BY metadata.location_id\n"
                "LIMIT {limit}"
            ),
        ),
        "threshold-breaches": QueryDefinition(
            name="threshold-breaches",
            template=(
                "SELECT event_id,\n"
                "       event_time,\n"
                "       metadata.device_id AS device_id,\n"
                "       metadata.location_id AS location_id,\n"
                "       data.temperature.value AS temperature_celsius,\n"
                "       data.humidity.value AS humidity_percent\n"
                "FROM {qualified_table}\n"
                "WHERE event_date = '{event_date}'\n"
                "  AND (data.temperature.value < 19.0\n"
                "       OR data.temperature.value > 28.0\n"
                "       OR data.humidity.value < 35.0\n"
                "       OR data.humidity.value > 75.0)\n"
                "ORDER BY event_time, event_id\n"
                "LIMIT {limit}"
            ),
        ),
    }
)


def validate_event_date(value: str) -> date:
    """Accept exact ISO dates inside the projected development range."""
    if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
        raise QueryValidationError("event date must use YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise QueryValidationError("event date is not a real date") from exc
    if parsed.isoformat() != value:
        raise QueryValidationError("event date must use YYYY-MM-DD")
    if parsed < PROJECTION_START_DATE:
        raise QueryValidationError(
            "event date is before the development projection start"
        )
    return parsed


def validate_row_limit(value: int) -> int:
    """Require a strictly bounded Python integer row limit."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not MIN_ROW_LIMIT <= value <= MAX_ROW_LIMIT
    ):
        raise QueryValidationError(
            f"row limit must be {MIN_ROW_LIMIT}..{MAX_ROW_LIMIT}"
        )
    return value


def validate_hive_identifier(value: str, label: str) -> str:
    """Validate a stack-provided Hive database or table identifier."""
    if (
        not isinstance(value, str)
        or not _HIVE_IDENTIFIER_PATTERN.fullmatch(value)
    ):
        raise QueryValidationError(f"{label} output is invalid")
    return value


def render_query(
    query_name: str,
    *,
    database_name: str,
    table_name: str,
    event_date: str,
    row_limit: int,
) -> str:
    """Render exactly one allowlisted, partition-filtered SELECT."""
    try:
        definition = APPROVED_QUERIES[query_name]
    except KeyError as exc:
        raise QueryValidationError("query is not approved") from exc

    database = validate_hive_identifier(database_name, "database")
    table = validate_hive_identifier(table_name, "table")
    parsed_date = validate_event_date(event_date)
    limit = validate_row_limit(row_limit)
    qualified_table = f'"{database}"."{table}"'
    return definition.template.format(
        qualified_table=qualified_table,
        event_date=parsed_date.isoformat(),
        limit=limit,
    )
