import numpy as np
import pytest
from PIL import Image

from bysykkel.animation import Film, VanPath, _along, film_frames, save_gif
from bysykkel.basemap import to_map

NORTH, SOUTH = (59.93, 10.75), (59.91, 10.75)


def film(**changes) -> Film:
    """An hour with two racks. The northern one is empty at first and the southern one ends full."""
    facts = {
        "stations": [
            {"latitude": NORTH[0], "longitude": NORTH[1], "capacity": 10},
            {"latitude": SOUTH[0], "longitude": SOUTH[1], "capacity": 10},
        ],
        "bikes": np.array([[0, 5], [4, 6], [5, 8], [5, 10]]),
        "lost": np.array([1.0, 1.0, 1.0, 2.0]),
        "lost_without": np.array([1.0, 2.0, 3.0, 5.0]),
        "routes": [[(360, *SOUTH), (390, *NORTH)]],
        "first_minute": 360,
        "step_minutes": 15,
        "from_minute": 360,
        "to_minute": 420,
        "minutes_per_stop": 10,
    }
    return Film(**(facts | changes))


def test_the_van_waits_at_a_stop_and_then_drives_in_a_straight_line():
    path = VanPath(film().routes[0], at_stop=10, legs=None)
    south, north = to_map(*SOUTH), to_map(*NORTH)
    assert path.at(350) == south
    assert path.at(368) == south  # still loading
    assert path.at(380)[1] == pytest.approx((south[1] + north[1]) / 2)
    assert path.at(400) == north


def test_the_van_follows_the_road_when_there_is_one():
    east = (59.91, 10.77)  # the road goes east first and then north
    corner = (59.93, 10.77)
    path = VanPath(film().routes[0], at_stop=10, legs=[[SOUTH, east, corner, NORTH]])
    x, y = path.at(375)  # a quarter of the way, which is before the turn north
    assert y == pytest.approx(to_map(*SOUTH)[1])
    assert x > to_map(*SOUTH)[0]
    assert path.at(400) == to_map(*NORTH)


def test_a_point_along_a_line_is_found_by_its_length():
    line = [(0, 0), (10, 0), (10, 30)]
    assert _along(line, 0.25) == (10, 0)
    assert _along(line, 0.5) == (10, 10)
    assert _along(line, 1) == (10, 30)


def test_a_longer_film_has_more_pictures_of_the_same_day():
    frames = film_frames(film(), seconds=1)
    assert len(frames) == 12
    assert len(film_frames(film(), seconds=2)) == 25
    assert len({frame.size for frame in frames}) == 1
    assert frames[0].tobytes() != frames[-1].tobytes()


def test_the_film_is_saved_as_one_gif_that_loops(tmp_path):
    path = tmp_path / "day.gif"
    save_gif(film_frames(film(), seconds=1), path)
    with Image.open(path) as gif:
        assert gif.n_frames == 12
        assert gif.info["loop"] == 0
        colours = {colour for _, colour in gif.convert("RGB").getcolors(100_000)}
    # The northern rack is empty in the first picture, and its orange has to come through.
    assert (244, 114, 48) in colours


def test_a_van_without_any_stops_is_left_out():
    assert len(film_frames(film(routes=[[], [(360, *SOUTH)]]), seconds=1)) == 12
    assert len(film_frames(film(routes=[]), seconds=1)) == 12
