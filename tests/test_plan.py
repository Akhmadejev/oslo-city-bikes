"""The planner is tried on a made-up city of three stations in a row, a kilometre apart.

North loses a bike every quarter of an hour through the morning and South gains one,
so the bikes have to be driven back north. Middle is quiet.
"""

import numpy as np
import pytest

from bysykkel import plan
from bysykkel.db import connect
from bysykkel.plan import STEPS, Van
from bysykkel.roads import load_drive_times

NORTH, MIDDLE, SOUTH = 0, 1, 2
MORNING = slice(4, 24)  # 06:00 to 11:00


def city(capacity=(10, 10, 10), van: Van | None = None) -> plan.City:
    departures = np.zeros((STEPS, 3))
    arrivals = np.zeros((STEPS, 3))
    departures[MORNING, NORTH] = 1
    arrivals[MORNING, SOUTH] = 1
    latitude = np.array([59.93, 59.93 - 0.009, 59.93 - 0.018])
    longitude = np.full(3, 10.75)
    minutes, kilometres = plan.guessed_drive(latitude, longitude, van or Van(rush=1))
    return plan.City(
        ids=["n", "m", "s"],
        names=["North", "Middle", "South"],
        latitude=latitude,
        longitude=longitude,
        capacity=np.array(capacity),
        departures=departures,
        arrivals=arrivals,
        minutes=minutes,
        kilometres=kilometres,
    )


def average_day(town: plan.City) -> tuple[np.ndarray, np.ndarray]:
    return town.departures[None], town.arrivals[None]


def test_without_driving_times_the_drive_is_guessed_from_the_straight_line():
    town = city(van=Van(speed=30, detour=1.5))
    assert town.kilometres[NORTH, MIDDLE] == pytest.approx(1.5, rel=0.01)
    assert town.minutes[NORTH, SOUTH] == pytest.approx(6, rel=0.01)
    assert town.minutes[NORTH, NORTH] == 0
    assert not town.from_roads


def test_the_driving_times_from_the_road_network_are_used_when_they_are_there(data_dir):
    connection = connect(data_dir / "bysykkel.duckdb")
    path = data_dir / "drive_times.csv"
    path.write_text(
        "from_station_id,to_station_id,minutes,kilometres\n1,2,11.5,4.2\n2,1,,\n", encoding="utf-8"
    )
    load_drive_times(connection, path)
    town = plan.load_city(connection, Van(speed=30, detour=1))
    majorstuen, aker_brygge = town.names.index("Majorstuen"), town.names.index("Aker Brygge")
    assert town.from_roads
    assert (town.minutes[majorstuen, aker_brygge], town.kilometres[majorstuen, aker_brygge]) == (
        11.5,
        4.2,
    )
    # The way back has no road in the file, so it is guessed from the straight line.
    assert town.minutes[aker_brygge, majorstuen] == pytest.approx(
        town.kilometres[aker_brygge, majorstuen] * 2
    )
    connection.close()


def test_the_demand_is_read_per_quarter_of_an_hour(read_only_con):
    town = plan.load_city(read_only_con)
    majorstuen = town.names.index("Majorstuen")
    # The sample has five ordinary working days, and on one of them a trip leaves
    # Majorstuen at 07:10, which is in the ninth quarter after 05:00.
    assert town.departures.shape == (STEPS, len(town))
    assert town.departures[8, majorstuen] == pytest.approx(1 / 5)
    assert town.departures.sum() == pytest.approx(town.arrivals.sum())


def test_a_station_without_a_known_size_gets_a_typical_one(read_only_con):
    town = plan.load_city(read_only_con)
    assert town.capacity[town.names.index("Majorstuen")] == 20
    assert (
        town.capacity[town.names.index("Tøyen")] == 25
    )  # between the 20 and the 30 that are known


def test_the_target_leaves_bikes_for_the_low_point_and_room_for_the_high():
    wanted = plan.targets(city(capacity=(30, 30, 30)))
    # North will lose 20 bikes, so it needs between 20 and 30. South will gain 20,
    # so it can hold between 0 and 10. Middle is fine anywhere.
    assert list(wanted[0]) == [25, 15, 5]
    # When the morning is over nothing more happens, and every rack is fine anywhere.
    assert list(wanted[30]) == [15, 15, 15]


def test_without_a_van_every_trip_past_empty_or_full_is_lost():
    town = city()
    start = np.array([5, 5, 5])
    outcome = plan.play(town, start, [], Van(), *average_day(town))
    # Twenty people want a bike at North and five get one. Twenty come to park at
    # South and five find a place.
    assert outcome.lost[0] == 30
    assert list(outcome.bikes[0]) == [0, 5, 10]


def test_the_van_moves_what_the_target_asks_for_and_no_more_than_it_holds():
    town = city(capacity=(30, 30, 30))
    start = np.array([15, 15, 15])
    van = Van(size=8)
    outcome = plan.play(town, start, [[SOUTH, NORTH]], van, *average_day(town), until=6)
    # South is 10 bikes over its target and the van has room for 8. At North it leaves all 8.
    assert list(outcome.moved[:, 0]) == [-8, 8]
    assert outcome.loads[0, 0] == 0


