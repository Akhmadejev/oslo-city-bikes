import pytest
from PIL import Image

from bysykkel.basemap import fetch_basemap, read_basemap, tile_of, to_map

# A box around the city centre, from Vika in the west to Bjørvika in the east.
SOUTH, WEST, NORTH, EAST = 59.905, 10.705, 59.915, 10.760


def test_the_opera_house_is_in_the_tile_that_shows_it():
    # Checked by eye: this tile from Kartverket shows Bjørvika, where the opera house is.
    assert tile_of(59.9075, 10.7531, 14) == (8681, 4766)


def test_map_coordinates_start_at_the_equator():
    assert to_map(0, 0) == (0, 0)
    x, y = to_map(59.9075, 10.7531)
    assert 1_190_000 < x < 1_200_000 and 8_370_000 < y < 8_390_000


def fake_tiles(calls):
    def download(url, target):
        calls.append(url)
        Image.new("RGB", (256, 256), "grey").save(target, format="PNG")

    return download


def test_tiles_are_put_together_into_one_image(tmp_path):
    calls = []
    basemap = fetch_basemap(SOUTH, WEST, NORTH, EAST, tmp_path, download=fake_tiles(calls))
    columns, rows = 3, 2
    assert len(calls) == columns * rows
    assert "/topo/default/webmercator/14/4766/8681.png" in "".join(calls)
    with Image.open(basemap.image_path) as picture:
        assert picture.size == (columns * 256, rows * 256)


def test_the_image_covers_the_box(tmp_path):
    basemap = fetch_basemap(SOUTH, WEST, NORTH, EAST, tmp_path, download=fake_tiles([]))
    left, right, bottom, top = basemap.extent
    for latitude, longitude in [(SOUTH, WEST), (NORTH, EAST)]:
        x, y = to_map(latitude, longitude)
        assert left <= x <= right and bottom <= y <= top


def test_tiles_are_not_downloaded_again(tmp_path):
    calls = []
    first = fetch_basemap(SOUTH, WEST, NORTH, EAST, tmp_path, download=fake_tiles(calls))
    fetch_basemap(SOUTH, WEST, NORTH, EAST, tmp_path, download=fake_tiles(calls))
    assert len(calls) == 6
    assert read_basemap(tmp_path) == first


def test_no_map_on_disk_gives_none(tmp_path):
    assert read_basemap(tmp_path) is None


def test_a_box_that_is_far_too_big_is_refused(tmp_path):
    with pytest.raises(ValueError, match="tiles"):
        fetch_basemap(58.0, 5.0, 71.0, 31.0, tmp_path, download=fake_tiles([]))
