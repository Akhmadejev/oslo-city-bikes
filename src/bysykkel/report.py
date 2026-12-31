"""Write the report: the key figures, the tables and four figures."""

from __future__ import annotations

from math import cos, hypot, radians
from pathlib import Path

import duckdb

from bysykkel import figures
from bysykkel.basemap import read_basemap
from bysykkel.checks import CheckResult
from bysykkel.db import read_sql

EVERY_STATION = 10_000
EARTH_RADIUS = 6_371_000  # metres


def _rows(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    """Run a query and return each row as a dict keyed by column name."""
    cursor = con.execute(sql, params or [])
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def summary(con: duckdb.DuckDBPyConnection) -> dict:
    return _rows(con, read_sql("report_summary"))[0]


def morning_flow(con: duckdb.DuckDBPyConnection, limit: int = EVERY_STATION) -> list[dict]:
    """Stations ranked by net outflow of bikes in the morning rush on working days.

    The station that loses most bikes comes first and the one that gains most
    comes last.
    """
    return _rows(con, read_sql("report_morning_flow"), [limit])


def holidays_on_weekdays(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Public holidays in the period that fall on Monday to Friday."""
    return _rows(con, read_sql("report_holidays"))


def school_holidays_in_period(con: duckdb.DuckDBPyConnection) -> list[dict]:
    return _rows(con, read_sql("report_school_holidays"))


def daily(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """One row per day: the kind of day, the weather and the number of trips."""
    return _rows(con, read_sql("report_daily"))


def hourly_profile(con: duckdb.DuckDBPyConnection) -> dict[str, dict[int, float]]:
    """Average trips per hour of the day, keyed by the kind of day."""
    profile: dict[str, dict[int, float]] = {}
    for day_type, hour, trips in con.execute(read_sql("report_hourly")).fetchall():
        profile.setdefault(day_type, {})[hour] = trips
    return profile


def rain_effect(con: duckdb.DuckDBPyConnection) -> dict:
    """How many fewer trips a wet ordinary working day has than a dry one in the same month."""
    return _rows(con, read_sql("report_rain"))[0]


def station_balance(con: duckdb.DuckDBPyConnection, station_id: str) -> list[dict]:
    """The change in bikes at a station through an average working day, in steps of ten minutes."""
    return _rows(con, read_sql("report_station_balance"), [station_id])


def _metres(a: dict, b: dict) -> float:
    """The distance between two stations as the crow flies."""
    north = radians(b["latitude"] - a["latitude"]) * EARTH_RADIUS
    east = radians(b["longitude"] - a["longitude"]) * EARTH_RADIUS * cos(radians(a["latitude"]))
    return hypot(north, east)


def station_card(con: duckdb.DuckDBPyConnection, name: str) -> str:
    """What a working day looks like at one station, and where to go instead.

    The name does not have to be complete or in the right case. If no station
    or more than one station fits, the text says so.
    """
    flow = morning_flow(con)
    wanted = name.strip().casefold()
    found = [row for row in flow if row["name"].casefold() == wanted] or [
        row for row in flow if wanted in row["name"].casefold()
    ]
    if not found:
        return f"No station is called anything like {name!r}."
    if len(found) > 1:
        return "More than one station fits: " + ", ".join(row["name"] for row in found[:10]) + "."
    station = found[0]
    balance = {
        row["minute_of_day"]: row["change_in_bikes"]
        for row in station_balance(con, station["station_id"])
    }

    def at(hour: int) -> float:
        return balance.get(hour * 60, 0.0)

    drains = station["net_outflow_per_day"] > 0
    title = station["name"]
    if station["capacity"]:
        title += f", room for {station['capacity']} bikes"
    through_the_day = ", ".join(f"{at(hour):+.0f} at {hour:02d}:00" for hour in (8, 9, 12, 17))
    lines = [title, f"Bikes on an average working day, compared with 05:00: {through_the_day}."]

    change = {hour: at(hour + 1) - at(hour) for hour in range(5, 23)}
    busiest = (min if drains else max)(change, key=change.get)
    if round(change[busiest]) != 0:
        verb = "leave" if drains else "arrive"
        lines.append(f"Most bikes {verb} between {busiest:02d}:00 and {busiest + 1:02d}:00.")

    # A rack that drains is short of bikes, and one that fills is short of free places.
    others = [row for row in flow if (row["net_outflow_per_day"] < 0) == drains]
    nearest = sorted(others, key=lambda row: _metres(station, row))[:3]
    if nearest:
        need, do = ("bikes", "gain") if drains else ("a free place", "lose")
        lines.append(f"For {need}, the closest racks that {do} bikes in the morning:")
        lines += [
            f"  {row['name']}, {round(_metres(station, row), -1):,.0f} m, "
            f"{-row['net_outflow_per_day']:+.1f} bikes in the rush"
            for row in nearest
        ]
    return "\n".join(lines)


def _holiday_note(holidays: list[dict]) -> str:
    if not holidays:
        return "No public holiday fell on a weekday in the period."
    days = ", ".join(
        f"{row['holiday_date'].day} {row['holiday_date']:%B} ({row['name']})" for row in holidays
    )
    return f"Public holidays are counted with the weekends. In this period: {days}."


def _average(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _day_kind_lines(days: list[dict]) -> list[str]:
    """What the morning rush looks like on each kind of working day."""
    lines = []
    for day_type, label in [
        ("ordinary working day", "Ordinary working days"),
        ("school holiday", "Working days in school holidays"),
        ("squeezed day", "Squeezed days, between a public holiday and a weekend"),
    ]:
        rows = [row for row in days if row["day_type"] == day_type and row["trips"] > 0]
        if rows:
            lines.append(
                f"| {label} | {len(rows)} | {_average([row['trips'] for row in rows]):,.0f} "
                f"| {_average([row['morning_trips'] for row in rows]):,.0f} |"
            )
    return lines


def _rain_note(effect: dict) -> str:
    if effect["change_percent"] is None:
        return "There are too few wet or too few dry days in the period to compare them."
    change = effect["change_percent"]
    direction = "fewer" if change < 0 else "more"
    return (
        f"A wet working day had {abs(change):.0f} percent {direction} trips than a dry "
        f"working day in the same month. That is {effect['wet_days']} wet days against "
        f"{effect['dry_days']} dry ones, where a wet day has at least 1 mm of rain "
        "between 06:00 and 22:00, and school holidays are left out."
    )


def write_report(
    con: duckdb.DuckDBPyConnection,
    checks: list[CheckResult],
    out_dir: Path,
    map_dir: Path | None = None,
) -> Path:
    """Write report.md and its figures to out_dir and return the path of the report.

    The stations are drawn on a map of Oslo if map_dir holds one, and on a
    plain background if not.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    facts = summary(con)
    days = daily(con)
    holidays = holidays_on_weekdays(con)
    school_holidays = school_holidays_in_period(con)
    basemap = read_basemap(map_dir) if map_dir else None

    morning = morning_flow(con)
    has_weather = any(row["daytime_rain_mm"] is not None for row in days)

    def save(figure, name: str) -> None:
        figure.savefig(out_dir / name, dpi=150)

    def save_map(figure, name: str) -> None:
        figures.save_map(figure, out_dir / name)

    save(figures.season_figure(days, school_holidays), "season.png")
    save(figures.hourly_figure(hourly_profile(con)), "hourly.png")
    save_map(figures.morning_map_figure(morning, basemap), "morning_map.png")

    busiest = max(days, key=lambda row: row["trips"])
    lines = [
        "# Oslo City Bike, the season in numbers",
        "",
        f"Period: {facts['first_day']} to {facts['last_day']}",
        "",
        "## Key figures",
        "",
        f"- Trips: {facts['trips']:,}",
        f"- Days with trips: {facts['days_with_trips']}, of which "
        f"{facts['working_days']} working days",
        f"- Stations in use: {facts['stations']}",
        f"- Median trip length: {facts['median_minutes']} minutes",
        f"- Busiest day: {busiest['day']:%A} {busiest['day'].day} {busiest['day']:%B}, "
        f"with {busiest['trips']:,} trips",
        "",
        "## The season",
        "",
        "![Trips per day through the season](season.png)",
        "",
    ]
    if has_weather:
        lines += [_rain_note(rain_effect(con)), ""]
    lines += [
        "## The kinds of day",
        "",
        "![Trips per hour of the day for each kind of day](hourly.png)",
        "",
        "| Kind of day | Days | Trips per day | Trips in the morning rush |",
        "|---|---:|---:|---:|",
        *_day_kind_lines(days),
        "",
        "## The morning rush",
        "",
        "Bikes leaving minus bikes arriving between 07:00 and 08:59, per working day.",
        _holiday_note(holidays),
        "",
        "![Map of stations that lose and gain bikes in the morning](morning_map.png)",
        "",
        "These stations lose bikes and need some delivered before the rush.",
        "",
        *_station_table(morning[:10]),
        "",
        "These stations gain bikes, and the problem there is finding a free place to park.",
        "",
        *_station_table([row for row in reversed(morning[-10:]) if row["net_outflow_per_day"] < 0]),
        "",
    ]
    overfull = [
        row["name"]
        for row in reversed(morning)
        if row["capacity"] and -row["net_outflow_low"] > row["capacity"]
    ]
    if overfull:
        lines += [
            f"On one morning in ten, these stations get more bikes than they have room for: "
            f"{', '.join(overfull)}.",
            "",
        ]
    if morning:
        stations = [
            {
                "name": row["name"],
                "capacity": row["capacity"],
                "balance": station_balance(con, row["station_id"]),
            }
            for row in (morning[0], morning[-1])
        ]
        save(figures.station_day_figure(stations), "station_day.png")
        lines += [
            "## A day at two stations",
            "",
            "The station that loses most bikes in the morning, and the one that gains most.",
            "",
            "![The number of bikes at two stations through a day](station_day.png)",
            "",
        ]

    lines += [
        "## Data quality",
        "",
        "| Check | Status | Bad rows | Share |",
        "|---|---|---:|---:|",
    ]
    for check in checks:
        lines.append(
            f"| {check.description} | {check.status} | {check.bad_rows:,} | {check.share:.3%} |"
        )
    lines += [
        "",
        "## Sources",
        "",
        "- Trips and station sizes: Oslo City Bike open data, "
        "Norwegian Licence for Open Government Data (NLOD) 2.0.",
    ]
    if has_weather:
        lines.append("- Weather: Open-Meteo historical weather, CC BY 4.0.")
    if basemap is not None:
        lines.append("- Map: © Kartverket, CC BY 4.0.")
    lines.append("- School holidays: the City of Oslo's school calendar.")
    lines.append("")
    report_path = out_dir / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def _station_table(rows: list[dict]) -> list[str]:
    lines = [
        "| Station | Room for | Leaving | Arriving | Net outflow |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['name']} | {row['capacity'] or ''} | {row['departures_per_day']} "
            f"| {row['arrivals_per_day']} | {row['net_outflow_per_day']} |"
        )
    return lines
