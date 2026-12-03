"""Generador de datos sintéticos con el esquema de game-mcp. Nada aquí es real."""

from __future__ import annotations

import random
import string
import sys
from datetime import date, datetime, timedelta

from faker import Faker

TRABAJOS = ["policia", "ems", "mecanico", "taxista", "camionero", "abogado", "desempleado", "bombero"]
MODELOS = ["sultan", "panto", "mule", "contender", "sugoi", "komoda", "baller", "dubsta", "everon"]
GARAJES = ["Pillbox", "Legion Square", "Sandy Shores", "Paleto Bay", "Davis"]
TIPOS = ["deposito", "retirada", "transferencia"]
NOMBRE_REPETIDO = "Carlos"
N_REPETIDO = 14
FECHA_BASE = date(2026, 11, 30)


def _codigo(rng: random.Random, n: int = 8) -> str:
    return "".join(rng.choices(string.ascii_uppercase + string.digits, k=n))


def generate(seed: int = 11, n_jugadores: int = 200) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    fake = Faker("es_ES")
    fake.seed_instance(seed)

    ids: set[str] = set()
    jugadores = []
    for i in range(n_jugadores):
        cid = _codigo(rng)
        while cid in ids:
            cid = _codigo(rng)
        ids.add(cid)
        jugadores.append({
            "citizenid": cid,
            "nombre": NOMBRE_REPETIDO if i < N_REPETIDO else fake.first_name(),
            "apellido": fake.last_name(),
            "trabajo": rng.choice(TRABAJOS),
            "banco": rng.randint(0, 500_000),
            "efectivo": rng.randint(0, 20_000),
            "ip": fake.ipv4(),
            "license": "license:" + "".join(rng.choices("0123456789abcdef", k=40)),
            "discord": "discord:" + "".join(rng.choices(string.digits, k=18)),
            "creado": (FECHA_BASE - timedelta(days=rng.randint(30, 400))).isoformat(),
        })

    movimientos = []
    for j in jugadores:
        for _ in range(rng.randint(8, 14)):
            f = datetime.combine(FECHA_BASE, datetime.min.time()) - timedelta(minutes=rng.randint(0, 120 * 24 * 60))
            movimientos.append({
                "id": len(movimientos) + 1,
                "citizenid": j["citizenid"],
                "fecha": f.isoformat(sep=" "),
                "tipo": rng.choice(TIPOS),
                "importe": rng.randint(50, 60_000),
                "concepto": fake.sentence(nb_words=4).rstrip("."),
            })

    matriculas: set[str] = set()
    vehiculos = []
    for j in jugadores:
        for _ in range(rng.randint(1, 2)):
            m = _codigo(rng)
            while m in matriculas:
                m = _codigo(rng)
            matriculas.add(m)
            vehiculos.append({
                "matricula": m,
                "citizenid": j["citizenid"],
                "modelo": rng.choice(MODELOS),
                "en_garaje": rng.randint(0, 1),
                "garaje": rng.choice(GARAJES),
            })

    return {"jugadores": jugadores, "movimientos_banco": movimientos, "vehiculos": vehiculos}


def _lit(v: object) -> str:
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def to_sql(data: dict[str, list[dict]]) -> str:
    out = []
    for tabla in ("jugadores", "movimientos_banco", "vehiculos"):
        for fila in data[tabla]:
            cols = ", ".join(fila)
            vals = ", ".join(_lit(v) for v in fila.values())
            out.append(f"INSERT INTO {tabla} ({cols}) VALUES ({vals});")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(to_sql(generate()))
