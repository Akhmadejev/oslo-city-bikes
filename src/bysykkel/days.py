"""Build the days table: what kind of day each date was, and its weather.

Public holidays are worked out in holidays.py. School holidays are decided by
the city for one school year at a time, so they cannot be worked out and are
kept in a small file, calendar/oslo_school_holidays.csv.
"""

from __future__ import annotations

import csv
from datetime import date
from importlib import resources

import duckdb

from bysykkel.db import read_sql


def school_holidays() -> list[tuple[date, date, str]]:
    """The school holidays on file as (first day, last day, name)."""
    text = (
        resources.files("bysykkel")
        .joinpath("calendar", "oslo_school_holidays.csv")
        .read_text(encoding="utf-8")
    )
    return [
        (date.fromisoformat(row["first_day"]), date.fromisoformat(row["last_day"]), row["name"])
        for row in csv.DictReader(text.splitlines())
    ]


def build_days(con: duckdb.DuckDBPyConnection) -> None:
    """Rebuild the days table. Needs the trips and holidays tables to be built first.

    The weather columns are empty if no weather has been loaded.
    """
    con.execute(read_sql("school_holidays"))
    con.executemany("INSERT INTO school_holidays VALUES (?, ?, ?)", school_holidays())
    con.execute(read_sql("weather"))
    con.execute(read_sql("station_capacity"))
    con.execute(read_sql("days"))
