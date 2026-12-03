import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from staff_agent.graph import MENSAJE_ACCION_NO_HABILITADA, PropuestaReembolso, build_graph
from staff_agent.propuestas import EstadoPropuesta, RegistroPropuestas
from tests.fakes import FakeStructuredModel, ScriptedToolModel

CID = "ABCD1234"


@pytest.fixture
def registro(tmp_path):
    return RegistroPropuestas(f"sqlite:///{(tmp_path / 'agente.db').as_posix()}")


def _grafo(registro, propuesta, existe=True):
    async def validar_jugador(cid):
        return existe

    router = FakeStructuredModel(script=[AIMessage("accion")], salida=propuesta)
    return build_graph(
        router, ScriptedToolModel(script=[AIMessage("x")]), [], MemorySaver(),
        registro=registro, validar_jugador=validar_jugador,
    )


REEMBOLSO = PropuestaReembolso(es_reembolso=True, citizenid=CID, importe=5000, motivo="caída del servidor")
CFG = {"configurable": {"thread_id": "t1"}}


async def _proponer(g):
    return await g.ainvoke({"messages": [HumanMessage("devuélvele 5000 a ABCD1234")], "solicitado_por": "ana"}, CFG)


async def test_reembolso_interrumpe(registro):
    estado = await _proponer(_grafo(registro, REEMBOLSO))
    (intr,) = estado["__interrupt__"]
    assert intr.value["propuesta"]["importe"] == 5000
    p = registro.pendiente_de("t1")
    assert p["citizenid"] == CID and p["solicitado_por"] == "ana"


async def test_dos_aprobaciones_completan(registro):
    g = _grafo(registro, REEMBOLSO)
    await _proponer(g)
    pid = registro.pendiente_de("t1")["id"]

    registro.aprobar(pid, "luis", "ok")
    estado = await g.ainvoke(Command(resume={"aprobado": True, "revisor": "luis"}), CFG)
    assert estado.get("__interrupt__")  # falta la segunda aprobación

    registro.aprobar(pid, "marta", "")
    estado = await g.ainvoke(Command(resume={"aprobado": True, "revisor": "marta"}), CFG)
    assert not estado.get("__interrupt__")
    final = estado["messages"][-1].content
    assert "aprobado" in final and "luis" in final and "marta" in final
    assert registro.obtener(pid)["estado"] == EstadoPropuesta.APROBADA
    assert len(registro.pendientes()) == 0  # la reanudación no crea una segunda propuesta


async def test_rechazo_tras_una_aprobacion(registro):
    g = _grafo(registro, REEMBOLSO)
    await _proponer(g)
    pid = registro.pendiente_de("t1")["id"]
    registro.aprobar(pid, "luis", "")
    await g.ainvoke(Command(resume={"aprobado": True}), CFG)
    registro.rechazar(pid, "marta", "sin pruebas")
    estado = await g.ainvoke(Command(resume={"aprobado": False}), CFG)
    assert "rechazado" in estado["messages"][-1].content
    assert registro.obtener(pid)["estado"] == EstadoPropuesta.RECHAZADA


@pytest.mark.parametrize(
    ("propuesta", "existe"),
    [
        (PropuestaReembolso(es_reembolso=True, citizenid=CID, importe=0, motivo="m"), True),
        (PropuestaReembolso(es_reembolso=True, citizenid=CID, importe=2_000_000, motivo="m"), True),
        (PropuestaReembolso(es_reembolso=True, citizenid="x", importe=100, motivo="m"), True),
        (PropuestaReembolso(es_reembolso=True, citizenid=CID, importe=100, motivo="m"), False),
        (PropuestaReembolso(es_reembolso=True, citizenid=CID, importe=100, motivo=None), True),
    ],
)
async def test_propuesta_invalida_no_interrumpe(registro, propuesta, existe):
    estado = await _proponer(_grafo(registro, propuesta, existe))
    assert not estado.get("__interrupt__")
    assert registro.pendientes() == []
    assert estado["messages"][-1].content  # explica qué falta


async def test_otra_accion_no_habilitada(registro):
    estado = await _proponer(_grafo(registro, PropuestaReembolso(es_reembolso=False)))
    assert estado["messages"][-1].content == MENSAJE_ACCION_NO_HABILITADA
    assert registro.pendientes() == []
