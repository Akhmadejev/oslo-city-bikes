"""A map of Oslo to draw the stations on.

The map comes from Kartverket, the Norwegian Mapping Authority, which publishes
its maps as small square images called tiles. The tiles that cover the stations
are downloaded once, put together into one image and kept on disk, so the
figures can be drawn again without the network.

The maps are free to use with attribution (CC BY 4.0), see ATTRIBUTION.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from math import asinh, atan, degrees, floor, pi, radians, sinh, tan
from pathlib import Path

from PIL import Image

from bysykkel.fetch import _download

TILE_URL = "https://cache.kartverket.no/v1/wmts/1.0.0/{layer}/default/webmercator/{z}/{y}/{x}.png"
LAYER = "topo"  # the ordinary colour map; "topograatone" is the same map in grey
ATTRIBUTION = "Map: © Kartverket"
TILE_SIZE = 256
EARTH_RADIUS = 6378137.0  # metres, the sphere the web map projection uses
MAX_TILES = 150


def tile_of(latitude: float, longitude: float, zoom: int) -> tuple[int, int]:
    """Column and row of the tile that holds a position. Row 0 is the northernmost."""
    n = 2**zoom
    x = (longitude + 180) / 360 * n
    y = (1 - asinh(tan(radians(latitude))) / pi) / 2 * n
    return floor(x), floor(y)


def to_map(latitude: float, longitude: float) -> tuple[float, float]:
    """A position in the map's own coordinates, metres east and north (Web Mercator)."""
    x = EARTH_RADIUS * radians(longitude)
    y = EARTH_RADIUS * asinh(tan(radians(latitude)))
    return x, y


def _tile_corner(x: int, y: int, zoom: int) -> tuple[float, float]:
    """The north-west corner of a tile, in map coordinates."""
    n = 2**zoom
    longitude = x / n * 360 - 180
    latitude = degrees(atan(sinh(pi * (1 - 2 * y / n))))
    return to_map(latitude, longitude)


@dataclass(frozen=True)
class Basemap:
    image_path: Path
    # left, right, bottom and top edge of the image in map coordinates
    extent: tuple[float, float, float, float]


def fetch_basemap(
    south: float,
    west: float,
    north: float,
    east: float,
    out_dir: Path,
    *,
    layer: str = LAYER,
    zoom: int = 14,
    download: Callable[[str, Path], None] = _download,
) -> Basemap:
    """Download the tiles that cover the box and return them as one image.

    Nothing is downloaded if the same tiles are already on disk.
    """
    x_min, y_min = tile_of(north, west, zoom)
    x_max, y_max = tile_of(south, east, zoom)
    columns, rows = x_max - x_min + 1, y_max - y_min + 1
    if columns * rows > MAX_TILES:
        raise ValueError(f"the map would need {columns * rows} tiles, the limit is {MAX_TILES}")

    out_dir.mkdir(parents=True, exist_ok=True)
    image_path = out_dir / f"basemap_{layer}.png"
    facts_path = out_dir / f"basemap_{layer}.json"
    tiles = {"zoom": zoom, "x": [x_min, x_max], "y": [y_min, y_max]}
    left, top = _tile_corner(x_min, y_min, zoom)
    right, bottom = _tile_corner(x_max + 1, y_max + 1, zoom)
    basemap = Basemap(image_path, (left, right, bottom, top))
    if image_path.exists() and facts_path.exists():
        if json.loads(facts_path.read_text(encoding="utf-8")).get("tiles") == tiles:
            return basemap

    picture = Image.new("RGB", (columns * TILE_SIZE, rows * TILE_SIZE), "white")
    tile_path = out_dir / "tile.part"
    for x in range(x_min, x_max + 1):
        for y in range(y_min, y_max + 1):
            download(TILE_URL.format(layer=layer, z=zoom, x=x, y=y), tile_path)
            corner = ((x - x_min) * TILE_SIZE, (y - y_min) * TILE_SIZE)
            with Image.open(tile_path) as tile:
                picture.paste(tile.convert("RGB"), corner)
    tile_path.unlink()
    picture.save(image_path)
    facts_path.write_text(
        json.dumps(
            {"layer": layer, "tiles": tiles, "extent": basemap.extent, "attribution": ATTRIBUTION},
            indent=2,
        ),
        encoding="utf-8",
    )
    return basemap


def read_basemap(out_dir: Path, layer: str = LAYER) -> Basemap | None:
    """The map that is on disk, or None if it has not been downloaded."""
    image_path = out_dir / f"basemap_{layer}.png"
    facts_path = out_dir / f"basemap_{layer}.json"
    if not (image_path.exists() and facts_path.exists()):
        return None
    extent = json.loads(facts_path.read_text(encoding="utf-8"))["extent"]
    return Basemap(image_path, tuple(extent))
