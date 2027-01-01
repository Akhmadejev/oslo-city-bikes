"""The figures in the report.

Every function takes rows from a query in report.py and returns a figure. None
of them reads the database, so each can be tried on a handful of made-up rows.
"""

from __future__ import annotations

import io
from datetime import timedelta
from pathlib import Path

import numpy as np
from matplotlib import colormaps, patheffects
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.cm import ScalarMappable
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
from matplotlib.dates import DateFormatter, MonthLocator
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator
from PIL import Image, ImageEnhance

from bysykkel.basemap import ATTRIBUTION, Basemap, to_map

BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
BAND = "#f3f3f3"
LIGHT_BLUE = "#9dc8f7"
DAY_KINDS = [
    ("ordinary working day", "Ordinary working days", BLUE),
    ("day off", "Weekends and public holidays", ORANGE),
    ("school holiday", "Working days in school holidays", AQUA),
]
MORNING_RUSH = (7, 9)
AFTERNOON_RUSH = (15, 18)
DOT_AREA_PER_BIKE = 14  # the area of a dot on the map, per bike lost or gained
TIME_COLOURS = colormaps["viridis"]  # from dark in the morning to light in the evening

thousands = FuncFormatter(lambda value, _: f"{value:,.0f}")


def _tidy(ax: Axes) -> None:
    """The look every chart shares: no box, light horizontal lines, quiet ticks."""
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _title(ax: Axes, title: str, subtitle: str = "") -> None:
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold", pad=22)
    if subtitle:
        ax.text(0, 1.0, subtitle, transform=ax.transAxes, va="bottom", color=MUTED, fontsize=9.5)
        ax.title.set_position((0, 1.0))


def season_figure(daily: list[dict], school_holidays: list[dict]) -> Figure:
    """Trips per day through the season, with the rain above when there is weather."""
    has_rain = any(row["daytime_rain_mm"] is not None for row in daily)
    fig = Figure(figsize=(10, 5.6 if has_rain else 4.4), layout="constrained")
    if has_rain:
        rain_ax, ax = fig.subplots(2, 1, sharex=True, height_ratios=[1, 3.4])
    else:
        rain_ax, ax = None, fig.subplots()

    days = [row["day"] for row in daily]
    for holiday in school_holidays:
        for panel in filter(None, [rain_ax, ax]):
            panel.axvspan(
                holiday["first_day"], holiday["last_day"] + timedelta(days=1), color=BAND, lw=0
            )
        if (holiday["last_day"] - holiday["first_day"]).days >= 3:
            middle = holiday["first_day"] + (holiday["last_day"] - holiday["first_day"]) / 2
            at_the_edge = (middle - days[0]).days < 14
            ax.annotate(
                holiday["name"],
                (holiday["first_day"] if at_the_edge else middle, 1),
                xycoords=("data", "axes fraction"),
                xytext=(2 if at_the_edge else 0, -4), textcoords="offset points",
                ha="left" if at_the_edge else "center", va="top", fontsize=8.5, color=MUTED,
            )

    for is_workday, label, colour in [
        (True, "Working day", BLUE),
        (False, "Weekend or public holiday", ORANGE),
    ]:
        rows = [row for row in daily if row["is_workday"] == is_workday]
        ax.scatter(
            [row["day"] for row in rows], [row["trips"] for row in rows],
            s=16, color=colour, edgecolor="white", linewidth=0.5, label=label, zorder=3,
        )
    trips = [row["trips"] for row in daily]
    average = [
        sum(trips[max(0, i - 3) : i + 4]) / len(trips[max(0, i - 3) : i + 4])
        for i in range(len(trips))
    ]
    ax.plot(days, average, color=INK, linewidth=1.6, label="Average over a week", zorder=4)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Trips per day", color=MUTED, fontsize=9)
    ax.yaxis.set_major_formatter(thousands)
    ax.xaxis.set_major_locator(MonthLocator())
    ax.xaxis.set_major_formatter(DateFormatter("%B"))
    for label in ax.get_xticklabels():
        label.set_horizontalalignment("left")
    ax.set_xlim(days[0] - timedelta(days=1), days[-1] + timedelta(days=1))
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncols=3)
    _tidy(ax)

    top = ax
    if rain_ax is not None:
        rain_ax.bar(days, [row["daytime_rain_mm"] or 0 for row in daily], width=1, color=LIGHT_BLUE)
        rain_ax.set_ylabel("Rain, mm", color=MUTED, fontsize=9)
        _tidy(rain_ax)
        rain_ax.tick_params(labelbottom=False)
        top = rain_ax
    subtitle = "One dot per day. The grey bands are school holidays in Oslo."
    if has_rain:
        subtitle = "Rain on top, trips below. " + subtitle
    _title(top, "The season, day by day", subtitle)
    return fig


