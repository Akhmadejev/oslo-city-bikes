"""The planner is tried on a made-up city of three stations in a row, a kilometre apart.

In the morning someone rides from North to South every quarter of an hour, so the
bikes pile up in the south and have to be driven back north. Middle is quiet.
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


def rides(*trips: tuple[int, int, int], days: int = 1) -> plan.Days:
    """Trips given as (step, from, to), each taking one step, on every one of the days."""
    step, origin, destination = (np.tile(column, days) for column in zip(*trips, strict=True))
    log = plan.Trips(
        day=np.repeat(np.arange(days), len(trips)),
        start=step,
        origin=origin,
        end=step + 1,
        destination=destination,
        count=days,
    )
    return log.on(list(range(days)), 3)


def morning(days: int = 1) -> plan.Days:
    """The trips of the made-up city: one from North to South in every step of the morning."""
    return rides(*((step, NORTH, SOUTH) for step in range(MORNING.start, MORNING.stop)), days=days)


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


def test_a_trip_without_a_bike_is_lost_and_never_reaches_the_other_end():
    town = city()
    outcome = plan.play(town, np.array([5, 5, 5]), [], Van(), morning())
    # Twenty people want to ride from North, and the five bikes there take the first five.
    # Only those five reach South, which then has exactly the ten it has room for.
    assert outcome.lost[0] == 15
    assert list(outcome.bikes[0]) == [0, 5, 10]


def test_a_bike_that_finds_the_rack_full_is_left_at_the_closest_one_with_room():
    town = city()
    three = rides((4, NORTH, SOUTH), (5, NORTH, SOUTH), (6, NORTH, SOUTH))
    outcome = plan.play(town, np.array([3, 9, 9]), [], Van(), three)
    # The first fills South. The second goes on to Middle and fills that. The third finds
    # both full and ends up back at North. The last two did not get where they were going.
    assert outcome.lost[0] == 2
    assert list(outcome.bikes[0]) == [1, 10, 10]


def test_the_first_in_the_queue_gets_the_last_bike():
    town = city()
    two = rides((4, NORTH, MIDDLE), (4, NORTH, SOUTH))
    outcome = plan.play(town, np.array([1, 0, 0]), [], Van(), two)
    assert outcome.lost[0] == 1
    assert list(outcome.bikes[0]) == [0, 1, 0]


def test_no_bike_is_made_or_lost_on_the_way():
    town = city()
    start = np.array([5, 5, 5])
    days = morning(days=3)
    routes = plan.greedy_routes(town, start, Van(), days)
    outcome = plan.play(town, start, routes, Van(), days)
    assert list(outcome.bikes.sum(axis=1) + outcome.loads.sum(axis=1)) == [15, 15, 15]


def test_the_van_moves_what_the_target_asks_for_and_no_more_than_it_holds():
    town = city(capacity=(30, 30, 30))
    start = np.array([15, 15, 15])
    van = Van(size=8)
    outcome = plan.play(town, start, [[SOUTH, NORTH]], van, morning(), until=6)
    # South is 10 bikes over its target and the van has room for 8. At North it leaves all 8.
    assert list(outcome.moved[:, 0]) == [-8, 8]
    assert outcome.loads[0, 0] == 0


def test_an_empty_van_has_nothing_to_leave():
    town = city(capacity=(30, 30, 30))
    outcome = plan.play(town, np.array([15, 15, 15]), [[NORTH]], Van(), morning())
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
    start = np.array([5, 5, 5])
    routes = plan.greedy_routes(town, start, Van(), morning())
    assert routes[0][:2] == [SOUTH, NORTH]
    nothing = plan.play(town, start, [], Van(), morning())
    driven = plan.play(town, start, routes, Van(), morning())
    assert driven.lost[0] < nothing.lost[0]


def test_the_annealing_is_never_worse_than_where_it_started():
    town = city()
    start = np.array([5, 5, 5])
    days = morning(days=2)
    poor = [[MIDDLE, MIDDLE]]
    before = plan.play(town, start, poor, Van(), days).lost.mean()
    found = plan.anneal(town, start, poor, Van(), days, tries=300, seed=3)
    assert found.lost < before
    assert len(found.history) == 300
    assert found.history[-1] < found.history[0]
    assert found.lost == pytest.approx(
        plan.play(town, start, found.routes, Van(), days).lost.mean()
    )


def test_a_stop_the_route_does_as_well_without_is_taken_out():
    town = city()
    start = np.array([5, 5, 5])
    # Nobody rides in the morning here, so a van that goes back and forth moves nothing.
    idle = [[MIDDLE, SOUTH, MIDDLE]]
    found = plan.anneal(town, start, idle, Van(), rides((70, NORTH, MIDDLE)), tries=0)
    assert found.routes == [[]]


def test_driving_counts_a_little_when_routes_are_compared():
    town = city()
    start = np.array([5, 5, 5])
    cheap = plan.anneal(town, start, [[MIDDLE]], Van(cost_per_km=0), morning(), tries=400, seed=2)
    dear = plan.anneal(town, start, [[MIDDLE]], Van(cost_per_km=50), morning(), tries=400, seed=2)
    far, near = (plan.driven_kilometres(town, found.routes, Van()) for found in (cheap, dear))
    assert near < far


def test_a_new_stop_is_mostly_close_to_the_stops_around_it(monkeypatch):
    monkeypatch.setattr(plan, "ANYWHERE", 0.0)
    monkeypatch.setattr(plan, "CLOSE", 1)
    town = city()
    rng = np.random.default_rng(0)
    # With one close station each, a stop next to North can only be Middle.
    assert {plan._new_stop(town, [NORTH], rng) for _ in range(20)} == {MIDDLE}


def test_the_van_never_stops_twice_in_a_row_at_the_same_rack():
    town = city()
    rng = np.random.default_rng(0)
    routes = [[NORTH, SOUTH]]
    for _ in range(300):
        routes = plan._changed(routes, town, rng)
        assert all(a != b for a, b in zip(routes[0], routes[0][1:], strict=False))


def test_the_same_seed_gives_the_same_route():
    town = city()
    start = np.array([5, 5, 5])
    first = plan.anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    second = plan.anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    assert first.routes == second.routes


def test_the_trips_of_the_working_days_are_read_in_the_order_they_started(read_only_con):
    town = plan.load_city(read_only_con)
    trips = plan.load_trips(read_only_con)
    # The sample has eleven trips on its five ordinary working days.
    assert (len(trips.day), trips.count) == (11, 5)
    # The first one leaves Majorstuen at 07:10 and reaches Aker Brygge at 07:20.
    assert town.names[trips.origin[0]] == "Majorstuen"
    assert town.names[trips.destination[0]] == "Aker Brygge"
    assert (trips.day[0], trips.start[0], trips.end[0]) == (0, 8, 9)


def test_only_the_chosen_days_are_played_and_they_are_numbered_again():
    log = plan.Trips(
        day=np.array([0, 1, 1, 2]),
        start=np.array([4, 4, 4, 6]),
        origin=np.array([NORTH, NORTH, NORTH, SOUTH]),
        end=np.array([5, 5, 5, 7]),
        destination=np.array([SOUTH, SOUTH, MIDDLE, NORTH]),
        count=3,
    )
    days = log.on([1, 2], 3)
    assert days.count == 2
    assert list(days.day) == [0, 0, 1]
    # The two trips from North in the same step are first and second in the queue.
    assert list(days.queue) == [0, 1, 0]
    assert (days.starts[4], days.starts[5], days.starts[7]) == (0, 2, 3)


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
