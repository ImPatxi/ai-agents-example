from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from synth.generate import generate, to_sql

SCHEMA = Path(__file__).parents[1] / "src" / "game_mcp" / "schema.sql"


def seed_sqlite_file(path: Path) -> None:
    import sqlite3

    con = sqlite3.connect(path)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    con.executescript(to_sql(generate()))
    con.commit()
    con.close()


@pytest.fixture(scope="session")
def datos():
    return generate()


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    raw = eng.raw_connection()
    raw.executescript(SCHEMA.read_text(encoding="utf-8"))
    raw.executescript(to_sql(generate()))
    raw.commit()
    raw.close()
    return eng
