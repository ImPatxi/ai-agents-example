import re
import sqlite3
from collections import Counter
from pathlib import Path

from synth.generate import generate, to_sql

SCHEMA = Path(__file__).parents[1] / "src" / "game_mcp" / "schema.sql"


def test_generate_determinista():
    assert generate(11) == generate(11)


def test_conteos():
    d = generate()
    assert len(d["jugadores"]) == 200
    assert len(d["movimientos_banco"]) >= 2000
    assert len(d["vehiculos"]) >= 250


def test_citizenid_formato():
    ids = [j["citizenid"] for j in generate()["jugadores"]]
    assert all(re.fullmatch(r"[A-Z0-9]{8}", i) for i in ids)
    assert len(set(ids)) == len(ids)


def test_fks():
    d = generate()
    ids = {j["citizenid"] for j in d["jugadores"]}
    assert all(m["citizenid"] in ids for m in d["movimientos_banco"])
    assert all(v["citizenid"] in ids for v in d["vehiculos"])


def test_sql_carga_en_sqlite():
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    con.executescript(to_sql(generate()))
    assert con.execute("SELECT COUNT(*) FROM jugadores").fetchone()[0] == 200


def test_hay_nombres_duplicados():
    c = Counter(j["nombre"] for j in generate()["jugadores"])
    assert c.most_common(1)[0][1] >= 12


def test_ficheros_docker_sincronizados():
    raiz = Path(__file__).parents[1] / "docker" / "mariadb"
    assert (raiz / "01-schema.sql").read_text(encoding="utf-8") == SCHEMA.read_text(encoding="utf-8")
    assert (raiz / "02-seed.sql").read_text(encoding="utf-8") == to_sql(generate())
