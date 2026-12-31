from pathlib import Path

import pytest

from bysykkel.capacity import fetch_capacity, load_capacity, read_stations

SAMPLE = Path(__file__).parent / "data" / "station_information_sample.json"


def test_stations_without_a_capacity_are_left_out():
    assert read_stations(SAMPLE) == [("1", "Majorstuen", 20), ("2", "Aker Brygge", 30)]


def test_station_list_is_downloaded_once(tmp_path):
    calls = []

    def fake_download(url, target):
        calls.append(url)
        target.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")

    fetch_capacity(tmp_path, download=fake_download)
    fetch_capacity(tmp_path, download=fake_download)
    assert calls == ["https://gbfs.urbansharing.com/oslobysykkel.no/station_information.json"]


def test_capacity_joins_to_the_stations_in_the_trips(con):
    assert load_capacity(con, SAMPLE) == 2
    load_capacity(con, SAMPLE)
    rows = con.execute(
        """
        SELECT s.name, c.capacity
        FROM stations AS s LEFT JOIN station_capacity AS c USING (station_id)
        ORDER BY s.station_id
        """
    ).fetchall()
    assert rows[:2] == [("Majorstuen", 20), ("Aker Brygge", 30)]
    assert rows[2][1] is None


def test_a_file_that_is_not_a_station_list_is_refused(tmp_path):
    path = tmp_path / "other.json"
    path.write_text('{"data": {"bikes": []}}', encoding="utf-8")
    with pytest.raises(ValueError, match="not a station list"):
        read_stations(path)