def hourly_figure(profile: dict[str, dict[int, float]]) -> Figure:
    """Trips per hour of the day, one line for each kind of day."""
    fig = Figure(figsize=(8.6, 4.6), layout="constrained")
    ax = fig.subplots()
    for (start, end), name in [(MORNING_RUSH, "Morning rush"), (AFTERNOON_RUSH, "Afternoon rush")]:
        ax.axvspan(start, end, color=BAND, lw=0)
        ax.annotate(
            name, ((start + end) / 2, 1), xycoords=("data", "axes fraction"),
            xytext=(0, -4), textcoords="offset points",
            ha="center", va="top", fontsize=8.5, color=MUTED,
        )
    for kind, label, colour in DAY_KINDS:
        hours = profile.get(kind)
        if not hours:
            continue
        # An hour's trips are drawn in the middle of that hour.
        ax.plot(
            [hour + 0.5 for hour in range(24)], [hours.get(hour, 0) for hour in range(24)],
            label=label, color=colour, linewidth=2, solid_capstyle="round",
        )
    ax.set_xlabel("Hour of day (Oslo time)", color=MUTED, fontsize=9)
    ax.set_ylabel("Trips started per hour", color=MUTED, fontsize=9)
    ax.set_xticks(range(0, 25, 3), [f"{hour:02d}" for hour in range(0, 25, 3)])
    ax.set_xlim(0, 24)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(thousands)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=3)
    _tidy(ax)
    _title(ax, "When the bikes are used", "An average day of each kind.")
    return fig


def _bounds(flow: list[dict]) -> tuple[float, float, float, float]:
    """Left, right, bottom and top of a map that shows every station, in map coordinates."""
    points = [to_map(row["latitude"], row["longitude"]) for row in flow]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    margin = 0.04 * max(max(xs) - min(xs), max(ys) - min(ys), 500)
    return min(xs) - margin, max(xs) + margin, min(ys) - margin, max(ys) + margin


def _map_figure(bounds: tuple[float, float, float, float], width: float = 10) -> Figure:
    """A figure with the shape of the map, so that no space is left over."""
    left, right, bottom, top = bounds
    height = width * (top - bottom) / (right - left) + 0.75
    fig = Figure(figsize=(width, height), layout="constrained")
    FigureCanvasAgg(fig)  # a canvas that can measure text, which the station names need
    return fig


def _backdrop(
    ax: Axes,
    basemap: Basemap | None,
    bounds: tuple[float, float, float, float],
    colour: float = 0.4,
    alpha: float = 0.6,
) -> None:
    """Put the map of Oslo behind the drawing, toned down so that it does not compete with it."""
    if basemap is not None:
        with Image.open(basemap.image_path) as picture:
            backdrop = ImageEnhance.Color(picture.convert("RGB")).enhance(colour)
        ax.imshow(backdrop, extent=basemap.extent, alpha=alpha, zorder=0)
        ax.text(
            0.995, 0.008, ATTRIBUTION, transform=ax.transAxes, ha="right", va="bottom",
            fontsize=7, color=MUTED,
            path_effects=[patheffects.withStroke(linewidth=2, foreground="white")],
        )
    else:
        ax.set_facecolor("#f7f7f7")
    ax.set_xlim(bounds[0], bounds[1])
    ax.set_ylim(bounds[2], bounds[3])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines[:].set_color(GRID)


