from datetime import date, timedelta

import pytest
from sqlalchemy import event

from game_mcp import db

from game_mcp.db import ErrorConsulta, buscar_jugador, movimientos_banco, vehiculos_jugador

PII = {"ip", "license", "discord"}
HOY = date(2026, 11, 30)


def _cid(datos):
    return datos["jugadores"][20]["citizenid"]


def test_buscar_por_citizenid(engine, datos):
    r = buscar_jugador(engine, citizenid=_cid(datos))
    assert r["total"] == 1
    assert r["jugadores"][0]["citizenid"] == _cid(datos)


def test_buscar_sin_parametros(engine):
    with pytest.raises(ErrorConsulta):
        buscar_jugador(engine)


@pytest.mark.parametrize("cid", ["abc", "ABCD1234'; --", "abcd1234"])
def test_citizenid_invalido(engine, cid):
    with pytest.raises(ErrorConsulta):
        buscar_jugador(engine, citizenid=cid)
    with pytest.raises(ErrorConsulta):
        vehiculos_jugador(engine, cid)


def test_buscar_nombre_escapa_comodines(engine):
    assert buscar_jugador(engine, nombre="%")["total"] == 0
    assert buscar_jugador(engine, nombre="_")["total"] == 0


def test_buscar_nombre_limita_y_cuenta(engine):
    r = buscar_jugador(engine, nombre="Carlos")
    assert len(r["jugadores"]) == 10
    assert r["total"] >= 12


def test_movimientos_rango_invalido(engine, datos):
    with pytest.raises(ErrorConsulta):
        movimientos_banco(engine, _cid(datos), HOY, HOY - timedelta(days=1))
    with pytest.raises(ErrorConsulta):
        movimientos_banco(engine, _cid(datos), HOY - timedelta(days=120), HOY)


def test_movimientos_max_rows(engine, datos):
    r = movimientos_banco(engine, _cid(datos), HOY - timedelta(days=91), HOY)
    movs = r["movimientos"]
    assert 0 < len(movs) <= 200 and r["total"] == len(movs) and r["truncado"] is False
    assert [m["fecha"] for m in movs] == sorted((m["fecha"] for m in movs), reverse=True)


def test_movimientos_truncado(engine, datos, monkeypatch):
    monkeypatch.setattr(db, "MAX_ROWS", 3)
    r = movimientos_banco(engine, _cid(datos), HOY - timedelta(days=91), HOY)
    assert len(r["movimientos"]) == 3 and r["total"] > 3 and r["truncado"] is True


def test_rango_92_dias_inclusivo(engine, datos):
    movimientos_banco(engine, _cid(datos), HOY - timedelta(days=91), HOY)
    with pytest.raises(ErrorConsulta):
        movimientos_banco(engine, _cid(datos), HOY - timedelta(days=92), HOY)


def test_sql_sin_barras_invertidas(engine):
    """MariaDB trata '\' como escape en literales: el SQL enviado no debe contenerlas."""
    enviados = []
    event.listen(engine, "before_cursor_execute", lambda c, cur, sql, *a: enviados.append(sql))
    buscar_jugador(engine, nombre="Carlos")
    assert enviados and not any("\\" in s for s in enviados)


def test_buscar_nombre_completo(engine, datos):
    j = next(j for j in datos["jugadores"] if j["nombre"] == "Carlos")
    r = buscar_jugador(engine, nombre=f"Carlos {j['apellido']}")
    assert j["citizenid"] in {x["citizenid"] for x in r["jugadores"]}


def test_buscar_ambos_parametros(engine, datos):
    with pytest.raises(ErrorConsulta):
        buscar_jugador(engine, citizenid=_cid(datos), nombre="Carlos")


def test_resultados_sin_pii(engine, datos):
    cid = _cid(datos)
    salidas = [
        *buscar_jugador(engine, citizenid=cid)["jugadores"],
        *movimientos_banco(engine, cid, HOY - timedelta(days=91), HOY)["movimientos"],
        *vehiculos_jugador(engine, cid),
    ]
    assert salidas
    assert all(PII.isdisjoint(s) for s in salidas)
