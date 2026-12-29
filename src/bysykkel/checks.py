"""Data quality checks on the raw trips.

Each check counts the rows that break one rule. A few bad rows give a warning
and are left out of the clean tables. If the share of bad rows passes the
check's limit, the check fails and the pipeline stops before a report is made
from data that cannot be trusted.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

# Oslo City Bike operates inside this box. A position outside it is a data error.
OSLO_LAT = (59.80, 60.00)
OSLO_LON = (10.60, 10.95)

KEY_COLUMNS = ["started_at", "ended_at", "duration", "start_station_id", "end_station_id"]


@dataclass(frozen=True)
class Check:
    name: str
    description: str
    condition: str  # SQL condition that is true for a bad row
    max_share: float  # highest share of bad rows that is still only a warning


@dataclass(frozen=True)
class CheckResult:
    name: str
    description: str
    bad_rows: int
    total_rows: int
    max_share: float

    @property
    def share(self) -> float:
        return self.bad_rows / self.total_rows if self.total_rows else 0.0

    @property
    def status(self) -> str:
        if self.bad_rows == 0:
            return "ok"
        return "warn" if self.share <= self.max_share else "fail"


_missing = " OR ".join(f"{col} IS NULL OR TRIM({col}) = ''" for col in KEY_COLUMNS)
_started = "TRY_CAST(started_at AS TIMESTAMPTZ)"
_ended = "TRY_CAST(ended_at AS TIMESTAMPTZ)"
_duration = "TRY_CAST(duration AS INTEGER)"

CHECKS = [
    Check(
        "missing_values",
        "A time, duration or station id is missing",
        _missing,
        max_share=0.001,
    ),
    Check(
        "unreadable_values",
        "A time or duration cannot be read as a timestamp or a whole number",
        f"(started_at IS NOT NULL AND {_started} IS NULL) "
        f"OR (ended_at IS NOT NULL AND {_ended} IS NULL) "
        f"OR (duration IS NOT NULL AND {_duration} IS NULL)",
        max_share=0.001,
    ),
    Check(
        "too_short_or_reversed",
        "The trip is shorter than one minute or ends before it starts",
        f"{_duration} < 60 OR {_ended} <= {_started}",
        max_share=0.01,
    ),
    Check(
        "duration_mismatch",
        "The stated duration differs from end minus start by more than two seconds",
        f"abs(date_diff('second', {_started}, {_ended}) - {_duration}) > 2",
        max_share=0.01,
    ),
    Check(
        "position_outside_oslo",
        "A station position lies outside Oslo",
        "NOT (TRY_CAST(start_station_latitude AS DOUBLE) "
        f"BETWEEN {OSLO_LAT[0]} AND {OSLO_LAT[1]}) "
        "OR NOT (TRY_CAST(start_station_longitude AS DOUBLE) "
        f"BETWEEN {OSLO_LON[0]} AND {OSLO_LON[1]}) "
        "OR NOT (TRY_CAST(end_station_latitude AS DOUBLE) "
        f"BETWEEN {OSLO_LAT[0]} AND {OSLO_LAT[1]}) "
        "OR NOT (TRY_CAST(end_station_longitude AS DOUBLE) "
        f"BETWEEN {OSLO_LON[0]} AND {OSLO_LON[1]})",
        max_share=0.001,
    ),
]

DUPLICATE_KEY = "started_at, ended_at, start_station_id, end_station_id"


def run_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    """Run every check on raw_trips."""
    total = con.execute("SELECT count(*) FROM raw_trips").fetchall()[0][0]
    results = []
    for check in CHECKS:
        bad = con.execute(
            f"SELECT count(*) FROM raw_trips WHERE {check.condition}"
        ).fetchall()[0][0]
        results.append(CheckResult(check.name, check.description, bad, total, check.max_share))

    distinct = con.execute(
        f"SELECT count(*) FROM (SELECT DISTINCT {DUPLICATE_KEY} FROM raw_trips)"
    ).fetchall()[0][0]
    results.append(
        CheckResult(
            "duplicate_trips",
            "The same trip appears more than once",
            total - distinct,
            total,
            max_share=0.001,
        )
    )
    return results


def has_failures(results: list[CheckResult]) -> bool:
    return any(result.status == "fail" for result in results)


def format_results(results: list[CheckResult]) -> str:
    """A plain text table for the terminal."""
    lines = [f"{'check':<24}{'status':<8}{'bad rows':>10}{'share':>10}"]
    for r in results:
        lines.append(f"{r.name:<24}{r.status:<8}{r.bad_rows:>10}{r.share:>10.3%}")
    return "\n".join(lines)