def _draw_stations(
    ax: Axes,
    flow: list[dict],
    basemap: Basemap | None,
    bounds: tuple[float, float, float, float],
) -> None:
    """Draw the stations of one rush on one map."""
    _backdrop(ax, basemap, bounds)
    # The biggest dots are drawn first, so that a small one is never hidden under a big one.
    for row in sorted(flow, key=lambda row: -abs(row["net_outflow_per_day"])):
        net = row["net_outflow_per_day"]
        if net == 0:
            continue
        ax.scatter(
            *to_map(row["latitude"], row["longitude"]),
            s=abs(net) * DOT_AREA_PER_BIKE, color=ORANGE if net > 0 else BLUE,
            alpha=0.9, edgecolor="white", linewidth=0.8, zorder=3,
        )


def _overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    """The area two boxes share. A box is left, bottom, right, top."""
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0.0


def _name_stations(fig: Figure, ax: Axes, flow: list[dict], count: int) -> None:
    """Write the name beside the stations that lose and gain most bikes.

    The stations sit close together in the centre, so each name is tried on
    every side of its dot and put where it covers least of the other dots and
    of the names that are already there.
    """
    # The rows come ranked, the station that loses most first and the one that gains most last.
    named = {
        row["station_id"]: row
        for row in flow[:count] + flow[-count:]
        if row["net_outflow_per_day"] != 0
    }
    fig.draw_without_rendering()  # settles where everything is, so that it can be measured
    renderer = fig.canvas.get_renderer()
    to_points = 72 / fig.dpi
    frame = ax.get_window_extent(renderer).extents

    def dot(row: dict) -> tuple[float, float, float]:
        x, y = ax.transData.transform(to_map(row["latitude"], row["longitude"]))
        radius = (abs(row["net_outflow_per_day"]) * DOT_AREA_PER_BIKE) ** 0.5 / 2 / to_points
        return x, y, radius

    taken = [(x - r, y - r, x + r, y + r) for x, y, r in map(dot, flow)]
    for row in sorted(named.values(), key=lambda row: -abs(row["net_outflow_per_day"])):
        gap = dot(row)[2] * to_points + 3
        best = None
        for dx, dy, ha, va in [
            (1, 0, "left", "center"), (-1, 0, "right", "center"),
            (0, 1, "center", "bottom"), (0, -1, "center", "top"),
            (0.7, 0.7, "left", "bottom"), (0.7, -0.7, "left", "top"),
            (-0.7, 0.7, "right", "bottom"), (-0.7, -0.7, "right", "top"),
        ]:
            text = ax.annotate(
                row["name"],
                to_map(row["latitude"], row["longitude"]),
                xytext=(dx * gap, dy * gap), textcoords="offset points",
                ha=ha, va=va, fontsize=8.5, color=INK, zorder=5,
                path_effects=[patheffects.withStroke(linewidth=2.5, foreground="white")],
            )
            text.set_in_layout(False)
            box = tuple(text.get_window_extent(renderer).extents)
            outside = (box[2] - box[0]) * (box[3] - box[1]) - _overlap(box, tuple(frame))
            cost = sum(_overlap(box, other) for other in taken) + 20 * outside
            if best is None or cost < best[0]:
                if best is not None:
                    best[1].remove()
                best = (cost, text, box)
            else:
                text.remove()
        taken.append(best[2])


def _map_legend(ax: Axes, loses: str = "Loses bikes", gains: str = "Gains bikes") -> None:
    handles = [
        Line2D([], [], marker="o", linestyle="", color=colour, markeredgecolor="white",
               markersize=9, label=label)
        for colour, label in [(ORANGE, loses), (BLUE, gains)]
    ]
    legend = ax.legend(
        handles=handles, loc="upper left", fontsize=9, frameon=True, framealpha=0.92,
        edgecolor=GRID, labelspacing=0.7, borderpad=0.8,
    )
    legend.set_zorder(6)


def morning_map_figure(flow: list[dict], basemap: Basemap | None = None) -> Figure:
    """Map of all stations in the morning rush: who loses bikes and who gains them."""
    bounds = _bounds(flow)
    fig = _map_figure(bounds)
    ax = fig.subplots()
    _draw_stations(ax, flow, basemap, bounds)
    _map_legend(ax)
    _title(
        ax, "Where the bikes go in the morning rush",
        "Working days between 07 and 09. The more bikes a station loses or gains, "
        "the bigger the dot.",
    )
    _name_stations(fig, ax, flow, count=5)
    return fig


