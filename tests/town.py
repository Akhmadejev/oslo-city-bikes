"""The planner is tried on a made-up city of three stations in a row, a kilometre apart.

In the morning someone rides from North to South every quarter of an hour, so the
bikes pile up in the south and have to be driven back north. Middle is quiet.
"""

import numpy as np

from bysykkel import plan
from bysykkel.plan import STEPS, Van

NORTH, MIDDLE, SOUTH = 0, 1, 2
MORNING = slice(4, 24)  # 06:00 to 11:00


def city(capacity=(10, 10, 10), van: Van | None = None) -> plan.City:
    departures = np.zeros((STEPS, 3))
    arrivals = np.zeros((STEPS, 3))
    departures[MORNING, NORTH] = 1
    arrivals[MORNING, SOUTH] = 1
    latitude = np.array([59.93, 59.93 - 0.009, 59.93 - 0.018])
    longitude = np.full(3, 10.75)
    minutes, kilometres = plan.guessed_drive(latitude, longitude, van or Van(rush=1))
    return plan.City(
        ids=["n", "m", "s"],
        names=["North", "Middle", "South"],
        latitude=latitude,
        longitude=longitude,
        capacity=np.array(capacity),
        departures=departures,
        arrivals=arrivals,
        minutes=minutes,
        kilometres=kilometres,
    )


def rides(*trips: tuple[int, int, int], days: int = 1) -> plan.Days:
    """Trips given as (step, from, to), each taking one step, on every one of the days."""
    step, origin, destination = (np.tile(column, days) for column in zip(*trips, strict=True))
    log = plan.Trips(
        day=np.repeat(np.arange(days), len(trips)),
        start=step,
        origin=origin,
        end=step + 1,
        destination=destination,
        count=days,
    )
    return log.on(list(range(days)), 3)


def morning(days: int = 1) -> plan.Days:
    """The trips of the made-up city: one from North to South in every step of the morning."""
    return rides(*((step, NORTH, SOUTH) for step in range(MORNING.start, MORNING.stop)), days=days)
