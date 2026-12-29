from datetime import date, datetime
from pathlib import Path

from bysykkel.checks import run_checks
from bysykkel.db import connect
from bysykkel.load import build_models, load_month


def test_load_keeps_every_row_of_the_file(sample_csv):
    con = connect()
    assert load_month(con, sample_csv, "2026-06") == 18


def test_loading_a_month_twice_does_not_duplicate_it(sample_csv):
    con = connect()
    load_month(con, sample_csv, "2026-06")
    load_month(con, sample_csv, "2026-06")
    assert con.execute("SELECT count(*) FROM raw_trips").fetchall()[0][0] == 18


def test_months_are_kept_apart(sample_csv):
    con = connect()
    load_month(con, sample_csv, "2026-05")
    load_month(con, sample_csv, "2026-06")
    load_month(con, sample_csv, "2026-06")
    months = con.execute(
        "SELECT source_month, count(*) FROM raw_trips GROUP BY 1 ORDER BY 1"
    ).fetchall()
    assert months == [("2026-05", 18), ("2026-06", 18)]


def test_clean_trips_leave_out_invalid_rows(con):
    # 12 valid trips, plus the duration mismatch and the misplaced station, which
    # are real trips with a suspicious detail. The short trip, the duplicate, the
    # unreadable time and the missing station are left out.
    assert con.execute("SELECT count(*) FROM trips").fetchall()[0][0] == 14


def test_times_are_converted_to_oslo_time(con):
    started_at, trip_date, start_hour, weekday, is_workday = con.execute(
        """
        SELECT started_at, trip_date, start_hour, weekday, is_workday
        FROM trips
        ORDER BY started_at
        LIMIT 1
        """
    ).fetchall()[0]
    # 05:10 UTC on Monday 1 June 2026 is 07:10 in Oslo (summer time, UTC+2).
    assert started_at == datetime(2026, 6, 1, 7, 10)
    assert trip_date == date(2026, 6, 1)
    assert (start_hour, weekday, is_workday) == (7, 1, True)


def test_stations_are_built_from_both_ends_of_the_trips(con):
    stations = con.execute("SELECT station_id, name FROM stations ORDER BY 1").fetchall()
    assert stations == [("1", "Majorstuen"), ("2", "Aker Brygge"), ("3", "Tøyen"), ("9", "Bergen")]


def test_rebuilding_models_gives_the_same_result(con):
    before = con.execute("SELECT count(*), sum(duration_s) FROM trips").fetchall()[0]
    build_models(con)
    assert con.execute("SELECT count(*), sum(duration_s) FROM trips").fetchall()[0] == before


def test_published_file_format_loads_without_errors():
    # The first rows of the published May 2026 file, unchanged. The file starts
    # at 22:00 UTC on 30 April, which is midnight on 1 May in Oslo.
    excerpt = Path(__file__).parent / "data" / "trips_published_excerpt.csv"
    con = connect()
    assert load_month(con, excerpt, "2026-05") == 5
    assert all(result.status == "ok" for result in run_checks(con))

    build_models(con)
    first_day, trips = con.execute("SELECT min(trip_date), count(*) FROM trips").fetchall()[0]
    assert trips == 5
    assert first_day == date(2026, 5, 1)
