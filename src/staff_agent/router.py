from __future__ import annotations

import re
import unicodedata

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage

from .prompts import ROUTER_PROMPT
from .state import CATEGORIAS, REINICIO_TURNO, AgentState, Categoria

CONTEXTO_ROUTER = 6  # mensajes de conversación que ve el router


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


def parse_categoria(texto: str) -> Categoria:
    for palabra in re.findall(r"[a-z_]+", _normalizar(texto or "")):
        if palabra in CATEGORIAS:
            return palabra  # type: ignore[return-value]
    return "fuera_de_alcance"


def conversacion_visible(mensajes: list[AnyMessage]) -> list[AnyMessage]:
    """Solo lo que se dijeron staff y agente: sin llamadas ni resultados de herramientas."""
    visibles = [
        m for m in mensajes
        if isinstance(m, HumanMessage) or (isinstance(m, AIMessage) and not m.tool_calls and m.text)
    ]
    return visibles[-CONTEXTO_ROUTER:]


def make_router_node(model: BaseChatModel):
    async def router(state: AgentState) -> dict:
        respuesta = await model.ainvoke([SystemMessage(ROUTER_PROMPT), *conversacion_visible(state["messages"])])
        # Empieza un turno nuevo: límite de herramientas, evidencia y reintentos son por turno.
        return {"categoria": parse_categoria(respuesta.text), **REINICIO_TURNO}

    return router
