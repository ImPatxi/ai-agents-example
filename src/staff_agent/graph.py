"""Grafo del agente.

router ─┬─ datos ────► agente ⇄ herramientas (máx. 5/turno) ─┐
        ├─ normativa ► rag ───────────────────────────────────┼─► verificador ─┬─ respaldada ─► fin
        └─ resto ────► respuesta fija                         │                ├─ rechazo 1 ──► reintento (rag | agente)
                                                              │                └─ rechazo 2 ──► "no puedo confirmarlo"
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.runnables import Runnable, RunnableWithFallbacks
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from .prompts import ACCION_PROMPT, AGENT_PROMPT, LIMITE_PROMPT, RAG_PROMPT
from .propuestas import EstadoPropuesta, RegistroPropuestas
from .router import conversacion_visible, make_router_node
from .state import AgentState, Categoria
from .verificador import CITA_INEXISTENTE, SIN_CITAS, formatear_evidencia, verificar

MAX_TOOL_CALLS = 5
MAX_REINTENTOS_VERIFICACION = 1
MENSAJE_LIMITE = (
    "No he podido completar la consulta con las búsquedas permitidas. "
    "Concreta un poco más (citizenid, fechas) y lo vuelvo a intentar."
)
MENSAJE_NO_SE = "No puedo confirmarlo con la información disponible."
RESPUESTAS_FIJAS: dict[Categoria, str] = {
    "normativa": "La consulta de normativa llegará en la próxima versión.",
    "accion": "Las acciones todavía no están habilitadas.",
    "fuera_de_alcance": "Solo puedo ayudar con consultas del staff del servidor.",
}


MENSAJE_ACCION_NO_HABILITADA = "Esa acción no está habilitada; solo puedo preparar reembolsos para aprobación."
IMPORTE_MAX = 1_000_000
_CID = re.compile(r"[A-Z0-9]{8}")


class PropuestaReembolso(BaseModel):
    es_reembolso: bool = Field(description="True si piden devolver o ingresar dinero a un jugador")
    citizenid: str | None = None
    importe: int | None = None
    motivo: str | None = None


def _problema(p: PropuestaReembolso) -> str | None:
    if not p.citizenid or not _CID.fullmatch(p.citizenid):
        return "Indica el citizenid del jugador (8 caracteres en mayúsculas o dígitos)."
    if p.importe is None or not 0 < p.importe <= IMPORTE_MAX:
        return f"Indica un importe entero entre 1 y {IMPORTE_MAX:,} $.".replace(",", ".")
    if not p.motivo or not p.motivo.strip():
        return "Indica el motivo del reembolso (necesario para el registro)."
    return None


class Recuperador(Protocol):
    async def arecuperar(self, pregunta: str) -> list[Document]: ...


def _bind_tools(model, tools: list[BaseTool]) -> Runnable:
    """bind_tools también sobre un modelo con fallbacks (with_fallbacks no expone bind_tools)."""
    if not tools:
        return model
    if isinstance(model, RunnableWithFallbacks):
        return model.runnable.bind_tools(tools).with_fallbacks(
            [f.bind_tools(tools) for f in model.fallbacks], exceptions_to_handle=model.exceptions_to_handle
        )
    return model.bind_tools(tools)


# Motivos de rechazo con texto fijo. El motivo libre del verificador NO se propaga: lo escribe un modelo
# que acaba de leer evidencia no confiable (tickets de jugadores) y sería una vía de inyección al system prompt.
_FEEDBACK = {
    CITA_INEXISTENTE: "citaste una fuente que no existe; cita solo números de la evidencia",
    SIN_CITAS: "no citaste fuentes; cita cada afirmación con [n]",
}
_FEEDBACK_GENERICO = "contiene afirmaciones que no están en la evidencia; usa solo lo que dice la evidencia o di que no lo sabes"
MAX_PREGUNTAS_CONTEXTO = 2  # preguntas del staff que se usan para buscar en la normativa


def _con_feedback(prompt: str, state: AgentState) -> str:
    fb = state.get("feedback")
    return f"{prompt}\n\nTu respuesta anterior fue rechazada por un verificador: {fb}. Corrígela." if fb else prompt


def _texto_conversacion(mensajes) -> str:
    return "\n".join(
        f"{'Staff' if isinstance(m, HumanMessage) else 'Asistente'}: {m.text}" for m in conversacion_visible(mensajes)
    )


def build_graph(
    router_model: BaseChatModel,
    agent_model: BaseChatModel | Runnable,
    tools: list[BaseTool],
    checkpointer=None,
    *,
    recuperador: Recuperador | None = None,
    verificador_model: BaseChatModel | None = None,
    registro: RegistroPropuestas | None = None,
    validar_jugador: Callable[[str], Awaitable[bool | None]] | None = None,
):
    modelo = _bind_tools(agent_model, tools)
    tool_node = ToolNode(tools, handle_tool_errors=True)
    fin_respuesta = "verificador" if verificador_model is not None else END

    def _entrada(state: AgentState, mensajes) -> list:
        return [SystemMessage(_con_feedback(AGENT_PROMPT, state)), *mensajes]

    async def agente(state: AgentState) -> dict:
        return {"messages": [await modelo.ainvoke(_entrada(state, state["messages"]))], "respondio": "agente"}

    async def herramientas(state: AgentState) -> dict:
        salida = await tool_node.ainvoke(state)
        return {**salida, "tool_calls_count": state.get("tool_calls_count", 0) + len(state["messages"][-1].tool_calls)}

    async def limite(state: AgentState) -> dict:
        # Las llamadas pendientes se responden con un error (cada tool_use queda emparejado)
        # y el modelo cierra con las herramientas aún enlazadas, como exige la API.
        pendientes = [
            ToolMessage(LIMITE_PROMPT, tool_call_id=tc["id"], name=tc["name"], status="error")
            for tc in state["messages"][-1].tool_calls
        ]
        respuesta = await modelo.ainvoke(_entrada(state, [*state["messages"], *pendientes]))
        if respuesta.tool_calls or not respuesta.text:
            respuesta = AIMessage(MENSAJE_LIMITE)
        # Se verifica igual que cualquier respuesta, pero sin derecho a otro reintento.
        return {"messages": [*pendientes, respuesta], "respondio": "agente", "reintentos": MAX_REINTENTOS_VERIFICACION}

    async def rag(state: AgentState) -> dict:
        preguntas = [m.text for m in state["messages"] if isinstance(m, HumanMessage)]
        consulta = " ".join(preguntas[-MAX_PREGUNTAS_CONTEXTO:])  # "¿y para el Fleeca?" busca con la pregunta previa
        docs = await recuperador.arecuperar(consulta)
        if not docs:
            return {"messages": [AIMessage(MENSAJE_NO_SE)], "respondio": None}
        evidencia = [d.page_content for d in docs]
        entrada = [
            SystemMessage(_con_feedback(RAG_PROMPT, state)),
            HumanMessage(f"{formatear_evidencia(evidencia)}\n\nConversación:\n{_texto_conversacion(state['messages'])}"),
        ]
        respuesta = await agent_model.ainvoke(entrada)
        return {
            "messages": [AIMessage(respuesta.text, usage_metadata=respuesta.usage_metadata)],
            "evidencia": evidencia,
            "fuentes": [f"{d.metadata.get('fuente')}#{d.metadata.get('seccion')}" for d in docs],
            "respondio": "rag",
        }

    async def verificador(state: AgentState) -> dict:
        mensajes = state["messages"]
        respuesta = mensajes[-1]
        es_rag = state.get("respondio") == "rag"
        if es_rag:
            evidencia = state.get("evidencia", [])
        else:  # resultados de herramientas de toda la conversación: "¿y en efectivo?" se responde con datos previos
            evidencia = [m.text for m in mensajes if isinstance(m, ToolMessage)]
        veredicto = await verificar(
            verificador_model, _texto_conversacion(mensajes[:-1]), respuesta.text, evidencia, exigir_cita=es_rag
        )
        if veredicto.respaldada:
            return {"siguiente": "fin"}
        quitar = RemoveMessage(id=respuesta.id)
        if state.get("reintentos", 0) < MAX_REINTENTOS_VERIFICACION:
            return {
                "messages": [quitar],
                "reintentos": state.get("reintentos", 0) + 1,
                "feedback": _FEEDBACK.get(veredicto.motivo, _FEEDBACK_GENERICO),
                "siguiente": state["respondio"],
            }
        return {"messages": [quitar, AIMessage(MENSAJE_NO_SE)], "siguiente": "fin", "fuentes": []}

    async def proponer(state: AgentState, config) -> dict:
        # Solo el último mensaje: extraer de toda la conversación convertiría un "¿ya está?" posterior
        # en una segunda propuesta idéntica (y un doble pago si se aprobara).
        ultimo = next(m for m in reversed(state["messages"]) if isinstance(m, HumanMessage))
        try:
            datos = await router_model.with_structured_output(PropuestaReembolso).ainvoke(
                [SystemMessage(ACCION_PROMPT), ultimo]
            )
        except Exception:  # importe decimal, JSON inválido...: se explica, no se devuelve un 500
            return {"messages": [AIMessage("No he entendido la petición. Indica citizenid, importe entero y motivo.")]}
        if not datos.es_reembolso:
            return {"messages": [AIMessage(MENSAJE_ACCION_NO_HABILITADA)]}
        problema = _problema(datos)
        if problema is None and validar_jugador is not None:
            existe = await validar_jugador(datos.citizenid)
            if existe is None:
                problema = "No he podido comprobar el jugador ahora mismo. Inténtalo de nuevo en un momento."
            elif not existe:
                problema = f"No existe ningún jugador con citizenid {datos.citizenid}."
        if problema is None and (igual := registro.similar(datos.citizenid, datos.importe)):
            problema = (
                f"Ya existe una propuesta igual ({igual['id'][:8]}, {igual['estado']}) de las últimas 24 h. "
                "No creo otra para no reembolsar dos veces."
            )
        if problema:
            return {"messages": [AIMessage(problema)]}
        p = registro.crear(
            config["configurable"]["thread_id"], "reembolso", datos.citizenid, datos.importe,
            datos.motivo.strip(), state.get("solicitado_por") or "desconocido",
        )
        return {"propuesta_id": p["id"]}

    async def esperar_aprobacion(state: AgentState) -> dict:
        # Al reanudar, LangGraph vuelve a ejecutar este nodo desde el principio y cada interrupt() ya
        # contestado devuelve su valor guardado. Por eso el nodo no aplica decisiones (lo hace la API,
        # validando revisores) y solo relee el registro: se detiene mientras la propuesta siga pendiente.
        while (p := registro.obtener(state["propuesta_id"]))["estado"] == EstadoPropuesta.PENDIENTE:
            interrupt({"propuesta": p})
        return {}

    async def cerrar_accion(state: AgentState) -> dict:
        p = registro.obtener(state["propuesta_id"])
        if p["estado"] == EstadoPropuesta.APROBADA:
            revisores = " y ".join(a["revisor"] for a in p["aprobaciones"])
            texto = (
                f"Reembolso de {p['importe']:,} $ a {p['citizenid']} aprobado por {revisores} "
                f"(propuesta {p['id'][:8]}). Queda registrado: aplícalo cuando el jugador esté desconectado."
            ).replace(",", ".")
        else:
            rechazo = p["aprobaciones"][-1]
            texto = f"Reembolso rechazado por {rechazo['revisor']}" + (f": {rechazo['comentario']}" if rechazo["comentario"] else ".")
        return {"messages": [AIMessage(texto)]}

    async def fija(state: AgentState) -> dict:
        return {"messages": [AIMessage(RESPUESTAS_FIJAS[state.get("categoria") or "fuera_de_alcance"])]}

    def tras_router(state: AgentState) -> str:
        if state["categoria"] == "datos":
            return "agente"
        if state["categoria"] == "normativa" and recuperador is not None:
            return "rag"
        if state["categoria"] == "accion" and registro is not None:
            return "proponer"
        return "fija"

    def tras_agente(state: AgentState) -> str:
        ultimo = state["messages"][-1]
        if not ultimo.tool_calls:
            return fin_respuesta
        if state.get("tool_calls_count", 0) + len(ultimo.tool_calls) > MAX_TOOL_CALLS:
            return "limite"
        return "herramientas"

    def tras_rag(state: AgentState) -> str:
        return fin_respuesta if state.get("respondio") == "rag" else END

    def tras_verificador(state: AgentState) -> str:
        return END if state["siguiente"] == "fin" else state["siguiente"]

    g = StateGraph(AgentState)
    g.add_node("router", make_router_node(router_model))
    g.add_node("agente", agente)
    g.add_node("herramientas", herramientas)
    g.add_node("limite", limite)
    g.add_node("fija", fija)
    g.add_edge(START, "router")
    destinos_router = ["agente", "fija"] + (["rag"] if recuperador else []) + (["proponer"] if registro else [])
    g.add_conditional_edges("router", tras_router, destinos_router)
    if registro is not None:
        g.add_node("proponer", proponer)
        g.add_node("esperar_aprobacion", esperar_aprobacion)
        g.add_node("cerrar_accion", cerrar_accion)
        g.add_conditional_edges(
            "proponer", lambda s: "esperar_aprobacion" if s.get("propuesta_id") else END, ["esperar_aprobacion", END]
        )
        g.add_edge("esperar_aprobacion", "cerrar_accion")
        g.add_edge("cerrar_accion", END)
    g.add_conditional_edges("agente", tras_agente, ["herramientas", "limite", fin_respuesta])
    g.add_edge("herramientas", "agente")
    g.add_edge("limite", fin_respuesta)
    g.add_edge("fija", END)
    if recuperador is not None:
        g.add_node("rag", rag)
        g.add_conditional_edges("rag", tras_rag, [fin_respuesta, END] if verificador_model else [END])
    if verificador_model is not None:
        g.add_node("verificador", verificador)
        destinos = ["agente", END] + (["rag"] if recuperador else [])
        g.add_conditional_edges("verificador", tras_verificador, destinos)
    return g.compile(checkpointer=checkpointer)
