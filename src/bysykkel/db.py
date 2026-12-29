"""Database access: connect to DuckDB and run the SQL files shipped with the package."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import duckdb


def connect(db_path: Path | str = ":memory:") -> duckdb.DuckDBPyConnection:
    """Open the database, creating the file and the raw table if they do not exist."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute(read_sql("raw_trips"))
    return con


def read_sql(name: str) -> str:
    """Return the text of sql/<name>.sql."""
    return resources.files("bysykkel").joinpath("sql", f"{name}.sql").read_text(encoding="utf-8")


def open_read_only(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open the database so that nothing in it, or outside it, can be changed."""
    con = duckdb.connect(str(db_path), read_only=True)
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con
