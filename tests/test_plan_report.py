from bysykkel import figures
from bysykkel.db import connect
from bysykkel.plan import Van
from bysykkel.plan_report import make_plan, write_plan
from bysykkel.roads import load_drive_times


def test_the_plan_compares_the_ways_on_days_no_search_has_seen(read_only_con):
    made = make_plan(read_only_con, tries=50)
    assert made.wanted_trips == 11 / 5  # eleven trips on five ordinary working days
    # With only five days the searches get two of them, and the other three are for the test.
    assert (made.search_days, made.test_days) == (2, 3)
    assert [way.name for way in made.ways] == [
        "Nobody moves any bikes",
        "The same round every day",
        "Always to where it helps most right now",
        "Simulated annealing",
        "Simulated quantum annealing",
    ]
    assert made.nothing.routes == [] and made.nothing.kilometres == 0
    assert [[len(history) for history in way.histories] for way in made.ways[3:]] == [[50], [50]]
    assert made.best in made.ways[1:]
    assert made.best.lost <= made.nothing.lost


def test_a_search_can_be_run_several_times_and_the_runs_are_averaged(read_only_con, tmp_path):
    made = make_plan(read_only_con, van=Van(last_hour=8), tries=30, runs=3)
    annealing = made.ways[3]
    assert len(annealing.histories) == 3
    assert annealing.lowest <= annealing.lost <= annealing.highest
    assert made.ways[1].lowest is None  # the fixed round is the same every time
    text = write_plan(made, tmp_path, film_seconds=2).read_text(encoding="utf-8")
    assert "Each of the two searches was run 3 times" in text
    assert " to " in next(line for line in text.splitlines() if "| Simulated annealing |" in line)


def test_the_plan_is_written_with_its_stops_and_figures(read_only_con, tmp_path):
    made = make_plan(read_only_con, start="ready", van=Van(count=2, size=12, last_hour=8), tries=50)
    text = write_plan(made, tmp_path, film_seconds=2).read_text(encoding="utf-8")
    assert "every rack holding what it needs for the day ahead" in text
    assert "there are 2 vans with room for 12 bikes" in text
    assert "It spends 8 minutes at each stop." in text
    assert "guessed, at 25 km/h on a road that is 40% longer than the straight line" in text
    assert "30% longer in the rush hours, 07 to 09 and 15 to 18" in text
    assert "a kilometre of driving counts as 0.2 of a lost trip" in text
    assert "| Nobody moves any bikes |" in text
    assert "| Simulated quantum annealing |" in text
    assert "looked at a third of the working days, 2 of them" in text
    assert "averages over the other 3, which no search has seen." in text
    assert "The plan below follows the route from" in text
    assert (tmp_path / "plan.csv").read_text(encoding="utf-8").startswith("time,van,station,bikes")
    assert (tmp_path / "plan_map.png").stat().st_size > 0
    assert (tmp_path / "plan_search.png").stat().st_size > 0
    assert (tmp_path / "plan.gif").stat().st_size > 0


def test_the_route_map_can_be_drawn_without_a_backdrop():
    stations = [
        {
            "station_id": "1",
            "name": "North",
            "latitude": 59.93,
            "longitude": 10.75,
            "net_outflow_per_day": -8,
        },
        {
            "station_id": "2",
            "name": "South",
            "latitude": 59.91,
            "longitude": 10.74,
            "net_outflow_per_day": 8,
        },
    ]
    line = [(row["latitude"], row["longitude"]) for row in stations]
    legs = [(420.0, line), (500.0, line[::-1])]
    fig = figures.route_map_figure(stations[::-1], legs, credit="Roads: someone")
    assert fig.axes[0].get_title(loc="left").startswith("The van's day")
    drawn = fig.axes[0].collections[1]  # the route, on top of its white edge
    # The van is out from 07 to 09, so a drive at 07:00 has the first colour.
    assert tuple(drawn.get_colors()[0]) == figures.TIME_COLOURS(0.0)
    assert "Roads: someone" in [text.get_text() for text in fig.axes[0].texts]


def test_the_plan_says_when_the_driving_times_are_from_the_road_network(data_dir, tmp_path):
    connection = connect(data_dir / "bysykkel.duckdb")
    path = data_dir / "drive_times.csv"
    path.write_text("from_station_id,to_station_id,minutes,kilometres\n1,2,11.5,4.2\n", "utf-8")
    load_drive_times(connection, path)
    made = make_plan(connection, van=Van(last_hour=8), tries=20)
    made.film.roads = [[] for _ in made.film.routes]
    text = write_plan(made, tmp_path, film_seconds=2).read_text(encoding="utf-8")
    assert "The driving times are from the road network, without traffic." in text
    connection.close()


def test_the_search_figure_has_the_average_of_the_runs_and_a_band_around_it():
    histories = {
        "Simulated annealing": [[40.0, 38.0, 35.0], [40.0, 36.0, 33.0]],
        "Quantum": [[40.0, 39.0, 37.0]],
    }
    fig = figures.search_figure(histories, nothing=60.0, greedy=40.0, days=20)
    ax = fig.axes[0]
    assert list(ax.lines[1].get_ydata()) == [40.0, 37.0, 34.0]
    assert len(ax.lines) == 3  # the greedy van and the two searches
    assert len(ax.collections) == 2  # one band for each search
