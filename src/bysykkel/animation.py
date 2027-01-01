"""A short film of one working day: the racks running empty and full, and the van on its route."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from matplotlib import patheffects
from matplotlib.lines import Line2D
from PIL import Image, ImageEnhance

from bysykkel import roads
from bysykkel.basemap import ATTRIBUTION, Basemap, to_map
from bysykkel.figures import BLUE, GRID, INK, MUTED, ORANGE, _bounds, _map_figure, _title

FINE = "#9e9e9e"  # a rack with both bikes and free places
SECONDS = 30.0  # how long the film lasts, unless something else is asked for
TRAIL_MINUTES = 20  # how far back the line behind the van reaches
FRAME_MS = 80  # about twelve pictures a second, which moves evenly and keeps the file small
LAST_FRAME_MS = 2500  # the film rests on the end of the day before it starts again
COLOURS = 40  # the greys of the map
# The colours that have to come through as they are, with a lighter step of each for soft edges.
MARK_COLOURS = [ORANGE, "#f9b291", BLUE, "#92bef0", INK, "#6b6b6b", FINE, "#ffffff"]

Point = tuple[float, float]


@dataclass
class Film:
    """What one day looked like, which is all the animation needs."""

    stations: list[dict]  # latitude, longitude and capacity, one row per station
    bikes: np.ndarray  # bikes at each station, per step
    lost: np.ndarray  # trips lost so far with the van, per step
    lost_without: np.ndarray  # the same day with no van
    routes: list[
        list[tuple[int, float, float]]
    ]  # per van: minute, latitude, longitude of each stop
    first_minute: int  # the minute of the day of the first step
    step_minutes: int
    from_minute: int  # when the van starts
    to_minute: int
    minutes_per_stop: float
    # Per van, the road between each stop and the next as latitude and longitude. Without
    # it the van drives in straight lines.
    roads: list[list[list[Point]]] | None = None


def _along(line: list[Point], share: float) -> Point:
    """The point this share of the way along a line of points."""
    lengths = [
        ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        for (x0, y0), (x1, y1) in zip(line, line[1:], strict=False)
    ]
    left = share * sum(lengths)
    for (x0, y0), (x1, y1), length in zip(line, line[1:], lengths, strict=False):
        if left <= length and length > 0:
            return x0 + left / length * (x1 - x0), y0 + left / length * (y1 - y0)
        left -= length
    return line[-1]


class VanPath:
    """Where one van is through the day, on the map.

    At a stop it stands still for the minutes a stop takes. Then it follows the
    road to the next stop when there is one, and otherwise the straight line.
    """

    def __init__(self, route: list[tuple[int, float, float]], at_stop: float, legs: list | None):
        self.minutes = [minute for minute, _, _ in route]
        self.stops = [to_map(latitude, longitude) for _, latitude, longitude in route]
        self.at_stop = at_stop
        self.lines = []
        for leg, (here, there) in enumerate(zip(self.stops, self.stops[1:], strict=False)):
            road = legs[leg] if legs is not None and leg < len(legs) else []
            if len(road) >= 2:
                self.lines.append([to_map(latitude, longitude) for latitude, longitude in road])
            else:
                self.lines.append([here, there])

    def at(self, minute: float) -> Point:
        if minute <= self.minutes[0]:
            return self.stops[0]
        legs = zip(self.minutes, self.minutes[1:], self.lines, strict=False)
        for start, end, line in legs:
            if minute < end:
                leaves = min(start + self.at_stop, end)
                share = 0.0 if minute <= leaves else (minute - leaves) / max(end - leaves, 1e-9)
                return _along(line, share)
        return self.stops[-1]


def film_frames(
    film: Film, basemap: Basemap | None = None, seconds: float = SECONDS, width: float = 7.2
) -> list[Image.Image]:
    """Draw the day as pictures that last this many seconds when they are played.

    A longer film has more pictures, so the day goes by slower and the van moves in smaller steps.
    """
    # A van without any stops is not drawn.
    paths = [
        VanPath(route, film.minutes_per_stop, film.roads[number] if film.roads else None)
        for number, route in enumerate(film.routes)
        if route
    ]
    bounds = _bounds(film.stations)
    fig = _map_figure(bounds, width)
    fig.set_dpi(100)
    ax = fig.subplots()
    credit = []
    if basemap is not None:
        # The map is made grey and pale, so that the dots are what the eye follows.
        with Image.open(basemap.image_path) as picture:
            small = picture.convert("RGB").resize((picture.width // 2, picture.height // 2))
        ax.imshow(
            ImageEnhance.Color(small).enhance(0.0), extent=basemap.extent, alpha=0.4, zorder=0
        )
        credit.append(ATTRIBUTION)
    else:
        ax.set_facecolor("#f7f7f7")
    if film.roads:
        credit.append(roads.ATTRIBUTION)
    ax.text(
        0.995,
        0.008,
        ". ".join(credit),
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=7,
        color=MUTED,
    )
    ax.set_xlim(bounds[0], bounds[1])
    ax.set_ylim(bounds[2], bounds[3])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines[:].set_color(GRID)

    points = np.array([to_map(row["latitude"], row["longitude"]) for row in film.stations])
    capacity = np.array([row["capacity"] for row in film.stations])
    racks = ax.scatter(points[:, 0], points[:, 1], s=16, color=FINE, linewidth=0, zorder=3)
    trails = [ax.plot([], [], color=INK, linewidth=1.6, alpha=0.45, zorder=4)[0] for _ in paths]
    vans = ax.scatter(
        [0] * len(paths),
        [0] * len(paths),
        s=95,
        color=INK,
        edgecolor="white",
        linewidth=1.5,
        zorder=5,
    )
    clock = ax.text(
        0.975,
        0.965,
        "",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=20,
        fontweight="bold",
        color=INK,
        path_effects=[patheffects.withStroke(linewidth=4, foreground="white")],
    )
    handles = [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            color=colour,
            markersize=size,
            label=label,
            markeredgecolor="white",
        )
        for colour, size, label in [
            (ORANGE, 8, "Empty rack"),
            (BLUE, 8, "Full rack"),
            (INK, 10, "The van"),
        ]
    ]
    ax.legend(
        handles=handles,
        loc="upper left",
        fontsize=9,
        frameon=True,
        framealpha=0.92,
        edgecolor=GRID,
        labelspacing=0.6,
        borderpad=0.7,
    )
    _title(ax, "A working day with the van", " ")
    counter = ax.texts[-1]  # the line under the title, which counts the lost trips

    frames = []
    last_step = len(film.bikes) - 1
    pictures = max(int(seconds * 1000 / FRAME_MS), 2)
    for minute in np.linspace(film.from_minute, film.to_minute, pictures):
        step = min(max(int(minute - film.first_minute) // film.step_minutes, 0), last_step)
        bikes = film.bikes[step]
        empty, full = bikes <= 0, bikes >= capacity
        racks.set_facecolor(np.where(empty, ORANGE, np.where(full, BLUE, FINE)))
        racks.set_sizes(np.where(empty | full, 42, 16))
        if paths:
            vans.set_offsets([path.at(minute) for path in paths])
        for path, trail in zip(paths, trails, strict=True):
            behind = [path.at(minute - back) for back in range(TRAIL_MINUTES, -1, -1)]
            trail.set_data(*zip(*behind, strict=True))
        clock.set_text(f"{int(minute) // 60:02d}:{int(minute) % 60:02d}")
        counter.set_text(
            f"Trips lost so far: {film.lost[step]:,.0f} with the van, "
            f"{film.lost_without[step]:,.0f} without it."
        )
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())).convert("RGB"))
    return frames


def save_gif(frames: list[Image.Image], path: Path) -> None:
    """Save the pictures as one GIF that plays over and over, and rests on the last one.

    Every picture gets the same few colours, which keeps the file small. Most of
    them are the greys of the map, and the colours of the dots are put in by
    hand, since there are too few coloured dots for them to be picked on their own.
    """
    greys = frames[0].quantize(COLOURS, dither=Image.Dither.NONE).getpalette()[: COLOURS * 3]
    marks = [int(colour[i : i + 2], 16) for colour in MARK_COLOURS for i in (1, 3, 5)]
    palette = Image.new("P", (1, 1))
    palette.putpalette(greys + marks)
    pictures = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    durations = [FRAME_MS] * (len(pictures) - 1) + [LAST_FRAME_MS]
    pictures[0].save(
        path, save_all=True, append_images=pictures[1:], duration=durations, loop=0, optimize=True
    )
