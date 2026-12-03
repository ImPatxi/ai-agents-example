"""Consultas de solo lectura, parametrizadas y validadas, sobre la BD del juego."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import Engine, create_engine, text

from .redact import redact

MAX_ROWS = 200
MAX_JUGADORES = 10
MAX_DIAS = 92
_CID = re.compile(r"[A-Z0-9]{8}")


class ErrorConsulta(ValueError):
    """Error de validación con mensaje apto para devolver al modelo."""


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600)


def _validar_cid(citizenid: str) -> str:
    if not isinstance(citizenid, str) or not _CID.fullmatch(citizenid):
        raise ErrorConsulta("citizenid no válido: deben ser 8 caracteres en mayúsculas o dígitos.")
    return citizenid


_ESC = "!"  # escape portable: en MariaDB la barra invertida ya es escape dentro de los literales
MAX_TOKENS = 4


def _escapar_like(s: str) -> str:
    return s.replace(_ESC, _ESC * 2).replace("%", _ESC + "%").replace("_", _ESC + "_")


def _filas(engine: Engine, sql: str, **params) -> list[dict]:
    with engine.connect() as con:
        return [dict(r._mapping) for r in con.execute(text(sql), params)]


_COLS_JUGADOR = "citizenid, nombre, apellido, trabajo, banco, efectivo"


def buscar_jugador(engine: Engine, *, citizenid: str | None = None, nombre: str | None = None) -> dict:
    if citizenid is not None and nombre:
        raise ErrorConsulta("Indica un citizenid o un nombre, no ambos.")
    if citizenid is not None:
        filas = _filas(engine, f"SELECT {_COLS_JUGADOR} FROM jugadores WHERE citizenid = :c", c=_validar_cid(citizenid))
        return redact({"total": len(filas), "jugadores": filas})
    tokens = (nombre or "").split()[:MAX_TOKENS]
    if not tokens:
        raise ErrorConsulta("Indica un citizenid o un nombre.")
    # Cada palabra debe aparecer en el nombre o en el apellido: "Carlos Pérez" encuentra a Carlos Pérez.
    condiciones = " AND ".join(
        f"(nombre LIKE :p{i} ESCAPE '{_ESC}' OR apellido LIKE :p{i} ESCAPE '{_ESC}')" for i in range(len(tokens))
    )
    params = {f"p{i}": f"%{_escapar_like(t)}%" for i, t in enumerate(tokens)}
    total = _filas(engine, f"SELECT COUNT(*) AS n FROM jugadores WHERE {condiciones}", **params)[0]["n"]
    filas = _filas(
        engine,
        f"SELECT {_COLS_JUGADOR} FROM jugadores WHERE {condiciones} "
        f"ORDER BY apellido, nombre, citizenid LIMIT {MAX_JUGADORES}",
        **params,
    )
    return redact({"total": total, "jugadores": filas})


def _iso(v) -> str:
    return v.isoformat(sep=" ") if isinstance(v, datetime) else str(v)


def movimientos_banco(engine: Engine, citizenid: str, desde: date, hasta: date) -> dict:
    """Movimientos entre dos fechas incluidas. Devuelve {total, truncado, movimientos}."""
    _validar_cid(citizenid)
    if desde > hasta:
        raise ErrorConsulta("La fecha 'desde' es posterior a 'hasta'.")
    if (hasta - desde).days >= MAX_DIAS:
        raise ErrorConsulta(f"El rango máximo es de {MAX_DIAS} días.")
    where = "WHERE citizenid = :c AND fecha >= :d AND fecha < :h"
    params = {"c": citizenid, "d": desde.isoformat(), "h": (hasta + timedelta(days=1)).isoformat()}
    total = _filas(engine, f"SELECT COUNT(*) AS n FROM movimientos_banco {where}", **params)[0]["n"]
    filas = _filas(
        engine,
        f"SELECT fecha, tipo, importe, concepto FROM movimientos_banco {where} ORDER BY fecha DESC, id DESC LIMIT {MAX_ROWS}",
        **params,
    )
    movimientos = [{**f, "fecha": _iso(f["fecha"])} for f in filas]
    return redact({"total": total, "truncado": total > len(movimientos), "movimientos": movimientos})


def vehiculos_jugador(engine: Engine, citizenid: str) -> list[dict]:
    filas = _filas(
        engine,
        "SELECT matricula, modelo, en_garaje, garaje FROM vehiculos WHERE citizenid = :c ORDER BY matricula",
        c=_validar_cid(citizenid),
    )
    return redact([{**f, "en_garaje": bool(f["en_garaje"])} for f in filas])
