from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from staff_agent.graph import build_graph
from staff_agent.mcp_tools import abrir_herramientas_mcp, mcp_config
from tests.conftest import seed_sqlite_file
from tests.fakes import ScriptedToolModel, tool_call


async def test_grafo_con_herramientas_mcp_reales(tmp_path, monkeypatch, datos):
    db = tmp_path / "game.db"
    seed_sqlite_file(db)
    monkeypatch.setenv("GAME_DB_URL", f"sqlite:///{db.as_posix()}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "no-debe-llegar-al-subproceso")
    assert "ANTHROPIC_API_KEY" not in mcp_config()["game"]["env"]
    async with abrir_herramientas_mcp() as tools:
        assert {t.name for t in tools} == {"buscar_jugador", "movimientos_banco", "vehiculos_jugador"}
        await _probar(tools, datos)


async def _probar(tools, datos):
    cid = datos["jugadores"][0]["citizenid"]
    script = [
        tool_call("vehiculos_jugador", {"citizenid": cid}, 0),
        tool_call("vehiculos_jugador", {"citizenid": "x"}, 1),
        AIMessage("fin"),
    ]
    g = build_graph(FakeListChatModel(responses=["datos"]), ScriptedToolModel(script=script), tools)
    msgs = (await g.ainvoke({"messages": [HumanMessage("coches")]}))["messages"]
    ok, err = [m for m in msgs if isinstance(m, ToolMessage)]
    suyas = [v["matricula"] for v in datos["vehiculos"] if v["citizenid"] == cid]
    assert suyas and all(m in str(ok.content) for m in suyas)
    assert err.status == "error" and "citizenid no válido" in str(err.content)
    assert msgs[-1].content == "fin"


async def test_validador_de_jugador_con_mcp_real(tmp_path, monkeypatch, datos):
    from staff_agent.mcp_tools import crear_validador_jugador

    db = tmp_path / "game.db"
    seed_sqlite_file(db)
    monkeypatch.setenv("GAME_DB_URL", f"sqlite:///{db.as_posix()}")
    async with abrir_herramientas_mcp() as tools:
        validar = crear_validador_jugador(tools)
        assert await validar(datos["jugadores"][0]["citizenid"]) is True
        assert await validar("ZZZZ9999") is False
        assert await validar("formato-malo") is False
