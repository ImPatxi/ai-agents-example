"""Integración con Postgres real (checkpointer + registro). Solo corre si PG_TEST_URL está definido (job de CI)."""

import os
from contextlib import AsyncExitStack

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from staff_agent.api import _checkpointer
from staff_agent.graph import PropuestaReembolso, build_graph
from staff_agent.propuestas import EstadoPropuesta, RegistroPropuestas
from tests.fakes import FakeStructuredModel, ScriptedToolModel

PG = os.environ.get("PG_TEST_URL")
pytestmark = pytest.mark.skipif(not PG, reason="requiere PG_TEST_URL (Postgres real)")


async def test_aprobacion_sobrevive_a_un_reinicio(monkeypatch):
    monkeypatch.setenv("PG_URL", PG)
    registro = RegistroPropuestas(PG)
    propuesta = PropuestaReembolso(es_reembolso=True, citizenid="PGPG0001", importe=777, motivo="prueba postgres")

    async def validar(cid):
        return True

    def grafo(cp):
        return build_graph(FakeStructuredModel(script=[AIMessage("accion")], salida=propuesta),
                           ScriptedToolModel(script=[AIMessage("x")]), [], cp, registro=registro, validar_jugador=validar)

    cfg = {"configurable": {"thread_id": f"pg-{os.getpid()}"}}
    async with AsyncExitStack() as pila:
        estado = await grafo(await _checkpointer(pila)).ainvoke({"messages": [HumanMessage("reembolso")], "solicitado_por": "ana"}, cfg)
        pid = estado["__interrupt__"][0].value["propuesta"]["id"]
        registro.aprobar(pid, "luis", "")

    # "Reinicio": checkpointer y grafo nuevos sobre la misma BD.
    async with AsyncExitStack() as pila:
        g = grafo(await _checkpointer(pila))
        assert (await g.aget_state(cfg)).interrupts
        await g.ainvoke(Command(resume={}), cfg)
        registro.aprobar(pid, "marta", "")
        estado = await g.ainvoke(Command(resume={}), cfg)
    assert "aprobado" in estado["messages"][-1].text
    assert registro.obtener(pid)["estado"] == EstadoPropuesta.APROBADA
