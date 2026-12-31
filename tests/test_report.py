from datetime import date
from pathlib import Path

from PIL import Image

from bysykkel.basemap import fetch_basemap
from bysykkel.capacity import load_capacity
from bysykkel.checks import run_checks
from bysykkel.days import build_days
from bysykkel.load import build_models, load_month
from bysykkel.report import (
    daily,
    holidays_on_weekdays,
    hourly_profile,
    morning_flow,
    rain_effect,
    station_balance,
    station_card,
    summary,
    write_report,
)
from bysykkel.weather import load_weather

DATA = Path(__file__).parent / "data"


def test_summary(con):
    facts = summary(con)
    assert facts["trips"] == 14
    assert facts["stations"] == 4
    assert (facts["first_day"], facts["last_day"]) == (date(2026, 6, 1), date(2026, 6, 6))
    assert facts["days_with_trips"] == 3
    assert facts["median_minutes"] == 10.0


def test_morning_flow_ranks_the_station_that_drains_first(con):
    flow = {
        row["name"]: (
            row["departures_per_day"],
            row["arrivals_per_day"],
            row["net_outflow_per_day"],
        )
        for row in morning_flow(con)
    }
    # Two working days in the sample. Majorstuen sends out 5 bikes and receives none.
    assert flow["Majorstuen"] == (2.5, 0.0, 2.5)
    # Aker Brygge sends out 1 and receives 5.
    assert flow["Aker Brygge"] == (0.5, 2.5, -2.0)
    # Tøyen sends out 1 and receives 1. The trip arriving 09:05 is outside the window.
    assert flow["Tøyen"] == (0.5, 0.5, 0.0)
    assert next(iter(flow)) == "Majorstuen"


def test_weekend_trips_do_not_count_in_the_morning_rush(con):
    # The Saturday 07:30 trip from Majorstuen must not be included.
    majorstuen = next(row for row in morning_flow(con) if row["name"] == "Majorstuen")
    assert majorstuen["departures_per_day"] == 2.5


def test_morning_flow_includes_station_positions(con):
    majorstuen = morning_flow(con)[0]
    assert (majorstuen["latitude"], majorstuen["longitude"]) == (59.929, 10.716)


def test_flow_tells_how_much_a_station_gains_on_a_busy_morning(con):
    # Aker Brygge gains 2 bikes on Monday morning and 3 on Tuesday morning.
    aker_brygge = morning_flow(con)[-1]
    assert (aker_brygge["name"], aker_brygge["net_outflow_low"]) == ("Aker Brygge", -3.0)


def test_flow_has_the_capacity_when_it_is_loaded(con):
    assert morning_flow(con)[0]["capacity"] is None
    load_capacity(con, DATA / "station_information_sample.json")
    assert morning_flow(con)[0]["capacity"] == 20


def test_hourly_profile_is_averaged_per_day(con):
    profile = hourly_profile(con)
    # Working day hour 7: three trips over two working days.
    assert profile["ordinary working day"][7] == 1.5
    # Weekend hour 7: one trip on one Saturday.
    assert profile["day off"][7] == 1.0


def test_daily_has_the_days_without_trips_too(con):
    days = {row["day"]: row for row in daily(con)}
    assert len(days) == 6
    assert days[date(2026, 6, 1)]["trips"] == 5
    assert days[date(2026, 6, 1)]["morning_trips"] == 4
    assert days[date(2026, 6, 3)]["trips"] == 0
    assert days[date(2026, 6, 6)]["day_type"] == "day off"


def test_station_balance_adds_up_through_the_day(con):
    balance = station_balance(con, "1")
    by_minute = {row["minute_of_day"]: row["change_in_bikes"] for row in balance}
    # Majorstuen, two working days: 5 bikes leave before 09:00, and 2 come back in the afternoon.
    assert by_minute[9 * 60] == -2.5
    assert by_minute[24 * 60] < 0
    assert balance[0]["minute_of_day"] == 5 * 60 + 10


def test_rain_cannot_be_compared_without_weather(con):
    assert rain_effect(con) == {"wet_days": 0, "dry_days": 0, "change_percent": None}


def test_wet_days_are_compared_with_dry_days_in_the_same_month(con):
    # Monday 1 June is wet in the weather sample. Make Tuesday a dry day.
    load_weather(con, DATA / "weather_sample.json")
    con.execute("INSERT INTO weather VALUES (TIMESTAMP '2026-06-02 12:00', 18.0, 0.0)")
    build_days(con)
    effect = rain_effect(con)
    assert (effect["wet_days"], effect["dry_days"]) == (1, 1)
    # 5 trips on the wet Monday against 6 on the dry Tuesday.
    assert effect["change_percent"] == -17


