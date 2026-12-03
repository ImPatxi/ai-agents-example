import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.exceptions import ToolError

from game_mcp.server import build_server
from tests.conftest import seed_sqlite_file

NOMBRES = {"buscar_jugador", "movimientos_banco", "vehiculos_jugador"}


def _texto(res) -> str:
    bloques = res[0] if isinstance(res, tuple) else res
    return bloques[0].text


async def test_lista_tres_herramientas(engine):
    tools = await build_server(engine).list_tools()
    assert {t.name for t in tools} == NOMBRES


async def test_call_buscar_jugador(engine, datos):
    cid = datos["jugadores"][0]["citizenid"]
    res = await build_server(engine).call_tool("buscar_jugador", {"citizenid": cid})
    assert json.loads(_texto(res))["total"] == 1


async def test_fecha_mal_formada(engine, datos):
    cid = datos["jugadores"][0]["citizenid"]
    with pytest.raises(ToolError, match="Fecha no válida"):
        await build_server(engine).call_tool("movimientos_banco", {"citizenid": cid, "desde": "ayer", "hasta": "2026-11-30"})


async def test_stdio_arranca(tmp_path):
    db = tmp_path / "game.db"
    seed_sqlite_file(db)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "game_mcp"],
        env={**os.environ, "GAME_DB_URL": f"sqlite:///{db.as_posix()}"},
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = await s.list_tools()
    assert {t.name for t in tools.tools} == NOMBRES


async def test_error_sql_no_se_filtra():
    from sqlalchemy import create_engine

    vacio = create_engine("sqlite://")
    with pytest.raises(ToolError) as e:
        await build_server(vacio).call_tool("buscar_jugador", {"citizenid": "ABCD1234"})
    assert str(e.value).endswith("Error interno de base de datos.")
    assert "SELECT" not in str(e.value) and "jugadores" not in str(e.value)