def test_an_empty_van_has_nothing_to_leave():
    town = city(capacity=(30, 30, 30))
    outcome = plan.play(town, np.array([15, 15, 15]), [[NORTH]], Van(), *average_day(town))
    assert outcome.moved[0, 0] == 0


def test_the_timetable_adds_the_stop_and_the_drive():
    van = Van(speed=30, minutes_per_stop=8, first_hour=6, detour=1, rush=1)
    stops = plan.timetable(city(van=van), [[SOUTH, NORTH, MIDDLE]], van)
    # Two kilometres at 30 km/h is 4 minutes, and one kilometre is 2.
    assert [minute for *_, minute in stops] == [360, 372, 382]
    assert [step for step, *_ in stops] == [4, 4, 5]


def test_a_drive_that_starts_in_the_rush_takes_longer():
    van = Van(rush=1.5)
    assert [van.slowdown(hour * 60) for hour in (6.5, 7, 8.9, 9, 12, 15, 17.9, 18)] == [
        1,
        1.5,
        1.5,
        1,
        1,
        1.5,
        1.5,
        1,
    ]
    quiet = Van(speed=30, minutes_per_stop=8, first_hour=10, detour=1, rush=2)
    rush = Van(speed=30, minutes_per_stop=8, first_hour=8, detour=1, rush=2)
    town = city(van=quiet)
    # Two kilometres take 4 minutes at ten in the morning and 8 at eight.
    assert plan.timetable(town, [[SOUTH, NORTH]], quiet)[1][3] == 600 + 8 + 4
    assert plan.timetable(town, [[SOUTH, NORTH]], rush)[1][3] == 480 + 8 + 8


def test_a_stop_after_the_van_is_done_for_the_day_is_left_out():
    van = Van(first_hour=6, last_hour=7, minutes_per_stop=25, detour=1, rush=1)
    assert len(plan.timetable(city(van=van), [[SOUTH, NORTH, SOUTH, NORTH]], van)) == 3


def test_the_vans_are_listed_in_the_order_of_time():
    stops = plan.timetable(city(), [[SOUTH, NORTH], [MIDDLE]], Van(count=2))
    assert [(number, station) for _, number, station, _ in stops] == [
        (0, SOUTH),
        (1, MIDDLE),
        (0, NORTH),
    ]


def test_the_greedy_van_takes_bikes_where_they_pile_up_and_brings_them_back():
    town = city()
    routes = plan.greedy_routes(town, np.array([5, 5, 5]), Van())
    assert routes[0][:2] == [SOUTH, NORTH]
    nothing = plan.play(town, np.array([5, 5, 5]), [], Van(), *average_day(town))
    driven = plan.play(town, np.array([5, 5, 5]), routes, Van(), *average_day(town))
    assert driven.lost[0] < nothing.lost[0]


def test_the_annealing_is_never_worse_than_where_it_started():
    town = city()
    start = np.array([5, 5, 5])
    days = plan.random_days(town, 5, seed=3)
    poor = [[MIDDLE, MIDDLE]]
    before = plan.play(town, start, poor, Van(), *days).lost.mean()
    found = plan.anneal(town, start, poor, Van(), *days, tries=300, seed=3)
    assert found.lost < before
    assert len(found.history) == 300
    assert found.history == sorted(found.history, reverse=True)
    assert found.lost == pytest.approx(
        plan.play(town, start, found.routes, Van(), *days).lost.mean()
    )


def test_the_same_seed_gives_the_same_route():
    town = city()
    start = np.array([5, 5, 5])
    days = plan.random_days(town, 5, seed=3)
    first = plan.anneal(town, start, [[MIDDLE]], Van(), *days, tries=200, seed=7)
    second = plan.anneal(town, start, [[MIDDLE]], Van(), *days, tries=200, seed=7)
    assert first.routes == second.routes


def test_the_made_up_days_vary_around_the_average():
    town = city()
    departures, arrivals = plan.random_days(town, 400, seed=1)
    assert departures.shape == (400, STEPS, 3)
    assert departures[:, MORNING, NORTH].mean() == pytest.approx(1, abs=0.05)
    assert departures[:, :, SOUTH].sum() == 0
    assert len(np.unique(departures[:, MORNING, NORTH])) > 2
    again, _ = plan.random_days(town, 400, seed=1)
    assert (departures == again).all()


def test_the_day_can_start_half_full_ready_or_from_a_file(tmp_path):
    town = city(capacity=(30, 30, 30))
    assert list(plan.starting_bikes(town, "half")) == [15, 15, 15]
    assert list(plan.starting_bikes(town, "ready")) == [25, 15, 5]
    path = tmp_path / "start.csv"
    path.write_text("station,bikes\nnorth,28\nSouth,99\n", encoding="utf-8")
    # Middle is not in the file and starts half full, and South is held to its 30 places.
    assert list(plan.starting_bikes(town, str(path))) == [28, 15, 30]


def test_a_start_that_cannot_be_read_says_why(tmp_path):
    town = city()
    with pytest.raises(ValueError, match="half"):
        plan.starting_bikes(town, "full")
    path = tmp_path / "start.csv"
    path.write_text("station,bikes\nWest,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="West"):
        plan.starting_bikes(town, str(path))
