from datetime import date

from bysykkel.days import school_holidays
from bysykkel.load import build_models, load_month


def day_types(con, *days):
    wanted = ", ".join(f"DATE '{day}'" for day in days)
    return dict(con.execute(f"SELECT day, day_type FROM days WHERE day IN ({wanted})").fetchall())


def test_school_holidays_on_file():
    holidays = school_holidays()
    assert (date(2026, 6, 20), date(2026, 8, 16), "Summer holiday") in holidays
    assert all(first <= last for first, last, _ in holidays)


def test_there_is_one_row_for_every_day_in_the_period(con):
    # The sample has trips on 1, 2 and 6 June. The days between are there too.
    days = con.execute("SELECT day, is_workday FROM days ORDER BY day").fetchall()
    assert [day for day, _ in days] == [date(2026, 6, n) for n in range(1, 7)]
    assert [workday for _, workday in days] == [True, True, True, True, True, False]


def trips_on(con, sample_csv, tmp_path, *days):
    """Load one copy of the first sample trip on each of the given days."""
    header, first_trip = sample_csv.read_text(encoding="utf-8").splitlines()[:2]
    lines = [first_trip.replace("2026-06-01", day) for day in days]
    path = tmp_path / "extra.csv"
    path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    load_month(con, path, "extra")
    build_models(con)


def test_the_friday_after_ascension_day_is_a_squeezed_day(con, sample_csv, tmp_path):
    trips_on(con, sample_csv, tmp_path, "2026-05-11")
    assert day_types(con, "2026-05-13", "2026-05-14", "2026-05-15", "2026-05-18") == {
        date(2026, 5, 13): "ordinary working day",
        date(2026, 5, 14): "day off",
        date(2026, 5, 15): "squeezed day",
        date(2026, 5, 18): "ordinary working day",
    }


def test_school_holidays_are_marked_on_working_days_only(con, sample_csv, tmp_path):
    trips_on(con, sample_csv, tmp_path, "2026-06-30")
    assert day_types(con, "2026-06-19", "2026-06-20", "2026-06-22") == {
        date(2026, 6, 19): "ordinary working day",
        date(2026, 6, 20): "day off",
        date(2026, 6, 22): "school holiday",
    }


def test_the_working_day_rule_is_the_same_as_in_the_trips(con):
    differing = con.execute(
        """
        SELECT count(*)
        FROM (SELECT DISTINCT trip_date, is_workday FROM trips) AS t
        JOIN days AS d ON d.day = t.trip_date
        WHERE d.is_workday <> t.is_workday
        """
    ).fetchall()[0][0]
    assert differing == 0
