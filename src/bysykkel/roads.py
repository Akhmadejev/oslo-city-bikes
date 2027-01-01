"""Driving times between the stations, and the roads a van follows between them.

Both come from OSRM, a free route planner built on OpenStreetMap, so the van
is not assumed to drive in a straight line through the river and the one-way
streets. The times are for empty roads. There is no free source for how slow
the streets of Oslo are in the rush, so that part is left as a guess in plan.py.
"""

from __future__ import annotations

import csv
import json
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

import duckdb

from bysykkel.db import read_sql
from bysykkel.fetch import USER_AGENT

OSRM_URL = "https://router.project-osrm.org"
ATTRIBUTION = "Roads: © OpenStreetMap contributors"
BLOCK = 50  # stations on each side of one request, which is what the service takes
WAYPOINTS = 80  # stops in one request for a route
PAUSE_SECONDS = 1.0  # the service asks for no more than one request a second

Station = tuple[str, float, float]  # station id, latitude, longitude
Point = tuple[float, float]  # latitude, longitude


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def _coordinates(points: list[Point]) -> str:
    """The points the way the service wants them, longitude first."""
    return ";".join(f"{longitude:.5f},{latitude:.5f}" for latitude, longitude in points)


def _answer(get_json: Callable[[str], dict], url: str) -> dict:
    answer = get_json(url)
    if answer.get("code") != "Ok":
        raise ValueError(f"the route planner answered {answer.get('code')}")
    return answer


def fetch_drive_times(
    stations: list[Station],
    raw_dir: Path,
    *,
    overwrite: bool = False,
    get_json: Callable[[str], dict] = _get_json,
    pause: Callable[[float], None] = time.sleep,
) -> Path:
    """Ask for the driving time between every two stations and return the path of the CSV file.

    The stations are asked for in blocks, since the service takes a hundred
    places at a time. A file that already has every pair is not fetched again.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / "drive_times.csv"
    if target.exists() and not overwrite:
        with target.open(encoding="utf-8") as file:
            if sum(1 for _ in file) - 1 == len(stations) ** 2:
                return target
    blocks = [stations[start : start + BLOCK] for start in range(0, len(stations), BLOCK)]
    partial = target.with_suffix(".csv.part")
    with partial.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["from_station_id", "to_station_id", "minutes", "kilometres"])
        for come_from in blocks:
            for go_to in blocks:
                points = [(lat, lon) for _, lat, lon in come_from + go_to]
                sources = ";".join(str(i) for i in range(len(come_from)))
                destinations = ";".join(str(len(come_from) + i) for i in range(len(go_to)))
                answer = _answer(
                    get_json,
                    f"{OSRM_URL}/table/v1/driving/{_coordinates(points)}"
                    f"?sources={sources}&destinations={destinations}"
                    "&annotations=duration,distance",
                )
                for a, row in enumerate(zip(answer["durations"], answer["distances"], strict=True)):
                    for b, (seconds, metres) in enumerate(zip(*row, strict=True)):
                        if seconds is not None and metres is not None:
                            writer.writerow(
                                [
                                    come_from[a][0],
                                    go_to[b][0],
                                    round(seconds / 60, 2),
                                    round(metres / 1000, 3),
                                ]
                            )
                        else:  # no road between the two, which is kept as a row without numbers
                            writer.writerow([come_from[a][0], go_to[b][0], "", ""])
                pause(PAUSE_SECONDS)
    partial.replace(target)
    return target


def load_drive_times(con: duckdb.DuckDBPyConnection, csv_path: Path) -> int:
    """Replace the table of driving times with the file and return how many pairs have a time."""
    con.execute(read_sql("drive_times"), [str(csv_path)])
    return con.execute("SELECT count(minutes) FROM drive_times").fetchone()[0]


def fetch_roads(
    stops: list[Point], *, get_json: Callable[[str], dict] = _get_json
) -> list[list[Point]]:
    """The road between each stop and the next, as a line of points.

    There is one line less than there are stops.
    """
    legs: list[list[Point]] = []
    start = 0
    while start < len(stops) - 1:
        part = stops[start : start + WAYPOINTS]
        answer = _answer(
            get_json,
            f"{OSRM_URL}/route/v1/driving/{_coordinates(part)}"
            "?overview=false&steps=true&geometries=geojson",
        )
        for leg in answer["routes"][0]["legs"]:
            line = [
                (latitude, longitude)
                for step in leg["steps"]
                for longitude, latitude in step["geometry"]["coordinates"]
            ]
            legs.append(line)
        start += len(part) - 1  # the last stop of one part is the first of the next
    return legs
