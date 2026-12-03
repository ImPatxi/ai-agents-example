import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver

from staff_agent.api import create_app, hash_clave

CLAVES = {'ana': hash_clave('secreta')}
from staff_agent.graph import build_graph
from game_mcp import db
from tests.fakes import ScriptedToolModel, tool_call


@pytest.fixture
def client(engine, datos):
    cid = datos["jugadores"][0]["citizenid"]

    @tool
    def buscar_jugador(citizenid: str | None = None, nombre: str | None = None) -> dict:
        """Busca jugadores."""
        return db.buscar_jugador(engine, citizenid=citizenid, nombre=nombre)

    script = [
        tool_call("buscar_jugador", {"citizenid": cid}, 0), AIMessage("Respuesta 1"),
        tool_call("buscar_jugador", {"citizenid": cid}, 1), AIMessage(content=[{"type": "text", "text": "Respuesta 2"}]),
    ]
    graph = build_graph(FakeListChatModel(responses=["datos"]), ScriptedToolModel(script=script), [buscar_jugador], MemorySaver())
    with TestClient(create_app(graph=graph, staff_keys=CLAVES), headers={"X-API-Key": "secreta"}) as c:
        yield c


def test_sin_clave_401(client):
    r = client.post("/chat", json={"mensaje": "hola", "thread_id": "t"}, headers={"X-API-Key": "mala"})
    assert r.status_code == 401


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_chat_ok(client):
    r = client.post("/chat", json={"mensaje": "¿Cuánto dinero tiene?", "thread_id": "t1"})
    assert r.status_code == 200
    assert r.json() == {"respuesta": "Respuesta 1", "categoria": "datos", "herramientas": ["buscar_jugador"], "fuentes": [], "pendiente": None}


@pytest.mark.parametrize("body", [{"mensaje": "", "thread_id": "t"}, {"mensaje": "x" * 2001, "thread_id": "t"}, {"mensaje": "hola"}])
def test_chat_invalido(client, body):
    assert client.post("/chat", json=body).status_code == 422


def test_chat_misma_conversacion(client):
    client.post("/chat", json={"mensaje": "uno", "thread_id": "t2"})
    r = client.post("/chat", json={"mensaje": "dos", "thread_id": "t2"})
    # Solo se listan las herramientas de este turno y el contenido en bloques se devuelve como texto.
    assert r.json()["respuesta"] == "Respuesta 2"
    assert r.json()["herramientas"] == ["buscar_jugador"]


def test_create_app_exige_clave(monkeypatch):
    monkeypatch.delenv("STAFF_KEYS", raising=False)
    with pytest.raises(RuntimeError):
        create_app(graph=object())


def test_sin_clave_no_hay_identidad(client):
    r = client.post("/chat", json={"mensaje": "hola", "thread_id": "t"}, headers={"X-API-Key": ""})
    assert r.status_code == 401


def test_trazas_ordenadas(client):
    client.post("/chat", json={"mensaje": "dinero", "thread_id": "tr"})
    pasos = client.get("/trazas/tr").json()
    nodos = [p["nodo"] for p in pasos]
    assert nodos[:2] == ["router", "agente"] and "herramientas" in nodos
    assert pasos[0]["resumen"] == "categoría: datos"
    assert [p["paso"] for p in pasos] == sorted(p["paso"] for p in pasos)


def test_sirve_ui(tmp_path):
    (tmp_path / "index.html").write_text("<h1>UI del staff</h1>", encoding="utf-8")
    with TestClient(create_app(graph=object(), staff_keys=CLAVES, static_dir=tmp_path)) as c:
        assert "UI del staff" in c.get("/").text
        assert c.get("/health").json() == {"ok": True}  # las rutas de la API tienen prioridad


def test_lifespan_sin_graph_construye_registro(monkeypatch, tmp_path):
    from staff_agent import api as api_mod
    from staff_agent.propuestas import RegistroPropuestas

    registro = RegistroPropuestas(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    registro.crear("t", "reembolso", "ABCD1234", 10, "m", "ana")

    async def construir(pila):
        return object(), registro

    monkeypatch.setattr(api_mod, "_construir", construir)
    with TestClient(create_app(staff_keys=CLAVES), headers={"X-API-Key": "secreta"}) as c:
        assert [p["thread_id"] for p in c.get("/pendientes").json()] == ["t"]


def test_checkpointer_sin_pg_es_memoria(monkeypatch):
    import asyncio
    from contextlib import AsyncExitStack

    from staff_agent.api import _checkpointer

    monkeypatch.delenv("PG_URL", raising=False)

    async def crear():
        async with AsyncExitStack() as pila:
            return await _checkpointer(pila)

    assert isinstance(asyncio.run(crear()), MemorySaver)


def test_staff_keys_desde_entorno(monkeypatch):
    import json

    monkeypatch.setenv("STAFF_KEYS", json.dumps({"Luis": hash_clave("x")}))
    with TestClient(create_app(graph=object())) as c:
        assert c.get("/yo", headers={"X-API-Key": "x"}).json() == {"staff_id": "luis"}  # normalizado
