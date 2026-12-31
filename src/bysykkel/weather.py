"""Hourly weather for Oslo from Open-Meteo's historical archive.

The trip files say nothing about the weather, but rain and temperature decide a
lot of how many people cycle. The archive is a weather model fitted to
observations, so it is a good picture of the day and not the reading of one
rain gauge. It is free to use with attribution (CC BY 4.0) and needs no key.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path

import duckdb

from bysykkel.db import read_sql
from bysykkel.fetch import _download

BASE_URL = "https://archive-api.open-meteo.com/v1/archive"
OSLO_LATITUDE, OSLO_LONGITUDE = 59.9139, 10.7522
EXPECTED_UNITS = {"temperature_2m": "°C", "precipitation": "mm"}


def url_for(first_day: date, last_day: date) -> str:
    """The request for every hour from first_day to last_day, both included.

    No time zone is asked for, so the times come back in UTC. They are turned
    into Oslo time when they are loaded, the same way as the trips.
    """
    return (
        f"{BASE_URL}?latitude={OSLO_LATITUDE}&longitude={OSLO_LONGITUDE}"
        f"&start_date={first_day.isoformat()}&end_date={last_day.isoformat()}"
        "&hourly=temperature_2m,precipitation"
    )


def fetch_weather(
    first_day: date,
    last_day: date,
    raw_dir: Path,
    *,
    overwrite: bool = False,
    download: Callable[[str, Path], None] = _download,
) -> Path:
    """Download the weather for the period and return the path of the JSON file."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"weather_{first_day.isoformat()}_{last_day.isoformat()}.json"
    if target.exists() and not overwrite:
        return target
    partial = target.with_suffix(".json.part")
    download(url_for(first_day, last_day), partial)
    partial.replace(target)
    return target


def read_hours(json_path: Path) -> list[tuple[str, float | None, float | None]]:
    """The rows of a weather file as (time in UTC, temperature, precipitation).

    Raises ValueError if the file does not have the shape or the units this
    code was written for, so a change at the provider is noticed and not loaded.
    """
    document = json.loads(json_path.read_text(encoding="utf-8"))
    try:
        units, hourly = document["hourly_units"], document["hourly"]
        times = hourly["time"]
        temperatures, precipitation = hourly["temperature_2m"], hourly["precipitation"]
    except (KeyError, TypeError) as error:
        raise ValueError(f"{json_path.name} is not an hourly weather file") from error
    for name, unit in EXPECTED_UNITS.items():
        if units.get(name) != unit:
            raise ValueError(f"{name} is given in {units.get(name)!r}, expected {unit!r}")
    if not len(times) == len(temperatures) == len(precipitation):
        raise ValueError(f"{json_path.name} has columns of different length")
    return list(zip(times, temperatures, precipitation, strict=True))


def load_weather(con: duckdb.DuckDBPyConnection, json_path: Path) -> int:
    """Replace the weather table with the hours in the file and return how many there are."""
    hours = read_hours(json_path)
    con.execute(read_sql("weather"))
    con.execute("BEGIN")
    try:
        con.execute("DELETE FROM weather")
        con.executemany(
            """
            INSERT INTO weather
            SELECT timezone('Europe/Oslo', CAST(? AS TIMESTAMP) AT TIME ZONE 'UTC'), ?, ?
            """,
            hours,
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return len(hours)
