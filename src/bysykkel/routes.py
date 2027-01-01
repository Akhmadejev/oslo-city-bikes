"""Four ways of finding a route for the van, from the simple to the thorough.

The fixed round is the same every day and needs no thinking. The greedy van
always drives to where it helps most right now. The two searches start from
the greedy route and try to improve the whole day at once: simulated annealing,
and simulated quantum annealing, which is the same idea with several copies of
the route that are slowly pulled together. Both run on an ordinary computer.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from bysykkel.plan import (
    FIRST_MINUTE,
    STEP_MINUTES,
    STEPS,
    City,
    Days,
    Van,
    arrival_minutes,
    driven_kilometres,
    play,
    targets,
)

# The fixed round goes to this many racks of each kind, and to this many of the same kind
# before it turns. I tried 5 to 20 racks and 1 to 3 in a row. Fewer in a row drives a quarter
# further, more in a row loses more trips, and with two in a row ten racks lost the fewest.
ROUND = 10
IN_A_ROW = 2
# A new stop is mostly picked among this many stations close to the stops around it. For most
# racks the twelve closest are within two or three minutes of driving.
CLOSE = 12
# The share of new stops that can be any station in the city. It is a guess: often enough
# that the van can end up across town when that pays, seldom enough that most changes are small.
ANYWHERE = 0.15
# How many routes a search tries. The searches have flattened out by then, which the figure
# of the searches in the plan shows.
TRIES = 12_000

Routes = list[list[int]]  # for every van, the stations it stops at, in order


def fixed_round(city: City, van: Van) -> Routes:
    """The same round every day, which is what I would plan from the first map alone.

    The round is between the racks that gain most bikes through the day and the
    ones that lose most. The van takes bikes at two racks that gain, then leaves
    them at two that lose, and so on, always driving to the closest rack of the
    right kind that it has not been to yet. When it has been to all of them it
    starts again. With several vans they share the racks between them.
    """
    change = (city.arrivals - city.departures).sum(axis=0)
    gains = [int(station) for station in np.argsort(-change)[:ROUND] if change[station] > 0]
    loses = [int(station) for station in np.argsort(change)[:ROUND] if change[station] < 0]
    routes = []
    for number in range(van.count):
        kinds = gains[number :: van.count], loses[number :: van.count]
        one_round, kind, in_a_row = kinds[0][:1], 0, 1
        while kinds[0] and kinds[1] and len(one_round) < len(kinds[0]) + len(kinds[1]):
            left = [station for station in kinds[kind] if station not in one_round]
            if in_a_row >= IN_A_ROW or not left:
                kind, in_a_row = 1 - kind, 0
                continue
            one_round.append(min(left, key=lambda station: city.minutes[one_round[-1], station]))
            in_a_row += 1
        # More rounds than any van gets through in a day. The timetable drops what does not fit.
        routes.append(one_round * STEPS if len(one_round) > 1 else [])
    return routes


def greedy_routes(city: City, start: np.ndarray, van: Van, days: Days) -> Routes:
    """Routes where each van always drives to the stop that helps most right now.

    The days are played up to where the van is, and it looks at the average of
    them. For every station it could go to, the bikes it could move there are
    divided by the minutes it takes, and the best one wins. When nothing is
    worth the drive the van waits a quarter of an hour.
    """
    wanted = targets(city)
    routes: Routes = [[] for _ in range(van.count)]
    free_at = [van.first_hour * 60.0] * van.count
    while min(free_at) < van.last_hour * 60:
        number = free_at.index(min(free_at))
        step = min(int(free_at[number] - FIRST_MINUTE) // STEP_MINUTES, STEPS - 1)
        now = play(city, start, routes, van, days, wanted, until=step)
        missing = wanted[step] - now.bikes.mean(axis=0)
        load = now.loads[:, number].mean()
        can_move = np.where(
            missing > 0, np.minimum(missing, load), np.minimum(-missing, van.size - load)
        )
        if routes[number]:
            here = routes[number][-1]
            leaves = free_at[number] + van.minutes_per_stop
            minutes = van.minutes_per_stop + city.minutes[here] * van.slowdown(leaves)
            can_move[here] = 0
        else:
            minutes = np.full(len(city), van.minutes_per_stop)
        for other in range(van.count):  # two vans should not head for the same station
            if other != number and routes[other]:
                can_move[routes[other][-1]] = 0
        best = int(np.argmax(can_move / minutes))
        if can_move[best] < 1:
            free_at[number] += STEP_MINUTES
            continue
        free_at[number] += minutes[best] if routes[number] else 0.0
        if free_at[number] >= van.last_hour * 60:
            break
        routes[number].append(best)
        # The times are kept in step with the timetable, which is what the stops are played by.
        free_at[number] = arrival_minutes(city, routes[number], van)[-1]
    return routes


def _once_in_a_row(route: list[int]) -> list[int]:
    """The route without a stop at the rack the van is already at."""
    return [
        station for place, station in enumerate(route) if not place or station != route[place - 1]
    ]


def _new_stop(city: City, around: list[int], rng: np.random.Generator) -> int:
    """A station for a new stop, mostly one that is quick to drive to from the stops around it."""
    if not around or rng.random() < ANYWHERE:
        return int(rng.integers(len(city)))
    return int(rng.choice(city.quickest[around[rng.integers(len(around))], :CLOSE]))


def _changed(routes: Routes, city: City, rng: np.random.Generator) -> Routes:
    """A copy of the routes with one small change to one of them."""
    routes = [list(route) for route in routes]
    route = routes[rng.integers(len(routes))]
    kind = rng.integers(5) if len(route) >= 2 else 0
    if kind == 0:  # a new stop
        place = int(rng.integers(len(route) + 1))
        route.insert(place, _new_stop(city, route[max(place - 1, 0) : place + 1], rng))
    elif kind == 1:  # one stop less
        route.pop(rng.integers(len(route)))
    elif kind == 2:  # another station at a stop
        place = int(rng.integers(len(route)))
        route[place] = _new_stop(city, route[max(place - 1, 0) : place + 2], rng)
    elif kind == 3:  # two stops change places
        first, second = rng.integers(len(route), size=2)
        route[first], route[second] = route[second], route[first]
    else:  # a stretch of the route is driven the other way
        first, second = sorted(rng.integers(len(route) + 1, size=2))
        route[first:second] = route[first:second][::-1]
    route[:] = _once_in_a_row(route)
    return routes


@dataclass
class Search:
    routes: Routes  # the best routes that were found
    lost: float  # trips lost per day with them, on the days the search looked at
    history: list[float]  # the trips lost with the best routes so far, for every try


Judge = Callable[[Routes], tuple[float, float]]


def _judge(city: City, start: np.ndarray, van: Van, days: Days) -> Judge:
    """A function that says what a set of routes costs, and the trips it loses.

    Routes are compared on the trips they lose, and the kilometres they drive
    count a little too.
    """
    wanted = targets(city)

    def judge(routes: Routes) -> tuple[float, float]:
        lost = float(play(city, start, routes, van, days, wanted).lost.mean())
        return lost + van.cost_per_km * driven_kilometres(city, routes, van), lost

    return judge


def _without_idle_stops(routes: Routes, judge: Judge) -> tuple[Routes, float]:
    """Take out every stop that the routes do just as well without, and say what they lose then."""
    cost, lost = judge(routes)
    for number in range(len(routes)):
        for place in reversed(range(len(routes[number]))):
            if place >= len(routes[number]):
                continue
            shorter = [list(route) for route in routes]
            shorter[number].pop(place)
            shorter[number] = _once_in_a_row(shorter[number])
            shorter_cost, shorter_lost = judge(shorter)
            if shorter_cost <= cost:
                routes, cost, lost = shorter, shorter_cost, shorter_lost
    return routes, lost


def anneal(
    city: City,
    start: np.ndarray,
    routes: Routes,
    van: Van,
    days: Days,
    tries: int = TRIES,
    seed: int = 1,
    warm: float = 1.0,
    cold: float = 0.02,
) -> Search:
    """Improve the routes by simulated annealing.

    Each try makes one small change. A change for the better is always kept.
    One for the worse is kept now and then, often while the search is warm and
    almost never when it has cooled. warm and cold are how many lost trips a
    worse route is easily forgiven at the start and at the end. One trip is
    about what a single change is worth, and a fiftieth of a trip is next to
    nothing.
    """
    rng = np.random.default_rng(seed)
    judge = _judge(city, start, van, days)
    current, (current_cost, current_lost) = routes, judge(routes)
    best, best_cost, best_lost = current, current_cost, current_lost
    history = []
    for attempt in range(tries):
        temperature = warm * (cold / warm) ** (attempt / max(tries - 1, 1))
        candidate = _changed(current, city, rng)
        candidate_cost, candidate_lost = judge(candidate)
        worse_by = candidate_cost - current_cost
        if worse_by <= 0 or rng.random() < math.exp(-worse_by / temperature):
            current, current_cost = candidate, candidate_cost
            if current_cost < best_cost:
                best, best_cost, best_lost = current, current_cost, candidate_lost
        history.append(best_lost)
    best, best_lost = _without_idle_stops(best, judge)
    return Search(best, best_lost, history)


def _legs(routes: Routes) -> set[tuple[int, int, int]]:
    """Every drive in the routes, as the van and the two stations it goes between."""
    return {
        (number, here, there)
        for number, route in enumerate(routes)
        for here, there in zip(route, route[1:], strict=False)
    }


def quantum_anneal(
    city: City,
    start: np.ndarray,
    routes: Routes,
    van: Van,
    days: Days,
    tries: int = TRIES,
    seed: int = 1,
    copies: int = 4,
    warmth: float = 0.15,
    field: tuple[float, float] = (2.0, 0.05),
) -> Search:
    """Improve the routes by simulated quantum annealing.

    A quantum annealer would hold many routes at once and let them settle into
    a good one as a field is turned down. On an ordinary computer that is
    imitated with a few copies of the route side by side (path-integral Monte
    Carlo). Each try changes one copy, at a steady warmth. What is turned down
    is the field: while it is strong the copies go their own ways, and as it
    weakens, copies next to each other are pulled harder towards driving the
    same legs, until they agree. The pull lets a copy be dragged out of a route
    that is only good compared with its closest changes.

    It gets the same number of tries as the ordinary annealing, so the two can
    be compared. The copies, the warmth and the field are picked by trying a
    few: more copies and more warmth did worse, since each copy then gets too
    few of the tries.
    """
    rng = np.random.default_rng(seed)
    judge = _judge(city, start, van, days)
    first_cost, first_lost = judge(routes)
    state, costs, legs = [routes] * copies, [first_cost] * copies, [_legs(routes)] * copies
    best, best_cost, best_lost = routes, first_cost, first_lost
    temperature = warmth / copies
    history = []
    for attempt in range(tries):
        strength = field[0] + (field[1] - field[0]) * attempt / max(tries - 1, 1)
        pull = -(warmth / 2) * math.log(math.tanh(strength))
        copy = int(rng.integers(copies))
        beside = legs[copy - 1], legs[(copy + 1) % copies]
        candidate = _changed(state[copy], city, rng)
        candidate_cost, candidate_lost = judge(candidate)
        candidate_legs = _legs(candidate)
        shared_before = sum(len(legs[copy] & other) for other in beside)
        shared_after = sum(len(candidate_legs & other) for other in beside)
        worse_by = (candidate_cost - costs[copy]) / copies - pull * (shared_after - shared_before)
        if worse_by <= 0 or rng.random() < math.exp(-worse_by / temperature):
            state[copy], costs[copy], legs[copy] = candidate, candidate_cost, candidate_legs
            if candidate_cost < best_cost:
                best, best_cost, best_lost = candidate, candidate_cost, candidate_lost
        history.append(best_lost)
    best, best_lost = _without_idle_stops(best, judge)
    return Search(best, best_lost, history)
