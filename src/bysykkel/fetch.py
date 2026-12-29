"""Download monthly trip files from Oslo City Bike's open data.

The operator publishes one CSV file per month. A file that is already on disk
is not downloaded again, so the step is safe to repeat.
"""

from __future__ import annotations

import shutil
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path

BASE_URL = "https://data.urbansharing.com/oslobysykkel.no/trips/v1"
USER_AGENT = "bysykkel-pipeline (open data, NLOD 2.0)"


def parse_month(month: str) -> date:
    """Turn 'YYYY-MM' into the first day of that month."""
    year, mon = month.split("-")
    return date(int(year), int(mon), 1)


def month_range(first: str, last: str) -> list[str]:
    """All months from first to last, both included, as 'YYYY-MM'."""
    start, end = parse_month(first), parse_month(last)
    if start > end:
        raise ValueError(f"first month {first} is after last month {last}")
    months = []
    year, mon = start.year, start.month
    while (year, mon) <= (end.year, end.month):
        months.append(f"{year:04d}-{mon:02d}")
        year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return months


def url_for(month: str) -> str:
    day = parse_month(month)
    return f"{BASE_URL}/{day.year:04d}/{day.month:02d}.csv"


class NotPublished(Exception):
    """The operator has no file for this month, for example outside the season."""


def _download(url: str, target: Path, headers: dict[str, str] | None = None) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, target.open("wb") as out:
            shutil.copyfileobj(response, out)
    except urllib.error.HTTPError as error:
        # The server answers 403 or 404 for a month it has no file for.
        if error.code in (403, 404):
            raise NotPublished(url) from error
        raise


def fetch_month(
    month: str,
    raw_dir: Path,
    *,
    overwrite: bool = False,
    download: Callable[[str, Path], None] = _download,
) -> Path:
    """Download one month of trips and return the path of the CSV file.

    The file is written under a temporary name and renamed when complete, so an
    interrupted download never leaves a half-written file that looks finished.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"trips_{month}.csv"
    if target.exists() and not overwrite:
        return target
    partial = target.with_suffix(".csv.part")
    download(url_for(month), partial)
    partial.replace(target)
    return target
