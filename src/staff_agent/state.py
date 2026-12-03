from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

Categoria = Literal["normativa", "datos", "accion", "fuera_de_alcance"]
CATEGORIAS: tuple[Categoria, ...] = ("normativa", "datos", "accion", "fuera_de_alcance")


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    categoria: Categoria | None
    tool_calls_count: int
    evidencia: list[str]  # textos que respaldan la respuesta del turno (RAG)
    fuentes: list[str]  # "fuente#seccion" citables
    reintentos: int  # reintentos tras un rechazo del verificador
    feedback: str | None  # motivo del último rechazo, para el reintento
    respondio: Literal["rag", "agente"] | None
    siguiente: Literal["fin", "rag", "agente"] | None
    solicitado_por: str | None  # miembro del staff que hace la petición (cabecera X-Staff-Id)
    propuesta_id: str | None  # propuesta de acción pendiente de aprobación en este turno


# Estado que se reinicia al empezar cada turno (lo aplica el router).
REINICIO_TURNO = {
    "tool_calls_count": 0, "evidencia": [], "fuentes": [], "reintentos": 0, "feedback": None, "propuesta_id": None,
}
