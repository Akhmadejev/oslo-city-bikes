"""How many bikes each station has room for, from the operator's live feed.

The trip files do not say how big a station is, so on their own they cannot
tell a small station that empties from a big one that hardly notices. The live
feed gives the capacity as it is today, which is not a history, so a station
that was rebuilt during the season is listed with its new size.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import duckdb

from bysykkel.db import read_sql
from bysykkel.fetch import _download

STATIONS_URL = "https://gbfs.urbansharing.com/oslobysykkel.no/station_information.json"
# The operator asks every client to say who it is, as "name-application".
CLIENT_IDENTIFIER = "akhmadejev-bysykkel"


def _download_with_identifier(url: str, target: Path) -> None:
    _download(url, target, headers={"Client-Identifier": CLIENT_IDENTIFIER})


def fetch_capacity(
    raw_dir: Path,
    *,
    overwrite: bool = False,
    download: Callable[[str, Path], None] = _download_with_identifier,
) -> Path:
    """Download the station list and return the path of the JSON file."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / "station_information.json"
    if target.exists() and not overwrite:
        return target
    partial = target.with_suffix(".json.part")
    download(STATIONS_URL, partial)
    partial.replace(target)
    return target


def read_stations(json_path: Path) -> list[tuple[str, str, int]]:
    """The stations in the file as (station id, name, capacity).

    A station without a capacity is left out. Raises ValueError if the file is
    not a station list.
    """
    document = json.loads(json_path.read_text(encoding="utf-8"))
    try:
        stations = document["data"]["stations"]
        return [
            (str(station["station_id"]), station["name"], int(station["capacity"]))
            for station in stations
            if station.get("capacity") is not None
        ]
    except (KeyError, TypeError) as error:
        raise ValueError(f"{json_path.name} is not a station list") from error


def load_capacity(con: duckdb.DuckDBPyConnection, json_path: Path) -> int:
    """Replace the capacity table with the stations in the file and return how many there are."""
    stations = read_stations(json_path)
    con.execute(read_sql("station_capacity"))
    con.execute("BEGIN")
    try:
        con.execute("DELETE FROM station_capacity")
        con.executemany("INSERT INTO station_capacity VALUES (?, ?, ?)", stations)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return len(stations)
