"""Shared test data.

tests/data/trips_sample.csv holds 18 rows in the published format: 12 valid
trips followed by 6 rows that each break one rule (too short, duplicate,
duration mismatch, position outside Oslo, unreadable time, missing station).
"""

import urllib.error
import urllib.request
from pathlib import Path

import pytest

from bysykkel.capacity import load_capacity
from bysykkel.days import build_days
from bysykkel.db import connect, open_read_only
from bysykkel.load import build_models, load_month
from bysykkel.weather import load_weather

SAMPLE = Path(__file__).parent / "data" / "trips_sample.csv"
VALID_ROWS = 12


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """The tests never leave this machine. Anything that tries is told it is unreachable."""
    real_urlopen = urllib.request.urlopen

    def local_only(request, *args, **kwargs):
        url = request if isinstance(request, str) else request.full_url
        if url.startswith(("http://127.0.0.1", "http://localhost")):
            return real_urlopen(request, *args, **kwargs)
        raise urllib.error.URLError("the tests run without network")

    monkeypatch.setattr(urllib.request, "urlopen", local_only)


@pytest.fixture
def sample_csv() -> Path:
    return SAMPLE


@pytest.fixture
def clean_csv(tmp_path: Path) -> Path:
    """Only the valid rows of the sample."""
    lines = SAMPLE.read_text(encoding="utf-8").splitlines(keepends=True)
    path = tmp_path / "clean.csv"
    path.write_text("".join(lines[: VALID_ROWS + 1]), encoding="utf-8")
    return path


@pytest.fixture
def con(sample_csv: Path):
    """An in-memory database with the sample loaded and the clean tables built."""
    connection = connect()
    load_month(connection, sample_csv, "2026-06")
    build_models(connection)
    yield connection
    connection.close()


@pytest.fixture
def data_dir(sample_csv: Path, tmp_path: Path) -> Path:
    """A data folder with a database file built from the sample, weather and station sizes too."""
    folder = tmp_path / "data"
    connection = connect(folder / "bysykkel.duckdb")
    load_month(connection, sample_csv, "2026-06")
    build_models(connection)
    load_weather(connection, SAMPLE.parent / "weather_sample.json")
    load_capacity(connection, SAMPLE.parent / "station_information_sample.json")
    build_days(connection)
    connection.close()
    return folder


@pytest.fixture
def read_only_con(data_dir: Path):
    """The sample database opened so that nothing in it can be changed."""
    connection = open_read_only(data_dir / "bysykkel.duckdb")
    yield connection
    connection.close()