def station_day_figure(stations: list[dict]) -> Figure:
    """How the number of bikes at a station changes through an ordinary working day.

    Each entry has the station's name, its capacity (or None) and its balance:
    rows of minute_of_day and change_in_bikes.
    """
    fig = Figure(figsize=(5.4 * len(stations), 4.4), layout="constrained")
    panels = fig.subplots(1, len(stations), squeeze=False)[0]
    for ax, station in zip(panels, stations, strict=True):
        hours = [row["minute_of_day"] / 60 for row in station["balance"]]
        change = [row["change_in_bikes"] for row in station["balance"]]
        colour = ORANGE if min(change) < -max(change) else BLUE
        for start, end in (MORNING_RUSH, AFTERNOON_RUSH):
            ax.axvspan(start, end, color=BAND, lw=0)
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.plot([5, *hours], [0, *change], color=colour, linewidth=2, solid_capstyle="round")
        capacity = station["capacity"]
        if capacity:
            level = -capacity if colour == ORANGE else capacity
            ax.axhline(level, color=MUTED, linewidth=1.5, linestyle=(0, (6, 4)))
            ax.annotate(
                f"Room for {capacity} bikes", (24, level), xytext=(-2, 4),
                textcoords="offset points", ha="right", va="bottom", fontsize=8.5, color=MUTED,
            )
        ax.set_xlim(5, 24)
        ax.set_xticks(range(6, 25, 3), [f"{hour:02d}" for hour in range(6, 25, 3)])
        ax.set_xlabel("Hour of day (Oslo time)", color=MUTED, fontsize=9)
        ax.set_ylabel("Bikes, compared with 05:00", color=MUTED, fontsize=9)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 5, 10]))
        ax.yaxis.set_major_formatter(
            FuncFormatter(lambda value, _: f"{value:+.0f}".replace("-", "−") if value else "0")
        )
        _tidy(ax)
        _title(ax, station["name"], "An average working day, if nobody moved any bikes.")
    return fig


def save_map(figure: Figure, path: Path) -> None:
    """Save a map with 256 colours.

    A map has far more detail than a chart. Saved like this the file is a third
    of the size, and the difference is hard to see.
    """
    buffer = io.BytesIO()
    figure.savefig(buffer, dpi=120, format="png")
    with Image.open(buffer) as picture:
        picture.convert("RGB").quantize(256, dither=Image.Dither.NONE).save(path, optimize=True)


