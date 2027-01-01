"""Make a plan for the van and write it down: the numbers, the stops and two figures."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
from matplotlib.figure import Figure

from bysykkel import plan, roads
from bysykkel.animation import SECONDS, Film, film_frames, save_gif
from bysykkel.basemap import Basemap, read_basemap
from bysykkel.figures import route_map_figure, save_map, search_figure

# The annealing looks at this many of the working days, picked at random. The routes are
# compared on the rest, which the search never saw.
SEARCH_DAYS = 40
STOPS_SHOWN = 12


@dataclass
class Plan:
    city: plan.City
    van: plan.Van
    start: str
    wanted_trips: float  # trips people want to make on a working day
    lost_nothing: float  # trips lost per day when nobody moves any bikes
    lost_greedy: float
    lost_annealed: float
    stops: list[dict]  # the annealed route: time, van, station, bikes left there (or taken)
    search_days: int  # how many working days the search looked at
    test_days: int  # how many the routes are compared on
    history: list[float]  # the best so far for every try, on the days the search looked at
    search_nothing: float  # the same days with no van
    search_greedy: float
    kilometres: float
    film: Film  # one of the test days, step by step, for the animation

    @property
    def bikes_moved(self) -> int:
        return sum(abs(stop["bikes"]) for stop in self.stops) // 2


def make_plan(
    con: duckdb.DuckDBPyConnection,
    start: str = "half",
    van: plan.Van | None = None,
    tries: int = 12_000,
    seed: int = 1,
) -> Plan:
    """Find a route by simulated annealing and compare it on days the search did not see."""
    van = van or plan.Van()
    city = plan.load_city(con, van)
    bikes = plan.starting_bikes(city, start)
    wanted = plan.targets(city)
    trips = plan.load_trips(con)
    if trips.count == 0:
        raise ValueError("there are no ordinary working days in the database")
    order = np.random.default_rng(seed).permutation(trips.count)
    looked_at = min(SEARCH_DAYS, max(trips.count // 2, 1))
    search_ids = sorted(order[:looked_at])
    test_ids = sorted(order[looked_at:]) or search_ids
    search = trips.on(search_ids, len(city))
    test = trips.on(test_ids, len(city))
    greedy = plan.greedy_routes(city, bikes, van, search)
    found = plan.anneal(city, bikes, greedy, van, search, tries=tries, seed=seed)
    outcomes = {
        name: plan.play(city, bikes, routes, van, test, wanted)
        for name, routes in (("nothing", []), ("greedy", greedy), ("annealed", found.routes))
    }
    timetable = plan.timetable(city, found.routes, van)
    typical = np.rint(np.median(outcomes["annealed"].moved, axis=1)).astype(int)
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
    by_van = [[stop[2] for stop in timetable if stop[1] == number] for number in range(van.count)]
    kilometres = sum(
        city.kilometres[a, b] for route in by_van for a, b in zip(route, route[1:], strict=False)
    )
    # The film shows the test day with the middle number of trips, neither quiet nor busy.
    busy = np.bincount(trips.day, minlength=trips.count)[test_ids]
    one_day = trips.on([test_ids[int(np.argsort(busy)[len(busy) // 2])]], len(city))
    watched = plan.play(city, bikes, found.routes, van, one_day, wanted, keep_steps=True)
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
        lost_nothing=float(outcomes["nothing"].lost.mean()),
        lost_greedy=float(outcomes["greedy"].lost.mean()),
        lost_annealed=float(outcomes["annealed"].lost.mean()),
        stops=stops,
        search_days=len(search_ids),
        test_days=len(test_ids),
        history=found.history,
        search_nothing=float(plan.play(city, bikes, [], van, search, wanted).lost.mean()),
        search_greedy=float(plan.play(city, bikes, greedy, van, search, wanted).lost.mean()),
        kilometres=float(kilometres),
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


def _seen_and_unseen(made: Plan) -> list[str]:
    """How much the route helps on the days the search looked at, and on the days it did not."""
    seen = 1 - made.history[-1] / made.search_nothing if made.search_nothing else 0.0
    unseen = 1 - made.lost_annealed / made.lost_nothing if made.lost_nothing else 0.0
    lines = [
        f"On the {made.search_days} days the search looked at, the route takes away {seen:.0%} "
        f"of the lost trips, and on the days it had not seen it takes away {unseen:.0%}."
    ]
    if unseen < seen:
        lines.append("So a little of what it found only fits the days it looked at.")
    return lines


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
    if made.film.roads:
        lines = [[point for leg in legs for point in leg] for legs in made.film.roads]
        credit = roads.ATTRIBUTION
    else:
        lines = [[(lat, lon) for _, lat, lon in route] for route in made.film.routes]
        credit = ""
    lines = [line for line in lines if len(line) >= 2]
    return route_map_figure(stations, lines, basemap, credit)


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
    search_figure(made.history, made.search_nothing, made.search_greedy, made.search_days).savefig(
        out_dir / "plan_search.png", dpi=150
    )

    def share(lost: float) -> str:
        return f"{lost / made.wanted_trips:.0%}"

    vans = "one van" if van.count == 1 else f"{van.count} vans"
    lines = [
        "# A plan for the van",
        "",
        f"The day starts with {_start_in_words(made.start)}, and there is {vans} with room for "
        f"{van.size} bikes, driving from {van.first_hour:02d}:00 to {van.last_hour:02d}:00.",
        f"It spends {van.minutes_per_stop:g} minutes at each stop. {_driving_in_words(made)}",
        f"On an ordinary working day people made about {made.wanted_trips:,.0f} trips, and those "
        "days are played through again, trip by trip.",
        "A trip is lost when there is no bike at the rack where it starts, or when the rack where "
        "it ends is full and the bike has to be left at another one.",
        "",
        "| | Trips lost | Share of all trips |",
        "|---|---:|---:|",
        f"| Nobody moves any bikes | {made.lost_nothing:,.0f} | {share(made.lost_nothing)} |",
        f"| The van always drives to where it helps most right now | {made.lost_greedy:,.0f} "
        f"| {share(made.lost_greedy)} |",
        f"| The van follows the route from the annealing | {made.lost_annealed:,.0f} "
        f"| {share(made.lost_annealed)} |",
        "",
        f"The search looked at {made.search_days} of the working days, and the numbers are "
        f"averages over the other {made.test_days}.",
        f"The route has {len(made.stops)} stops, is about {made.kilometres:,.0f} km long and "
        f"moves about {made.bikes_moved} bikes.",
        f"When routes are compared, a kilometre of driving counts as {van.cost_per_km:g} of a lost "
        "trip, so that the van does not cross town for a single bike.",
        "",
        "![One working day with the van](plan.gif)",
        "",
        "The film is one of those days, where a rack turns orange when it is empty and blue when "
        "it is full.",
        "",
        "![Where the van drives](plan_map.png)",
        "",
        "![How the annealing improves the route](plan_search.png)",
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