def test_report_is_written_with_tables_and_figures(con, tmp_path):
    report_path = write_report(con, run_checks(con), tmp_path)
    text = report_path.read_text(encoding="utf-8")
    assert "| Majorstuen |  | 2.5 | 0.0 | 2.5 |" in text
    assert "| Aker Brygge |  | 0.5 | 2.5 | -2.0 |" in text
    assert "| Ordinary working days | 2 | 6 | 4 |" in text
    assert "Trips: 14" in text
    assert "Days with trips: 3, of which 2 working days" in text
    assert "No public holiday fell on a weekday in the period." in text
    for name in ["season", "hourly", "morning_map", "station_day"]:
        assert (tmp_path / f"{name}.png").stat().st_size > 0
    # Without weather and station sizes there is nothing to say about them.
    assert "wet working day" not in text
    assert "more bikes than they have room for" not in text


def test_report_uses_weather_capacity_and_map_when_they_are_there(con, tmp_path):
    load_weather(con, DATA / "weather_sample.json")
    con.execute("INSERT INTO weather VALUES (TIMESTAMP '2026-06-02 12:00', 18.0, 0.0)")
    # Aker Brygge gets 2 and 3 bikes in the two morning rushes, and has room for 2.
    load_capacity(con, DATA / "station_information_sample.json")
    con.execute("UPDATE station_capacity SET capacity = 2 WHERE name = 'Aker Brygge'")
    build_days(con)

    def grey_tile(url, target):
        Image.new("RGB", (256, 256), "grey").save(target, format="PNG")

    map_dir = tmp_path / "basemap"
    fetch_basemap(59.90, 10.70, 59.94, 10.76, map_dir, download=grey_tile)

    text = write_report(con, run_checks(con), tmp_path, map_dir).read_text(encoding="utf-8")
    assert "| Majorstuen | 20 | 2.5 | 0.0 | 2.5 |" in text
    assert "A wet working day had 17 percent fewer trips" in text
    assert "more bikes than they have room for: Aker Brygge." in text
    assert "Map: © Kartverket" in text


def test_a_public_holiday_does_not_count_in_the_morning_rush(con, sample_csv, tmp_path):
    # Move the first sample trip (Majorstuen, 07:10) to Ascension Day, Thursday 14 May 2026.
    header, first_trip = sample_csv.read_text(encoding="utf-8").splitlines()[:2]
    holiday_csv = tmp_path / "holiday.csv"
    holiday_csv.write_text(
        "\n".join([header, first_trip.replace("2026-06-01", "2026-05-14")]) + "\n",
        encoding="utf-8",
    )
    load_month(con, holiday_csv, "2026-05")
    build_models(con)

    is_workday = con.execute(
        "SELECT is_workday FROM trips WHERE trip_date = DATE '2026-05-14'"
    ).fetchall()
    assert is_workday == [(False,)]
    # Still 5 departures over 2 working days, as without the holiday trip.
    majorstuen = next(row for row in morning_flow(con) if row["name"] == "Majorstuen")
    assert majorstuen["departures_per_day"] == 2.5
    assert [(row["holiday_date"], row["name"]) for row in holidays_on_weekdays(con)] == [
        (date(2026, 5, 14), "Ascension Day"),
        (date(2026, 5, 25), "Whit Monday"),
    ]


def test_station_card_says_when_the_bikes_leave_and_where_to_go(con):
    text = station_card(con, "majorstuen")
    assert text.splitlines()[0] == "Majorstuen"
    # Three of the five morning departures over the two working days are between 07 and 08.
    assert "-2 at 08:00, -2 at 09:00" in text
    assert "Most bikes leave between 07:00 and 08:00." in text
    assert "For bikes, the closest racks that gain bikes in the morning:" in text
    assert "  Aker Brygge, 2,150 m, +2.0 bikes in the rush" in text


def test_station_card_for_a_rack_that_fills_up(con):
    load_capacity(con, DATA / "station_information_sample.json")
    text = station_card(con, "Aker")
    assert text.splitlines()[0] == "Aker Brygge, room for 30 bikes"
    assert "Most bikes arrive between" in text
    assert "For a free place, the closest racks that lose bikes in the morning:" in text
    assert "  Majorstuen, 2,150 m, -2.5 bikes in the rush" in text


def test_station_card_when_the_name_fits_none_or_several(con):
    assert station_card(con, "Nowhere") == "No station is called anything like 'Nowhere'."
    con.execute("UPDATE stations SET name = 'Majorstuen nord' WHERE name = 'Tøyen'")
    assert station_card(con, "major") == "More than one station fits: Majorstuen, Majorstuen nord."