def _draw_route(fig: Figure, ax: Axes, legs: list[tuple[float, list[tuple[float, float]]]]) -> None:
    """Draw the drives of the van, coloured by when they start, with a small clock to read it by."""
    # The colours run over the hours the van is out, from its first drive to its last.
    first = int(min(minute for minute, _ in legs) // 60)
    last = int(max(minute for minute, _ in legs) // 60) + 1
    time = Normalize(first * 60, last * 60)
    colours = TIME_COLOURS.resampled(last - first)  # one colour for every hour
    lines = [[to_map(latitude, longitude) for latitude, longitude in line] for _, line in legs]
    ax.add_collection(LineCollection(lines, colors="white", linewidths=4, alpha=0.8, zorder=2))
    ax.add_collection(
        LineCollection(
            lines, colors=[colours(time(minute)) for minute, _ in legs], linewidths=2.2,
            capstyle="round", zorder=3,
        )
    )
    clock = ax.inset_axes([0.035, 0.06, 0.26, 0.014])
    bar = fig.colorbar(ScalarMappable(time, colours), cax=clock, orientation="horizontal")
    hours = range(first, last + 1, max(round((last - first) / 4), 1))
    bar.set_ticks([hour * 60 for hour in hours], labels=[f"{hour:02d}:00" for hour in hours])
    bar.outline.set_visible(False)
    clock.tick_params(length=0, labelsize=8, labelcolor=INK)
    clock.xaxis.set_ticks_position("top")
    for label in clock.get_xticklabels():
        label.set_path_effects([patheffects.withStroke(linewidth=2.5, foreground="white")])


def route_map_figure(
    stations: list[dict],
    legs: list[tuple[float, list[tuple[float, float]]]],
    basemap: Basemap | None = None,
    credit: str = "",
) -> Figure:
    """Map of the van's day, with the route coloured by the time of day.

    stations has one row for every station, with the bikes the van takes from it
    through the day as net_outflow_per_day. legs has every drive between two
    stops, as the minute of the day it starts and the latitude and longitude it
    goes along. credit names where the roads come from.
    """
    bounds = _bounds(stations)
    fig = _map_figure(bounds)
    ax = fig.subplots()
    # The map is grey here, so that the only colour is the time of day.
    _backdrop(ax, basemap, bounds, colour=0.0, alpha=0.45)
    if legs:
        _draw_route(fig, ax, legs)
    # A filled dot where the van leaves bikes and a ring where it takes them.
    for row in sorted(stations, key=lambda row: -abs(row["net_outflow_per_day"])):
        net = row["net_outflow_per_day"]
        if net == 0:
            continue
        ax.scatter(
            *to_map(row["latitude"], row["longitude"]), s=abs(net) * DOT_AREA_PER_BIKE * 0.6,
            color="white" if net > 0 else INK, edgecolor=INK if net > 0 else "white",
            linewidth=1.4 if net > 0 else 0.8, zorder=4,
        )
    handles = [
        Line2D([], [], marker="o", linestyle="", markersize=8, color="white",
               markeredgecolor=INK, markeredgewidth=1.4, label="The van takes bikes"),
        Line2D([], [], marker="o", linestyle="", markersize=8, color=INK,
               markeredgecolor="white", label="The van leaves bikes"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=9, frameon=True, framealpha=0.9,
              edgecolor="none", labelcolor=INK)
    if credit:
        ax.text(
            0.005, 0.008, credit, transform=ax.transAxes, ha="left", va="bottom",
            fontsize=7, color=MUTED,
            path_effects=[patheffects.withStroke(linewidth=2, foreground="white")],
        )
    _title(
        ax, "The van's day, from morning to evening",
        "The line is the route, with a new colour for every hour, and a bigger dot is more bikes.",
    )
    _name_stations(fig, ax, stations, count=4)
    return fig


def search_figure(
    histories: dict[str, list[list[float]]], nothing: float, greedy: float, days: int
) -> Figure:
    """How the lost trips fall as each search tries more routes.

    With several runs of a search the line is their average, and the band
    around it goes from the best run to the worst.
    """
    fig = Figure(figsize=(8, 3.8), layout="constrained")
    ax = fig.subplots()
    every = np.array([history for runs in histories.values() for history in runs])
    tries = every.shape[1]
    several = any(len(runs) > 1 for runs in histories.values())
    ax.axhline(greedy, color=MUTED, linewidth=1.3, linestyle=(0, (4, 3)))
    ax.text(tries, greedy, "Always to where it helps most right now", color=MUTED,
            fontsize=9, va="bottom", ha="right")
    for (name, runs), colour in zip(histories.items(), (BLUE, ORANGE), strict=False):
        runs = np.array(runs)
        count = range(1, tries + 1)
        ax.fill_between(count, runs.min(axis=0), runs.max(axis=0), color=colour, alpha=0.18,
                        linewidth=0)
        ax.plot(count, runs.mean(axis=0), color=colour, linewidth=2, label=name)
    fig.legend(loc="outside lower center", ncols=2, fontsize=9, frameon=False, labelcolor=INK)
    top = max(greedy, every[:, 0].max())
    ax.set_xlim(0, tries)
    ax.set_ylim(every.min() * 0.9, top * 1.06 if top > 0 else 1)
    ax.xaxis.set_major_formatter(thousands)
    ax.set_xlabel("Routes tried", color=MUTED, fontsize=9)
    _tidy(ax)
    _title(
        ax, "The searches find a better route, a little at a time",
        f"Trips lost per day on the {days} days the searches look at. "
        + ("The band goes from the best run to the worst." if several
           else f"With no van at all it is {nothing:,.0f}."),
    )
    return fig
