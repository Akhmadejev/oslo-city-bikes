"""Make a plan for the van and write it down: the numbers, the stops, two figures and a film."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
from matplotlib.figure import Figure

from bysykkel import plan, roads, routes
from bysykkel.animation import SECONDS, Film, film_frames, save_gif
from bysykkel.basemap import Basemap, read_basemap
from bysykkel.figures import route_map_figure, save_map, search_figure

# The searches look at a third of the working days, picked at random. Every try plays all of
# them through, so fewer days gives more tries in the same time, and a third is still enough
# to hold both quiet and busy days. The routes are compared on the other two thirds, which
# no search has seen.
SEARCH_SHARE = 1 / 3
STOPS_SHOWN = (
    12  # the stops in the report, which is about the first two hours; the rest are in the csv
)


@dataclass
class Way:
    """One way of moving the bikes, and how it did.

    A search can be run several times with different random numbers. The
    numbers are then the average of the runs, and the routes are from the run
    that did best on the days the searches looked at.
    """

    name: str
    routes: routes.Routes
    lost: float  # trips lost per day, on the days no search has seen
    kilometres: float  # driven in a day
    stops: float
    bikes: float  # bikes it typically moves in a day
    seen_lost: float  # trips lost with the routes, on the days the searches looked at
    route_lost: float  # the same on the days no search has seen
    route_kilometres: float
    lowest: float | None = None  # the best and the worst run, when there are several
    highest: float | None = None
    histories: list[list[float]] | None = None  # for a search, the best so far for every try


@dataclass
class Plan:
    city: plan.City
    van: plan.Van
    start: str
    wanted_trips: float  # trips people want to make on a working day
    ways: list[Way]  # no van first, then the simple ways, then the searches
    best: Way  # the one the plan follows, which did best on the days the searches looked at
    runs: int  # how many times each search was run
    stops: list[dict]  # its stops: time, van, station, bikes left there (or taken)
    search_days: int  # how many working days the searches looked at
    test_days: int  # how many the ways are compared on
    film: Film  # one of the test days, step by step, for the animation

    @property
    def nothing(self) -> Way:
        return self.ways[0]


def make_plan(
    con: duckdb.DuckDBPyConnection,
    start: str = "half",
    van: plan.Van | None = None,
    tries: int = routes.TRIES,
    seed: int = 1,
    runs: int = 1,
) -> Plan:
    """Find routes in four ways and compare them on days that no search has seen.

    runs is how many times each of the two searches is run, every time with other random numbers.
    """
    van = van or plan.Van()
    city = plan.load_city(con, van)
    bikes = plan.starting_bikes(city, start)
    wanted = plan.targets(city)
    trips = plan.load_trips(con)
    if trips.count == 0:
        raise ValueError("there are no ordinary working days in the database")
    order = np.random.default_rng(seed).permutation(trips.count)
    looked_at = max(round(trips.count * SEARCH_SHARE), 1)
    search_ids = sorted(order[:looked_at])
    test_ids = sorted(order[looked_at:]) or search_ids
    search = trips.on(search_ids, len(city))
    test = trips.on(test_ids, len(city))

    def measured(found: routes.Routes) -> dict:
        outcome = plan.play(city, bikes, found, van, test, wanted)
        typical = np.rint(np.median(outcome.moved, axis=1)) if len(outcome.moved) else np.zeros(0)
        return {
            "routes": found,
            "lost": float(outcome.lost.mean()),
            "seen_lost": float(plan.play(city, bikes, found, van, search, wanted).lost.mean()),
            "kilometres": plan.driven_kilometres(city, found, van),
            "stops": len(plan.timetable(city, found, van)),
            "bikes": int(np.abs(typical).sum() // 2),
        }

    def way(name: str, found: list[routes.Routes], histories: list | None = None) -> Way:
        each = [measured(one) for one in found]
        best_run = min(each, key=lambda run: run["seen_lost"] + van.cost_per_km * run["kilometres"])
        lost = [run["lost"] for run in each]
        return Way(
            name=name,
            routes=best_run["routes"],
            lost=float(np.mean(lost)),
            kilometres=float(np.mean([run["kilometres"] for run in each])),
            stops=float(np.mean([run["stops"] for run in each])),
            bikes=float(np.mean([run["bikes"] for run in each])),
            seen_lost=best_run["seen_lost"],
            route_lost=best_run["lost"],
            route_kilometres=best_run["kilometres"],
            lowest=min(lost) if len(each) > 1 else None,
            highest=max(lost) if len(each) > 1 else None,
            histories=histories,
        )

    greedy = routes.greedy_routes(city, bikes, van, search)
    searches = {
        "Simulated annealing": routes.anneal,
        "Simulated quantum annealing": routes.quantum_anneal,
    }
    found = {
        name: [
            search_for(city, bikes, greedy, van, search, tries=tries, seed=seed + run)
            for run in range(max(runs, 1))
        ]
        for name, search_for in searches.items()
    }
    ways = [
        way("Nobody moves any bikes", [[]]),
        way("The same round every day", [routes.fixed_round(city, van)]),
        way("Always to where it helps most right now", [greedy]),
        *(
            way(name, [one.routes for one in results], [one.history for one in results])
            for name, results in found.items()
        ),
    ]
    # The plan follows the way that did best on the days the searches looked at, so that
    # the days it is tested on have no say in which one is picked.
    best = min(ways[1:], key=lambda one: one.seen_lost + van.cost_per_km * one.route_kilometres)

    timetable = plan.timetable(city, best.routes, van)
    moved = plan.play(city, bikes, best.routes, van, test, wanted).moved
    typical = np.rint(np.median(moved, axis=1)).astype(int) if len(moved) else []
    stops = [
        {
            "time": f"{minute // 60:02d}:{minute % 60:02d}",
            "van": number + 1,
            "station": city.names[station],
            "bikes": int(bikes_left),
            "latitude": float(city.latitude[station]),
            "longitude": float(city.longitude[station]),
        }
        for (_, number, station, minute), bikes_left in zip(timetable, typical, strict=True)
    ]
    # The film shows the test day with the middle number of trips, neither quiet nor busy.
    busy = np.bincount(trips.day, minlength=trips.count)[test_ids]
    one_day = trips.on([test_ids[int(np.argsort(busy)[len(busy) // 2])]], len(city))
    watched = plan.play(city, bikes, best.routes, van, one_day, wanted, keep_steps=True)
    without = plan.play(city, bikes, [], van, one_day, wanted, keep_steps=True)
    film = Film(
        stations=[
            {"latitude": float(latitude), "longitude": float(longitude), "capacity": int(size)}
            for latitude, longitude, size in zip(
                city.latitude, city.longitude, city.capacity, strict=True
            )
        ],
        bikes=watched.bikes_by_step[:, 0],
        lost=watched.lost_by_step[:, 0],
        lost_without=without.lost_by_step[:, 0],
        routes=[
            [
                (minute, float(city.latitude[station]), float(city.longitude[station]))
                for _, number, station, minute in timetable
                if number == this_van
            ]
            for this_van in range(van.count)
        ],
        first_minute=plan.FIRST_MINUTE,
        step_minutes=plan.STEP_MINUTES,
        from_minute=van.first_hour * 60,
        to_minute=van.last_hour * 60,
        minutes_per_stop=van.minutes_per_stop,
    )
    return Plan(
        city=city,
        van=van,
        start=start,
        wanted_trips=float(city.departures.sum()),
        ways=ways,
        best=best,
        runs=max(runs, 1),
        stops=stops,
        search_days=len(search_ids),
        test_days=len(test_ids),
        film=film,
    )


def _start_in_words(start: str) -> str:
    if start == "half":
        return "every rack half full"
    if start == "ready":
        return "every rack holding what it needs for the day ahead"
    return f"the bikes in `{Path(start).name}`"


def _driving_in_words(made: Plan) -> str:
    van = made.van
    rush = " and ".join(f"{first:02d} to {last:02d}" for first, last in plan.RUSH_HOURS)
    slower = f"A drive takes {van.rush - 1:.0%} longer in the rush hours, {rush}, which is a guess."
    if made.city.from_roads:
        return f"The driving times are from the road network, without traffic. {slower}"
    return (
        f"The driving times are guessed, at {van.speed:g} km/h on a road that is "
        f"{van.detour - 1:.0%} longer than the straight line. {slower}"
    )


def _saved(way: Way, nothing: float) -> float:
    """The share of the lost trips that a way takes away."""
    return 1 - way.lost / nothing if nothing else 0.0


def _seen_and_unseen(made: Plan) -> list[str]:
    """How much the route helps on the days the searches looked at, and on the days they did not."""
    nothing = made.nothing
    seen = 1 - made.best.seen_lost / nothing.seen_lost if nothing.seen_lost else 0.0
    unseen = 1 - made.best.route_lost / nothing.lost if nothing.lost else 0.0
    lines = [
        f"On the {made.search_days} days the searches looked at, the route takes away {seen:.0%} "
        f"of the lost trips, and on the days they had not seen it takes away {unseen:.0%}."
    ]
    if unseen < seen and made.best.histories:
        lines.append("So a little of what the search found only fits the days it looked at.")
    return lines


def _row(way: Way, nothing: float) -> str:
    """One way as a row of the table."""
    lost = f"{way.lost:,.0f}"
    if way.lowest is not None:
        lost += f" ({way.lowest:,.0f} to {way.highest:,.0f})"
    per_km = (nothing - way.lost) / way.kilometres if way.kilometres else 0.0
    return (
        f"| {way.name} | {lost} | {_saved(way, nothing):.0%} | {way.kilometres:,.0f} "
        f"| {per_km:.1f} | {way.stops:.0f} | {way.bikes:.0f} |"
    )


def _about_the_runs(made: Plan) -> list[str]:
    if made.runs == 1:
        return []
    return [
        f"Each of the two searches was run {made.runs} times with different random numbers. "
        "Their rows have the average of the runs, with the best and the worst run in brackets.",
    ]


def _bikes_in_words(bikes: int) -> str:
    if bikes > 0:
        return f"leaves {bikes}"
    return f"takes {-bikes}" if bikes < 0 else "stops only on some days"


def route_figure(made: Plan, basemap: Basemap | None = None) -> Figure:
    """The map of where the van takes bikes and where it leaves them."""
    taken = dict.fromkeys(made.city.names, 0)
    for stop in made.stops:
        taken[stop["station"]] -= stop["bikes"]
    stations = [
        {
            "station_id": station_id,
            "name": name,
            "latitude": float(latitude),
            "longitude": float(longitude),
            "net_outflow_per_day": taken[name],
        }
        for station_id, name, latitude, longitude in zip(
            made.city.ids, made.city.names, made.city.latitude, made.city.longitude, strict=True
        )
    ]
    # The names go on the stations the van takes most from and leaves most at.
    stations.sort(key=lambda row: -row["net_outflow_per_day"])
    film = made.film
    legs = []
    for number, route in enumerate(film.routes):
        for stop, (minute, latitude, longitude) in enumerate(route[:-1]):
            along = film.roads[number][stop] if film.roads else []
            # Without the roads a drive is a straight line to the next stop.
            along = along if len(along) >= 2 else [(latitude, longitude), route[stop + 1][1:]]
            legs.append((minute + film.minutes_per_stop, along))
    credit = roads.ATTRIBUTION if film.roads else ""
    return route_map_figure(stations, legs, basemap, credit)


def write_plan(
    made: Plan, out_dir: Path, map_dir: Path | None = None, film_seconds: float = SECONDS
) -> Path:
    """Write plan.md, plan.csv, the two figures and the film, and return the path of plan.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    van = made.van
    with (out_dir / "plan.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, ["time", "van", "station", "bikes"], extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(made.stops)

    basemap = read_basemap(map_dir) if map_dir is not None else None
    save_map(route_figure(made, basemap), out_dir / "plan_map.png")
    save_gif(film_frames(made.film, basemap, film_seconds), out_dir / "plan.gif")
    histories = {way.name: way.histories for way in made.ways if way.histories}
    greedy = made.ways[2]
    search_figure(histories, made.nothing.seen_lost, greedy.seen_lost, made.search_days).savefig(
        out_dir / "plan_search.png", dpi=150
    )

    vans = "is one van" if van.count == 1 else f"are {van.count} vans"
    lines = [
        "# A plan for the van",
        "",
        f"The day starts with {_start_in_words(made.start)}, and there {vans} with room for "
        f"{van.size} bikes, driving from {van.first_hour:02d}:00 to {van.last_hour:02d}:00.",
        f"It spends {van.minutes_per_stop:g} minutes at each stop. {_driving_in_words(made)}",
        f"On an ordinary working day people made about {made.wanted_trips:,.0f} trips, and those "
        "days are played through again, trip by trip.",
        "A trip is lost when there is no bike at the rack where it starts, or when the rack where "
        "it ends is full and the bike has to be left at another one.",
        "",
        "| | Trips lost | Lost trips taken away | Km driven | Trips saved per km | Stops "
        "| Bikes moved |",
        "|---|---:|---:|---:|---:|---:|---:|",
        f"| {made.nothing.name} | {made.nothing.lost:,.0f} | | | | | |",
        *(_row(way, made.nothing.lost) for way in made.ways[1:]),
        "",
        *_about_the_runs(made),
        f"The two searches looked at a third of the working days, {made.search_days} of them, and "
        "got the same number of tries. "
        f"The numbers are averages over the other {made.test_days}, which no search has seen.",
        f"When routes are compared, a kilometre of driving counts as {van.cost_per_km:g} of a lost "
        "trip, so that the van does not cross town for a single bike.",
        f'The plan below follows the route from "{made.best.name}", which did best on the days '
        "the searches looked at.",
        "",
        "![One working day with the van](plan.gif)",
        "",
        "The film is one of those days, where a rack turns orange when it is empty and blue when "
        "it is full.",
        "",
        "![Where the van drives](plan_map.png)",
        "",
        "![How the two searches improve the route](plan_search.png)",
        "",
        *_seen_and_unseen(made),
        "",
        "## The first stops",
        "",
        "| Time | Station | The van |",
        "|---|---|---|",
        *(
            f"| {stop['time']} | {stop['station']} | {_bikes_in_words(stop['bikes'])} |"
            for stop in made.stops[:STOPS_SHOWN]
            if van.count == 1 or stop["van"] == 1
        ),
        "",
        "Every stop is in [plan.csv](plan.csv), where a positive number is bikes the van leaves "
        "and a negative number is bikes it takes.",
        "The number of bikes is what the van typically moves at that stop, since it depends on "
        "what the day has been like.",
        "",
    ]
    path = out_dir / "plan.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
