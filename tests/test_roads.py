import pytest

from bysykkel import roads
from bysykkel.db import connect

STATIONS = [("1", 59.93, 10.72), ("2", 59.91, 10.73), ("3", 59.92, 10.78)]


class Planner:
    """A stand-in for the route planner. Every drive takes 60 seconds and is 500 metres."""

    def __init__(self):
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        if "/table/" in url:
            rows = len(url.split("sources=")[1].split("&")[0].split(";"))
            columns = len(url.split("destinations=")[1].split("&")[0].split(";"))
            return {
                "code": "Ok",
                "durations": [[60.0] * columns for _ in range(rows)],
                "distances": [[500.0] * columns for _ in range(rows)],
            }
        stops = len(url.split("/driving/")[1].split("?")[0].split(";"))
        step = {"geometry": {"coordinates": [[10.72, 59.93], [10.73, 59.91]]}}
        return {"code": "Ok", "routes": [{"legs": [{"steps": [step, step]}] * (stops - 1)}]}


def test_every_pair_of_stations_gets_a_driving_time(tmp_path, monkeypatch):
    monkeypatch.setattr(roads, "BLOCK", 2)  # so that three stations take more than one request
    planner, pauses = Planner(), []
    path = roads.fetch_drive_times(STATIONS, tmp_path, get_json=planner, pause=pauses.append)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "from_station_id,to_station_id,minutes,kilometres"
    assert len(lines) == 1 + 9
    assert "1,3,1.0,0.5" in lines
    # Two blocks on each side is four requests, with a pause after each.
    assert len(planner.asked) == 4
    assert pauses == [roads.PAUSE_SECONDS] * 4
    assert planner.asked[0].startswith(f"{roads.OSRM_URL}/table/v1/driving/10.72000,59.93000;")
    assert "sources=0;1&destinations=2;3" in planner.asked[0]


def test_the_driving_times_are_not_fetched_twice(tmp_path):
    planner = Planner()
    roads.fetch_drive_times(STATIONS, tmp_path, get_json=planner, pause=lambda seconds: None)

    def fail(url):
        raise AssertionError("fetched again")

    roads.fetch_drive_times(STATIONS, tmp_path, get_json=fail, pause=lambda seconds: None)
    # With one more station the file no longer has every pair, and it is fetched again.
    more = [*STATIONS, ("4", 59.94, 10.75)]
    roads.fetch_drive_times(more, tmp_path, get_json=planner, pause=lambda seconds: None)
    assert len((tmp_path / "drive_times.csv").read_text(encoding="utf-8").splitlines()) == 17


def test_a_pair_without_a_road_is_kept_without_numbers(tmp_path):
    def no_way_back(url):
        return {
            "code": "Ok",
            "durations": [[0, 90.0], [None, 0]],
            "distances": [[0, 700.0], [None, 0]],
        }

    path = roads.fetch_drive_times(
        STATIONS[:2], tmp_path, get_json=no_way_back, pause=lambda _: None
    )
    assert "2,1,," in path.read_text(encoding="utf-8").splitlines()
    connection = connect()
    assert roads.load_drive_times(connection, path) == 3
    assert connection.execute("SELECT count(*) FROM drive_times").fetchone()[0] == 4
    connection.close()


def test_an_answer_that_is_not_ok_stops_the_fetch_and_leaves_no_file(tmp_path):
    with pytest.raises(ValueError, match="TooBig"):
        roads.fetch_drive_times(
            STATIONS, tmp_path, get_json=lambda url: {"code": "TooBig"}, pause=lambda _: None
        )
    assert not (tmp_path / "drive_times.csv").exists()


def test_the_road_between_the_stops_comes_back_as_one_line_for_each_leg():
    planner = Planner()
    stops = [(59.93, 10.72), (59.91, 10.73), (59.92, 10.78)]
    legs = roads.fetch_roads(stops, get_json=planner)
    assert len(legs) == 2
    assert legs[0] == [(59.93, 10.72), (59.91, 10.73)] * 2
    assert "overview=false&steps=true&geometries=geojson" in planner.asked[0]


def test_a_long_route_is_asked_for_in_parts(monkeypatch):
    monkeypatch.setattr(roads, "WAYPOINTS", 3)
    planner = Planner()
    legs = roads.fetch_roads([(59.9 + n / 1000, 10.7) for n in range(6)], get_json=planner)
    assert len(legs) == 5
    # Each part starts at the stop where the one before it ended.
    assert [url.split("/driving/")[1].count(";") + 1 for url in planner.asked] == [3, 3, 2]
