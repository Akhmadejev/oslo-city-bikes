import json
from datetime import date, datetime
from pathlib import Path

import pytest

from bysykkel.days import build_days
from bysykkel.weather import fetch_weather, load_weather, read_hours, url_for

SAMPLE = Path(__file__).parent / "data" / "weather_sample.json"


def test_url_asks_for_the_whole_period():
    url = url_for(date(2026, 4, 1), date(2026, 11, 30))
    assert "start_date=2026-04-01&end_date=2026-11-30" in url
    assert "hourly=temperature_2m,precipitation" in url


def test_weather_is_downloaded_once(tmp_path):
    calls = []

    def fake_download(url, target):
        calls.append(url)
        target.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")

    first = fetch_weather(date(2026, 6, 1), date(2026, 6, 6), tmp_path, download=fake_download)
    again = fetch_weather(date(2026, 6, 1), date(2026, 6, 6), tmp_path, download=fake_download)
    assert first == again == tmp_path / "weather_2026-06-01_2026-06-06.json"
    assert len(calls) == 1


def test_hours_are_stored_in_oslo_time(con):
    assert load_weather(con, SAMPLE) == 5
    hours = con.execute("SELECT measured_at FROM weather ORDER BY 1").fetchall()
    # Two hours ahead of UTC in summer, one hour ahead in winter.
    assert hours[0] == (datetime(2026, 6, 1, 7, 0),)
    assert hours[-1] == (datetime(2026, 11, 16, 7, 0),)


def test_loading_twice_does_not_duplicate_the_hours(con):
    load_weather(con, SAMPLE)
    load_weather(con, SAMPLE)
    assert con.execute("SELECT count(*) FROM weather").fetchall()[0][0] == 5


def test_a_file_in_other_units_is_refused(tmp_path):
    document = json.loads(SAMPLE.read_text(encoding="utf-8"))
    document["hourly_units"]["precipitation"] = "inch"
    path = tmp_path / "inches.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="precipitation"):
        read_hours(path)


def test_a_file_that_is_not_weather_is_refused(tmp_path):
    path = tmp_path / "error.json"
    path.write_text('{"error": true, "reason": "too many requests"}', encoding="utf-8")
    with pytest.raises(ValueError, match="not an hourly weather file"):
        read_hours(path)


def test_each_day_gets_its_rain_and_temperature(con):
    load_weather(con, SAMPLE)
    build_days(con)
    rain, temperature = con.execute(
        "SELECT daytime_rain_mm, daytime_temperature_c FROM days WHERE day = DATE '2026-06-01'"
    ).fetchall()[0]
    # 2.0 mm fell between 07 and 08 and 1.0 mm between 09 and 10. The 0.5 mm that
    # fell in the last hour before midnight is night rain and does not count.
    assert rain == 3.0
    assert temperature == 12.7


def test_days_without_weather_have_empty_weather(con):
    rows = con.execute("SELECT count(*), count(daytime_rain_mm) FROM days").fetchall()
    assert rows == [(6, 0)]
