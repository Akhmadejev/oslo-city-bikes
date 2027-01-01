"""The ways of finding a route are tried on the made-up town in town.py."""

import numpy as np
import pytest

from bysykkel import plan, routes
from bysykkel.plan import Van
from town import MIDDLE, NORTH, SOUTH, city, morning, rides


def test_the_fixed_round_goes_between_the_rack_that_gains_and_the_one_that_loses():
    town = city()
    (route,) = routes.fixed_round(town, Van())
    # South gains bikes and North loses them, so the round is South, North, South, North.
    assert route[:4] == [SOUTH, NORTH, SOUTH, NORTH]
    nothing = plan.play(town, np.array([5, 5, 5]), [], Van(), morning())
    driven = plan.play(town, np.array([5, 5, 5]), [route], Van(), morning())
    assert driven.lost[0] < nothing.lost[0]


def test_the_fixed_round_takes_two_of_a_kind_and_always_the_closest():
    # Five racks in a row. The two in the south gain bikes and the two in the north lose them.
    arrivals, departures = np.zeros((plan.STEPS, 5)), np.zeros((plan.STEPS, 5))
    arrivals[10, [0, 1]] = [5, 9]
    departures[10, [3, 4]] = [4, 8]
    latitude, longitude = 59.90 + 0.01 * np.arange(5), np.full(5, 10.75)
    minutes, kilometres = plan.guessed_drive(latitude, longitude, Van())
    row = plan.City(
        ids=list("abcde"),
        names=list("ABCDE"),
        latitude=latitude,
        longitude=longitude,
        capacity=np.full(5, 20),
        departures=departures,
        arrivals=arrivals,
        minutes=minutes,
        kilometres=kilometres,
    )
    (route,) = routes.fixed_round(row, Van())
    # It starts where most bikes pile up, takes the other full rack on the way north,
    # and then the closest of the two that drain before the one furthest away.
    assert route[:5] == [1, 0, 3, 4, 1]


def test_several_vans_share_the_fixed_round():
    town = city()
    first, second = routes.fixed_round(town, Van(count=2))
    # There is only one rack of each kind here, so the second van has nothing to do.
    assert first[:2] == [SOUTH, NORTH]
    assert second == []


def test_no_bike_is_made_or_lost_on_the_way():
    town = city()
    start = np.array([5, 5, 5])
    days = morning(days=3)
    greedy = routes.greedy_routes(town, start, Van(), days)
    outcome = plan.play(town, start, greedy, Van(), days)
    assert list(outcome.bikes.sum(axis=1) + outcome.loads.sum(axis=1)) == [15, 15, 15]


def test_the_greedy_van_takes_bikes_where_they_pile_up_and_brings_them_back():
    town = city()
    start = np.array([5, 5, 5])
    greedy = routes.greedy_routes(town, start, Van(), morning())
    assert greedy[0][:2] == [SOUTH, NORTH]
    nothing = plan.play(town, start, [], Van(), morning())
    driven = plan.play(town, start, greedy, Van(), morning())
    assert driven.lost[0] < nothing.lost[0]


def test_the_annealing_is_never_worse_than_where_it_started():
    town = city()
    start = np.array([5, 5, 5])
    days = morning(days=2)
    poor = [[MIDDLE, MIDDLE]]
    before = plan.play(town, start, poor, Van(), days).lost.mean()
    found = routes.anneal(town, start, poor, Van(), days, tries=300, seed=3)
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
    found = routes.anneal(town, start, idle, Van(), rides((70, NORTH, MIDDLE)), tries=0)
    assert found.routes == [[]]


def test_driving_counts_a_little_when_routes_are_compared():
    town = city()
    start = np.array([5, 5, 5])
    cheap = routes.anneal(town, start, [[MIDDLE]], Van(cost_per_km=0), morning(), tries=400, seed=2)
    dear = routes.anneal(town, start, [[MIDDLE]], Van(cost_per_km=50), morning(), tries=400, seed=2)
    far, near = (plan.driven_kilometres(town, found.routes, Van()) for found in (cheap, dear))
    assert near < far


def test_a_new_stop_is_mostly_close_to_the_stops_around_it(monkeypatch):
    monkeypatch.setattr(routes, "ANYWHERE", 0.0)
    monkeypatch.setattr(routes, "CLOSE", 1)
    town = city()
    rng = np.random.default_rng(0)
    # With one close station each, a stop next to North can only be Middle.
    assert {routes._new_stop(town, [NORTH], rng) for _ in range(20)} == {MIDDLE}


def test_the_van_never_stops_twice_in_a_row_at_the_same_rack():
    town = city()
    rng = np.random.default_rng(0)
    changed = [[NORTH, SOUTH]]
    for _ in range(300):
        changed = routes._changed(changed, town, rng)
        assert all(a != b for a, b in zip(changed[0], changed[0][1:], strict=False))


def test_the_same_seed_gives_the_same_route():
    town = city()
    start = np.array([5, 5, 5])
    first = routes.anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    second = routes.anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    assert first.routes == second.routes


def test_the_quantum_annealing_is_never_worse_than_where_it_started():
    town = city()
    start = np.array([5, 5, 5])
    days = morning(days=2)
    poor = [[MIDDLE, SOUTH]]
    before = plan.play(town, start, poor, Van(), days).lost.mean()
    found = routes.quantum_anneal(town, start, poor, Van(), days, tries=300, seed=3)
    assert found.lost < before
    assert len(found.history) == 300
    assert found.lost == pytest.approx(
        plan.play(town, start, found.routes, Van(), days).lost.mean()
    )


def test_the_quantum_annealing_gives_the_same_route_for_the_same_seed():
    town = city()
    start = np.array([5, 5, 5])
    first = routes.quantum_anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    second = routes.quantum_anneal(town, start, [[MIDDLE]], Van(), morning(), tries=200, seed=7)
    assert first.routes == second.routes


def test_the_legs_of_a_route_are_the_drives_between_its_stops():
    assert routes._legs([[NORTH, SOUTH, MIDDLE], [SOUTH]]) == {
        (0, NORTH, SOUTH),
        (0, SOUTH, MIDDLE),
    }
