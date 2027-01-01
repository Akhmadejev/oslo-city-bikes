"""Command line entry point.

python -m bysykkel run --from 2026-04 --to 2026-11
python -m bysykkel station "Fagerheimgata"
python -m bysykkel plan
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

from bysykkel.basemap import fetch_basemap
from bysykkel.capacity import fetch_capacity, load_capacity
from bysykkel.checks import format_results, has_failures, run_checks
from bysykkel.days import build_days
from bysykkel.db import connect, open_read_only
from bysykkel.fetch import NotPublished, fetch_month, month_range
from bysykkel.load import build_models, load_month
from bysykkel.plan import Van
from bysykkel.plan_report import make_plan, write_plan
from bysykkel.report import station_card, write_report
from bysykkel.roads import fetch_drive_times, fetch_roads, load_drive_times
from bysykkel.routes import TRIES
from bysykkel.weather import fetch_weather, load_weather

# How far the map reaches beyond the outermost stations, in degrees.
MAP_MARGIN_LATITUDE, MAP_MARGIN_LONGITUDE = 0.004, 0.008


def fetch_extras(con: duckdb.DuckDBPyConnection, data_dir: Path) -> None:
    """Fetch the weather, the station capacities, the driving times and the map of Oslo.

    None of them is needed for the report to be right, so if one cannot be
    fetched the run says so and carries on without it.
    """
    first_day, last_day = con.execute(
        "SELECT min(trip_date), max(trip_date) FROM trips"
    ).fetchall()[0]
    try:
        hours = load_weather(con, fetch_weather(first_day, last_day, data_dir / "raw"))
        print(f"weather: loaded {hours:,} hours")
    except (OSError, ValueError, NotPublished) as error:
        print(f"weather: not available ({error})")
    try:
        stations = load_capacity(con, fetch_capacity(data_dir / "raw"))
        print(f"station capacity: loaded {stations} stations")
    except (OSError, ValueError, NotPublished) as error:
        print(f"station capacity: not available ({error})")
    stations = con.execute(
        "SELECT station_id, latitude, longitude FROM stations ORDER BY station_id"
    ).fetchall()
    try:
        pairs = load_drive_times(con, fetch_drive_times(stations, data_dir / "raw"))
        print(f"driving times: loaded {pairs:,} pairs of stations")
    except (OSError, ValueError, KeyError, NotPublished) as error:
        print(f"driving times: not available ({error})")
    south, west, north, east = con.execute(
        "SELECT min(latitude), min(longitude), max(latitude), max(longitude) FROM stations"
    ).fetchall()[0]
    try:
        fetch_basemap(
            south - MAP_MARGIN_LATITUDE,
            west - MAP_MARGIN_LONGITUDE,
            north + MAP_MARGIN_LATITUDE,
            east + MAP_MARGIN_LONGITUDE,
            data_dir / "basemap",
        )
        print("map of Oslo: ready")
    except (OSError, ValueError, NotPublished) as error:
        print(f"map of Oslo: not available ({error})")
    # The days table is built again so that it gets the weather.
    build_days(con)


def run(first: str, last: str, data_dir: Path, report_dir: Path) -> int:
    """Run the whole pipeline. Returns 0 on success and 1 if a data check fails."""
    con = connect(data_dir / "bysykkel.duckdb")
    loaded = 0
    for month in month_range(first, last):
        try:
            csv_path = fetch_month(month, data_dir / "raw")
        except NotPublished:
            print(f"{month}: no file published, skipped")
            continue
        rows = load_month(con, csv_path, month)
        loaded += rows
        print(f"{month}: loaded {rows:,} rows")
    if loaded == 0:
        print("No trips were loaded. No report was written.")
        return 1

    results = run_checks(con)
    print(format_results(results))
    if has_failures(results):
        print("A data check failed. No report was written.")
        return 1

    build_models(con)
    fetch_extras(con, data_dir)
    report_path = write_report(con, results, report_dir, data_dir / "basemap")
    print(f"Report written to {report_path}")
    return 0


def show_station(name: str, data_dir: Path) -> int:
    """Print what a working day looks like at one station."""
    db_path = data_dir / "bysykkel.duckdb"
    if not db_path.exists():
        print(f"No database at {db_path}. Run the pipeline first.")
        return 1
    con = open_read_only(db_path)
    print(station_card(con, name))
    return 0


def plan_the_van(
    data_dir: Path,
    report_dir: Path,
    start: str,
    van: Van,
    tries: int,
    seed: int,
    film_seconds: float,
    runs: int,
) -> int:
    """Find a route for the van and write the plan."""
    db_path = data_dir / "bysykkel.duckdb"
    if not db_path.exists():
        print(f"No database at {db_path}. Run the pipeline first.")
        return 1
    con = open_read_only(db_path)
    try:
        made = make_plan(con, start, van, tries, seed, runs)
    except ValueError as error:
        print(f"No plan was made: {error}")
        return 1
    try:
        made.film.roads = [
            fetch_roads([(latitude, longitude) for _, latitude, longitude in route])
            for route in made.film.routes
        ]
    except (OSError, ValueError, KeyError) as error:
        print(f"The roads could not be fetched, so the van is drawn in straight lines ({error})")
    path = write_plan(made, report_dir, data_dir / "basemap", film_seconds)
    print(f"Trips lost on a working day, out of about {made.wanted_trips:,.0f}:")
    for way in made.ways:
        driven = f", {way.kilometres:,.0f} km" if way.routes else ""
        spread = f", from {way.lowest:,.0f} to {way.highest:,.0f}" if way.lowest is not None else ""
        print(f"  {way.lost:>5,.0f}  {way.name}{driven}{spread}")
    print(f"The plan follows: {made.best.name}")
    print(f"Plan written to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bysykkel",
        description="Where Oslo's city bikes go, and a plan for moving them back",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="fetch, load, check and report")
    run_parser.add_argument("--from", dest="first", required=True, help="first month, YYYY-MM")
    run_parser.add_argument("--to", dest="last", required=True, help="last month, YYYY-MM")
    station_parser = sub.add_parser("station", help="a working day at one station")
    station_parser.add_argument("name")
    plan_parser = sub.add_parser("plan", help="a route for the van that moves the bikes")
    plan_parser.add_argument(
        "--start", default="half", help='"half", "ready" or a CSV file with station and bikes'
    )
    plan_parser.add_argument("--vans", type=int, default=1)
    plan_parser.add_argument("--van-size", type=int, default=20, help="bikes a van has room for")
    plan_parser.add_argument("--stop-minutes", type=float, default=8, help="minutes at each stop")
    plan_parser.add_argument("--from-hour", type=int, default=6, help="when the van starts")
    plan_parser.add_argument("--to-hour", type=int, default=22, help="when the van is done")
    plan_parser.add_argument(
        "--rush", type=float, default=1.3, help="how many times longer a drive takes in the rush"
    )
    plan_parser.add_argument(
        "--km-cost", type=float, default=0.2, help="lost trips a kilometre of driving counts as"
    )
    plan_parser.add_argument(
        "--speed", type=float, default=25, help="km/h, only used without driving times"
    )
    plan_parser.add_argument(
        "--detour", type=float, default=1.4, help="road over straight line, used the same way"
    )
    plan_parser.add_argument("--tries", type=int, default=TRIES, help="routes the search tries")
    plan_parser.add_argument(
        "--runs", type=int, default=1, help="how many times each search is run, with other seeds"
    )
    plan_parser.add_argument(
        "--film-seconds", type=float, default=30, help="how long the film of the day lasts"
    )
    plan_parser.add_argument("--seed", type=int, default=1)
    for command in (run_parser, station_parser, plan_parser):
        command.add_argument("--data-dir", type=Path, default=Path("data"))
    for command in (run_parser, plan_parser):
        command.add_argument("--report-dir", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)
    if args.command == "station":
        return show_station(args.name, args.data_dir)
    if args.command == "plan":
        van = Van(
            count=args.vans,
            size=args.van_size,
            speed=args.speed,
            minutes_per_stop=args.stop_minutes,
            first_hour=args.from_hour,
            last_hour=args.to_hour,
            rush=args.rush,
            cost_per_km=args.km_cost,
            detour=args.detour,
        )
        return plan_the_van(
            args.data_dir,
            args.report_dir,
            args.start,
            van,
            args.tries,
            args.seed,
            args.film_seconds,
            args.runs,
        )
    return run(args.first, args.last, args.data_dir, args.report_dir)
