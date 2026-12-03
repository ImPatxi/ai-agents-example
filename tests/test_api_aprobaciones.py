import asyncio

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from staff_agent.api import create_app, hash_clave
from staff_agent.graph import PropuestaReembolso, build_graph
from staff_agent.propuestas import EstadoPropuesta, RegistroPropuestas
from tests.fakes import FakeStructuredModel, ScriptedToolModel

REEMBOLSO = PropuestaReembolso(es_reembolso=True, citizenid="ABCD1234", importe=5000, motivo="caída del servidor")
CLAVES = {"ana": "k-ana", "luis": "k-luis", "marta": "k-marta"}


def _grafo(registro, checkpointer=None):
    async def validar_jugador(cid):
        return True

    return build_graph(
        FakeStructuredModel(script=[AIMessage("accion")], salida=REEMBOLSO), ScriptedToolModel(script=[AIMessage("x")]),
        [], checkpointer or MemorySaver(), registro=registro, validar_jugador=validar_jugador,
    )


@pytest.fixture
def registro(tmp_path):
    return RegistroPropuestas(f"sqlite:///{(tmp_path / 'agente.db').as_posix()}")


@pytest.fixture
def client(registro):
    app = create_app(graph=_grafo(registro), staff_keys={s: hash_clave(k) for s, k in CLAVES.items()}, registro=registro)
    with TestClient(app) as c:
        yield c


def _como(staff):
    return {"X-API-Key": CLAVES[staff]}


def _proponer(client, thread="t1", staff="ana"):
    return client.post("/chat", json={"mensaje": "devuélvele 5000 a ABCD1234", "thread_id": thread}, headers=_como(staff))


def _decidir(client, pid, staff, aprobado=True):
    return client.post("/aprobaciones", json={"propuesta_id": pid, "aprobado": aprobado, "comentario": ""}, headers=_como(staff))


def test_identidad_sale_de_la_clave(client):
    assert client.get("/yo", headers=_como("luis")).json() == {"staff_id": "luis"}
    assert client.get("/yo", headers={"X-API-Key": "inventada"}).status_code == 401
    # Una cabecera X-Staff-Id ya no sirve para suplantar a nadie.
    r = client.get("/yo", headers={**_como("ana"), "X-Staff-Id": "luis"})
    assert r.json() == {"staff_id": "ana"}


def test_chat_devuelve_pendiente(client):
    r = _proponer(client).json()
    assert r["categoria"] == "accion"
    assert r["pendiente"]["importe"] == 5000 and r["pendiente"]["solicitado_por"] == "ana"


def test_chat_con_pendiente(client):
    _proponer(client)
    r = client.post("/chat", json={"mensaje": "otra cosa", "thread_id": "t1"}, headers=_como("ana"))
    assert r.status_code == 409


def test_aprobar_dos_revisores(client):
    pid = _proponer(client).json()["pendiente"]["id"]
    r1 = _decidir(client, pid, "luis")
    assert r1.status_code == 200 and r1.json()["estado"] == "pendiente"
    r2 = _decidir(client, pid, "marta").json()
    assert r2["estado"] == "aprobada" and "aprobado" in r2["mensaje"]
    assert client.get("/pendientes", headers=_como("ana")).json() == []


def test_rechazo_tras_una_aprobacion_api(client):
    pid = _proponer(client).json()["pendiente"]["id"]
    _decidir(client, pid, "luis")
    r = _decidir(client, pid, "marta", aprobado=False).json()
    assert r["estado"] == "rechazada" and "rechazado" in r["mensaje"]


def test_aprobar_resuelta_409(client):
    pid = _proponer(client).json()["pendiente"]["id"]
    _decidir(client, pid, "luis", aprobado=False)
    assert _decidir(client, pid, "marta").status_code == 409


def test_mismo_revisor_no_cuenta(client):
    pid = _proponer(client).json()["pendiente"]["id"]
    _decidir(client, pid, "luis")
    r = _decidir(client, pid, "luis")
    assert r.status_code == 409 and "otro miembro" in r.json()["detail"]


def test_solicitante_no_aprueba(client):
    pid = _proponer(client).json()["pendiente"]["id"]
    assert _decidir(client, pid, "ana").status_code == 409


def test_aprobar_sin_pendiente(client):
    assert _decidir(client, "no-existe", "luis").status_code == 404


def test_pendientes_lista(client, registro):
    _proponer(client, "a")
    registro.crear("b", "reembolso", "ZZZZ0000", 100, "otro motivo", "marta")
    assert {p["thread_id"] for p in client.get("/pendientes", headers=_como("luis")).json()} == {"a", "b"}


def test_propuesta_huerfana_tras_reinicio(registro):
    """Reinicio con MemorySaver: el registro dice pendiente pero el checkpoint ya no tiene la pausa."""
    claves = {s: hash_clave(k) for s, k in CLAVES.items()}
    with TestClient(create_app(graph=_grafo(registro), staff_keys=claves, registro=registro)) as c:
        pid = _proponer(c).json()["pendiente"]["id"]
    with TestClient(create_app(graph=_grafo(registro), staff_keys=claves, registro=registro)) as c:  # "reinicio"
        r = _decidir(c, pid, "luis")
        assert r.status_code == 409 and "anulada" in r.json()["detail"]
        assert registro.obtener(pid)["estado"] == EstadoPropuesta.RECHAZADA
        assert registro.obtener(pid)["aprobaciones"] == [{**registro.obtener(pid)["aprobaciones"][0]}]  # solo la anulación
        assert _proponer(c).status_code == 200  # la conversación no queda bloqueada


def test_reanudar_es_idempotente(client, registro, monkeypatch):
    pid = _proponer(client).json()["pendiente"]["id"]
    _decidir(client, pid, "luis")
    # La segunda aprobación se registra pero la reanudación falla (p. ej. caída de Postgres).
    registro.aprobar(pid, "marta", "")
    r = client.post(f"/propuestas/{pid}/reanudar", headers=_como("ana"))
    assert r.status_code == 200 and r.json()["estado"] == "aprobada"
    assert client.post(f"/propuestas/{pid}/reanudar", headers=_como("ana")).status_code == 200  # otra vez: sin efecto


def test_no_duplica_propuesta_igual(client):
    pid = _proponer(client, "a").json()["pendiente"]["id"]
    r = _proponer(client, "b").json()
    assert r["pendiente"] is None and pid[:8] in r["respuesta"]
