"""Load trip files into the raw table and rebuild the clean tables."""

from __future__ import annotations

from pathlib import Path

import duckdb

from bysykkel.days import build_days
from bysykkel.db import read_sql
from bysykkel.holidays import public_holidays

RAW_COLUMNS = [
    "started_at",
    "ended_at",
    "duration",
    "start_station_id",
    "start_station_name",
    "start_station_description",
    "start_station_latitude",
    "start_station_longitude",
    "end_station_id",
    "end_station_name",
    "end_station_description",
    "end_station_latitude",
    "end_station_longitude",
]


def load_month(con: duckdb.DuckDBPyConnection, csv_path: Path, month: str) -> int:
    """Load one monthly file into raw_trips and return the number of rows loaded.

    Loading the same month again replaces its rows instead of adding them twice,
    so the pipeline can be rerun after a failure or a corrected file.
    """
    columns = ", ".join(RAW_COLUMNS)
    con.execute("BEGIN")
    try:
        con.execute("DELETE FROM raw_trips WHERE source_month = ?", [month])
        con.execute(
            f"""
            INSERT INTO raw_trips ({columns}, source_month)
            SELECT {columns}, ?
            FROM read_csv(?, header = true, all_varchar = true)
            """,
            [month, str(csv_path)],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return con.execute(
        "SELECT count(*) FROM raw_trips WHERE source_month = ?", [month]
    ).fetchall()[0][0]


def build_holidays(con: duckdb.DuckDBPyConnection) -> None:
    """Rebuild the holidays table for every year the raw data touches."""
    first, last = con.execute(
        """
        SELECT min(year(started)), max(year(started))
        FROM (SELECT TRY_CAST(started_at AS TIMESTAMPTZ) AS started FROM raw_trips)
        """
    ).fetchall()[0]
    con.execute(read_sql("holidays"))
    if first is None:
        return
    # One year extra at the end: a trip late on 31 December UTC is on 1 January in Oslo.
    rows = [
        (day, name)
        for year in range(first, last + 2)
        for day, name in public_holidays(year).items()
    ]
    con.executemany("INSERT INTO holidays VALUES (?, ?)", rows)


def build_models(con: duckdb.DuckDBPyConnection) -> None:
    """Rebuild the clean tables from the raw table."""
    build_holidays(con)
    con.execute(read_sql("trips"))
    con.execute(read_sql("stations"))
    build_days(con)
