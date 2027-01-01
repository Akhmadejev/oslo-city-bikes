"""Plan how a van should move bikes around through a working day.

The bikes drift through the day, so some racks run empty and others fill up,
and each time that happens somebody does not get a bike or a place to leave
one. A van can take bikes from the racks that fill and bring them to the ones
that drain. The question here is where it should drive, and in which order.

The working days of the season are played through again, trip by trip, in
quarters of an hour. A trip only happens if there is a bike where it starts,
and a bike that is not ridden never turns up at the other end. Where the van
goes is the route, and at each stop a simple rule says how many bikes it takes
or leaves.

Two routes are made. The first always drives to where it helps most right now.
The second starts from the first and is improved by simulated annealing, which
tries small changes to the route, keeps the ones that help, and to begin with
also some that do not, so that it does not get stuck on the first good route.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import duckdb
import numpy as np

from bysykkel.db import read_sql

FIRST_MINUTE = 5 * 60  # the day is counted from 05:00, when the night is at its quietest
STEP_MINUTES = 15
STEPS = (24 * 60 - FIRST_MINUTE) // STEP_MINUTES
EARTH_RADIUS = 6_371_000  # metres
RUSH_HOURS = ((7, 9), (15, 18))  # the same hours as the rush in the report
NEARBY = 4  # the racks close by that someone tries when the one they wanted is full
CLOSE = 12  # a new stop is mostly picked among this many stations close to the stops around it
ANYWHERE = 0.15  # the share of new stops that can be any station in the city


@dataclass(frozen=True)
class Van:
    """What the van can do. These are my own guesses, not numbers from the operator."""

    count: int = 1
    size: int = 20  # bikes
    minutes_per_stop: float = 8.0  # parking, and loading or unloading
    first_hour: int = 6
    last_hour: int = 22
    rush: float = 1.3  # how many times longer a drive takes in the rush hours
    # How many lost trips a kilometre of driving counts as when routes are compared. It is
    # small, and it is there so that a detour has to save somebody a trip to be worth it.
    cost_per_km: float = 0.2
    # These two are only used where there is no driving time from the road network.
    speed: float = 25.0  # km/h through the city
    detour: float = 1.4  # how many times longer the road is than the straight line

    def slowdown(self, minute: float) -> float:
        """How many times longer a drive takes when it starts at this minute of the day."""
        in_rush = any(first <= minute / 60 < last for first, last in RUSH_HOURS)
        return self.rush if in_rush else 1.0


@dataclass(frozen=True)
class City:
    """The stations and the trips people want to make on an ordinary working day."""

    ids: list[str]
    names: list[str]
    latitude: np.ndarray
    longitude: np.ndarray
    capacity: np.ndarray  # places in the rack, per station
    departures: np.ndarray  # average trips leaving, per step and station
    arrivals: np.ndarray  # average trips arriving, per step and station
    minutes: np.ndarray = field(repr=False)  # driving time between every two stations, no traffic
    kilometres: np.ndarray = field(repr=False)  # the distance by road
    from_roads: bool = False  # whether the driving times are from the road network or guessed

    def __len__(self) -> int:
        return len(self.ids)

    @cached_property
    def nearby(self) -> np.ndarray:
        """For every station, the closest other stations, the closest first."""
        return np.argsort(distances(self.latitude, self.longitude), axis=1)[:, 1 : NEARBY + 1]

    @cached_property
    def close(self) -> np.ndarray:
        """For every station, the stations it is quickest to drive to."""
        return np.argsort(self.minutes, axis=1)[:, 1 : CLOSE + 1]


def distances(latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    """Metres between every two stations, as the crow flies."""
    lat, lon = np.radians(latitude), np.radians(longitude)
    a = (
        np.sin((lat[:, None] - lat[None, :]) / 2) ** 2
        + np.cos(lat[:, None])
        * np.cos(lat[None, :])
        * np.sin((lon[:, None] - lon[None, :]) / 2) ** 2
    )
    return 2 * EARTH_RADIUS * np.arcsin(np.sqrt(a))


def guessed_drive(
    latitude: np.ndarray, longitude: np.ndarray, van: Van
) -> tuple[np.ndarray, np.ndarray]:
    """Driving minutes and kilometres guessed from the straight line."""
    kilometres = distances(latitude, longitude) * van.detour / 1000
    return kilometres / van.speed * 60, kilometres


def load_city(con: duckdb.DuckDBPyConnection, van: Van | None = None) -> City:
    """Read the stations and what an ordinary working day asks of them from the database.

    The driving times are the ones from the road network when they have been
    fetched. Where there is none, the time is guessed from the straight line
    with the speed and the detour of the van.
    """
    stations = con.execute(
        """
        SELECT s.station_id, s.name, s.latitude, s.longitude, c.capacity
        FROM stations AS s
        LEFT JOIN station_capacity AS c USING (station_id)
        ORDER BY s.name, s.station_id
        """
    ).fetchall()
    if not stations:
        raise ValueError("there are no stations in the database")
    known = [row[4] for row in stations if row[4] is not None]
    # A station that has been taken down since the season has no size in the list of
    # stations, so it gets the size of a typical one.
    typical = int(np.median(known)) if known else 20
    index = {row[0]: position for position, row in enumerate(stations)}
    days = con.execute(
        "SELECT count(*) FROM days WHERE day_type = 'ordinary working day'"
    ).fetchone()[0]
    departures = np.zeros((STEPS, len(stations)))
    arrivals = np.zeros((STEPS, len(stations)))
    rows = con.execute(read_sql("plan_demand"), [FIRST_MINUTE, STEP_MINUTES, STEPS - 1]).fetchall()
    for station_id, step, leaving, arriving in rows:
        if station_id in index and days:
            departures[step, index[station_id]] = leaving / days
            arrivals[step, index[station_id]] = arriving / days
    latitude = np.array([row[2] for row in stations], dtype=float)
    longitude = np.array([row[3] for row in stations], dtype=float)
    minutes, kilometres = guessed_drive(latitude, longitude, van or Van())
    has_roads = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'drive_times'"
    ).fetchone()[0]
    known = 0
    if has_roads:
        pairs = con.execute(
            "SELECT from_station_id, to_station_id, minutes, kilometres FROM drive_times "
            "WHERE minutes IS NOT NULL"
        ).fetchall()
        for come_from, go_to, drive_minutes, drive_kilometres in pairs:
            if come_from in index and go_to in index:
                minutes[index[come_from], index[go_to]] = drive_minutes
                kilometres[index[come_from], index[go_to]] = drive_kilometres
                known += 1
    return City(
        ids=[row[0] for row in stations],
        names=[row[1] for row in stations],
        latitude=latitude,
        longitude=longitude,
        capacity=np.array([row[4] if row[4] is not None else typical for row in stations]),
        departures=departures,
        arrivals=arrivals,
        minutes=minutes,
        kilometres=kilometres,
        from_roads=known > 0,
    )


def targets(city: City) -> np.ndarray:
    """How many bikes each station should have at each step to get through the rest of the day.

    From a step onwards the number of bikes swings down to a lowest point and up
    to a highest. The station needs enough bikes for the lowest and enough free
    places for the highest, and the target is in the middle of what allows both.
    """
    net = city.arrivals - city.departures
    total = np.cumsum(net, axis=0)
    before = total - net  # the change up to the start of each step
    lowest = np.minimum.accumulate(total[::-1], axis=0)[::-1] - before
    highest = np.maximum.accumulate(total[::-1], axis=0)[::-1] - before
    needs = np.maximum(0, -lowest)  # bikes needed to cover the lowest point
    room = city.capacity - np.maximum(0, highest)  # most bikes that still leave room at the highest
    return np.clip(np.rint((needs + room) / 2), 0, city.capacity).astype(int)


@dataclass(frozen=True)
class Days:
    """The trips of a number of working days, laid out so that they are quick to play through.

    The trips are sorted by the step they start in. Within a step, every trip has
    its place in the queue at its rack, so that when there are three bikes and
    five people, it is the first three who get one.
    """

    count: int  # days
    start_key: np.ndarray  # the day and the station where each trip starts, as one number
    queue: np.ndarray  # its place in the queue at that rack in that step, from 0
    day: np.ndarray  # the day of each trip
    starts: np.ndarray  # for every step, where its trips begin in the three arrays above
    by_end: np.ndarray  # the trips in the order they end
    end_key: np.ndarray  # the day and the station where each trip ends, in that order
    ends: np.ndarray  # for every step, where its trips begin in the two arrays above


@dataclass(frozen=True)
class Trips:
    """Every trip of the ordinary working days of the season, in the order they started."""

    day: np.ndarray  # which day, counted from 0
    start: np.ndarray  # the step it starts in
    origin: np.ndarray  # the station it starts at, as its place in the city
    end: np.ndarray  # the step it ends in
    destination: np.ndarray
    count: int  # how many days there are

    def on(self, chosen: list[int], stations: int) -> Days:
        """The trips of the chosen days, ready to be played through."""
        number = np.full(self.count, -1)
        number[np.asarray(chosen, dtype=int)] = np.arange(len(chosen))
        kept = number[self.day] >= 0
        day, start, origin = number[self.day[kept]], self.start[kept], self.origin[kept]
        end, destination = self.end[kept], self.destination[kept]
        # Sorted by step, then day, then station. Trips that tie stay in the order they started.
        order = np.lexsort((origin, day, start))
        day, start, origin = day[order], start[order], origin[order]
        end, destination = end[order], destination[order]
        start_key = day * stations + origin
        position = np.arange(len(start))
        new_queue = np.ones(len(start), dtype=bool)
        new_queue[1:] = (start[1:] != start[:-1]) | (start_key[1:] != start_key[:-1])
        queue = position - np.maximum.accumulate(np.where(new_queue, position, 0))
        by_end = np.argsort(end, kind="stable")
        steps = np.arange(STEPS + 1)
        return Days(
            count=len(chosen),
            start_key=start_key,
            queue=queue,
            day=day,
            starts=np.searchsorted(start, steps),
            by_end=by_end,
            end_key=(day * stations + destination)[by_end],
            ends=np.searchsorted(end[by_end], steps),
        )


def load_trips(con: duckdb.DuckDBPyConnection) -> Trips:
    """Read every trip of the ordinary working days from the database."""
    columns = con.execute(
        read_sql("plan_trips"), [FIRST_MINUTE, STEP_MINUTES, STEPS - 1]
    ).fetchnumpy()
    day, start, origin, end, destination = (
        np.asarray(columns[name]).astype(np.int64)
        for name in ("day", "start_step", "origin", "end_step", "destination")
    )
    days = con.execute(
        "SELECT count(*) FROM days WHERE day_type = 'ordinary working day'"
    ).fetchone()[0]
    return Trips(day, start, origin, end, destination, count=days)


def _arrivals(city: City, route: list[int], van: Van) -> list[float]:
    """The minute of the day when the van reaches each stop of its route.

    At every stop it spends the minutes a stop takes and then drives on, and a
    drive that starts in the rush hours takes longer.
    """
    minutes = []
    minute = van.first_hour * 60.0
    for position, station in enumerate(route):
        if position:
            minute += van.minutes_per_stop
            minute += city.minutes[route[position - 1], station] * van.slowdown(minute)
        minutes.append(minute)
    return minutes


def timetable(city: City, routes: list[list[int]], van: Van) -> list[tuple[int, int, int, int]]:
    """When each van is at each stop of its route, in the order of time.

    Each stop is (step, van, station, minute of the day).

    A stop the van cannot reach before it is done for the day is left out.
    """
    stops = []
    for number, route in enumerate(routes):
        for station, minute in zip(route, _arrivals(city, route, van), strict=True):
            if minute >= van.last_hour * 60:
                break
            stops.append((int(minute - FIRST_MINUTE) // STEP_MINUTES, number, station, int(minute)))
    return sorted(stops, key=lambda stop: stop[3])


@dataclass
class Outcome:
    lost: np.ndarray  # trips that could not be made as they were, per day
    moved: np.ndarray  # bikes left at each stop (negative when taken away), per stop and day
    bikes: np.ndarray  # bikes at each station where the run ended, per day
    loads: np.ndarray  # bikes on each van where the run ended, per day
    # Only when the run is asked to keep every step, which the animation needs:
    bikes_by_step: np.ndarray | None = None  # per step, day and station
    lost_by_step: np.ndarray | None = None  # trips lost so far, per step and day


def play(
    city: City,
    start: np.ndarray,
    routes: list[list[int]],
    van: Van,
    days: Days,
    wanted: np.ndarray | None = None,
    until: int = STEPS,
    keep_steps: bool = False,
) -> Outcome:
    """Play through the days and count the trips that could not be made as they were.

    A trip is lost when there is no bike at the rack where it starts, and then it
    never reaches the other end either. It also counts as lost when the rack where
    it ends is full, and then the bike is left at the closest rack with room.
    At a stop the van brings the station as close to its target as its load allows.
    """
    wanted = targets(city) if wanted is None else wanted
    stops = timetable(city, routes, van)
    stations = len(city)
    capacity = city.capacity.astype(np.int64)
    bikes = np.tile(start.astype(np.int64), (days.count, 1))
    flat = bikes.reshape(-1)  # the same numbers in one long row, by day and then station
    riding = np.zeros(len(days.day), dtype=bool)  # the trips that got a bike
    loads = np.zeros((days.count, max(len(routes), 1)), dtype=np.int64)
    lost = np.zeros(days.count, dtype=np.int64)
    moved = np.zeros((len(stops), days.count), dtype=np.int64)
    bikes_by_step = np.zeros((until, days.count, stations), dtype=np.int64) if keep_steps else None
    lost_by_step = np.zeros((until, days.count), dtype=np.int64) if keep_steps else None
    next_stop = 0
    for step in range(until):
        first, last = days.starts[step], days.starts[step + 1]
        if last > first:
            key = days.start_key[first:last]
            gets_a_bike = days.queue[first:last] < flat[key]
            flat -= np.bincount(key[gets_a_bike], minlength=flat.size)
            lost += np.bincount(days.day[first:last][~gets_a_bike], minlength=days.count)
            riding[first:last] = gets_a_bike
        first, last = days.ends[step], days.ends[step + 1]
        if last > first:
            key = days.end_key[first:last][riding[days.by_end[first:last]]]
            arriving = np.bincount(key, minlength=flat.size).reshape(bikes.shape)
            no_room = arriving - np.minimum(arriving, np.maximum(capacity - bikes, 0))
            bikes += arriving - no_room
            day, station = np.nonzero(no_room)
            if len(day):
                left = no_room[day, station]
                lost += np.bincount(day, weights=left, minlength=days.count).astype(np.int64)
                for closest in city.nearby.T:
                    there = day * stations + closest[station]
                    room = np.maximum(capacity[closest[station]] - flat[there], 0)
                    parked = np.minimum(left, room)
                    np.add.at(flat, there, parked)
                    left = left - parked
                    if not left.any():
                        break
                # With no room anywhere close, the bike is left beside the rack it came to.
                np.add.at(flat, day * stations + station, left)
        while next_stop < len(stops) and stops[next_stop][0] == step:
            _, number, station, _ = stops[next_stop]
            missing = wanted[step, station] - bikes[:, station]
            change = np.where(
                missing > 0,
                np.minimum(missing, loads[:, number]),
                -np.minimum(-missing, van.size - loads[:, number]),
            )
            bikes[:, station] += change
            loads[:, number] -= change
            moved[next_stop] = change
            next_stop += 1
        if keep_steps:
            bikes_by_step[step], lost_by_step[step] = bikes, lost
    return Outcome(lost, moved, bikes, loads, bikes_by_step, lost_by_step)


def greedy_routes(city: City, start: np.ndarray, van: Van, days: Days) -> list[list[int]]:
    """Routes where each van always drives to the stop that helps most right now.

    The days are played up to where the van is, and it looks at the average of
    them. For every station it could go to, the bikes it could move there are
    divided by the minutes it takes, and the best one wins. When nothing is
    worth the drive the van waits a quarter of an hour.
    """
    wanted = targets(city)
    routes: list[list[int]] = [[] for _ in range(van.count)]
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
        free_at[number] = _arrivals(city, routes[number], van)[-1]
    return routes


def driven_kilometres(city: City, routes: list[list[int]], van: Van) -> float:
    """How far the vans drive between the stops they reach before they are done for the day."""
    total = 0.0
    for number in range(len(routes)):
        reached = [stop[2] for stop in timetable(city, routes, van) if stop[1] == number]
        total += sum(city.kilometres[a, b] for a, b in zip(reached, reached[1:], strict=False))
    return float(total)


def _once_in_a_row(route: list[int]) -> list[int]:
    """The route without a stop at the rack the van is already at."""
    return [
        station for place, station in enumerate(route) if not place or station != route[place - 1]
    ]


def _new_stop(city: City, around: list[int], rng: np.random.Generator) -> int:
    """A station for a new stop, mostly one that is close to the stops around it."""
    if not around or rng.random() < ANYWHERE:
        return int(rng.integers(len(city)))
    return int(rng.choice(city.close[around[rng.integers(len(around))]]))


def _changed(routes: list[list[int]], city: City, rng: np.random.Generator) -> list[list[int]]:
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
    routes: list[list[int]]  # the best routes that were found
    lost: float  # trips lost per day with them, on the days the search looked at
    history: list[float]  # the trips lost with the best routes so far, for every try


def anneal(
    city: City,
    start: np.ndarray,
    routes: list[list[int]],
    van: Van,
    days: Days,
    tries: int = 12_000,
    seed: int = 1,
    warm: float = 1.0,
    cold: float = 0.02,
) -> Search:
    """Improve the routes by simulated annealing.

    Each try makes one small change. A change for the better is always kept.
    One for the worse is kept now and then, often while the search is warm and
    almost never when it has cooled. warm and cold are how many lost trips a
    worse route is easily forgiven at the start and at the end.

    Routes are compared on the trips they lose, and the kilometres they drive
    count a little too. At the end every stop that the route does just as well
    without is taken out.
    """
    rng = np.random.default_rng(seed)
    wanted = targets(city)

    def judge(candidate: list[list[int]]) -> tuple[float, float]:
        """What a set of routes costs, and the trips it loses."""
        lost = float(play(city, start, candidate, van, days, wanted).lost.mean())
        return lost + van.cost_per_km * driven_kilometres(city, candidate, van), lost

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
    for number in range(len(best)):
        for place in reversed(range(len(best[number]))):
            if place >= len(best[number]):
                continue
            shorter = [list(route) for route in best]
            shorter[number].pop(place)
            shorter[number] = _once_in_a_row(shorter[number])
            cost, lost = judge(shorter)
            if cost <= best_cost:
                best, best_cost, best_lost = shorter, cost, lost
    return Search(best, best_lost, history)


def starting_bikes(city: City, start: str, path_base: Path | None = None) -> np.ndarray:
    """How many bikes each station has when the day begins.

    start is "half" for every rack half full, "ready" for every rack at what it
    needs for the day ahead, or the path of a CSV file with the columns station
    and bikes. A station that is not in the file starts half full.
    """
    half = city.capacity // 2
    if start == "half":
        return half
    if start == "ready":
        return targets(city)[0]
    path = Path(start) if path_base is None else path_base / start
    if not path.exists():
        raise ValueError(f'the start has to be "half", "ready" or a CSV file, and {start} is none')
    by_name = {name.casefold(): position for position, name in enumerate(city.names)}
    bikes = half.copy()
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            name = row["station"].strip().casefold()
            if name not in by_name:
                raise ValueError(f"the file names a station that is not there: {row['station']}")
            position = by_name[name]
            bikes[position] = min(max(int(row["bikes"]), 0), city.capacity[position])
    return bikes
