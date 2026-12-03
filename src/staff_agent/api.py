"""API HTTP del agente: chat, aprobaciones de acciones y trazas."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from .propuestas import ErrorAprobacion, EstadoPropuesta, RegistroPropuestas

STATIC = Path(__file__).parent / "static"
MENSAJE_PENDIENTE = "Propuesta registrada. Necesita la aprobación de dos miembros del staff distintos de quien la solicita."


class ChatIn(BaseModel):
    mensaje: str = Field(min_length=1, max_length=2000)
    thread_id: str = Field(min_length=1, max_length=100)


class ChatOut(BaseModel):
    respuesta: str
    categoria: str
    herramientas: list[str]
    fuentes: list[str]
    pendiente: dict | None = None


class DecisionIn(BaseModel):
    propuesta_id: str = Field(min_length=1, max_length=36)
    aprobado: bool
    comentario: str = Field(default="", max_length=500)


class DecisionOut(BaseModel):
    estado: str
    mensaje: str
    propuesta: dict


class PasoTraza(BaseModel):
    paso: int
    nodo: str
    resumen: str
    fecha: str


def hash_clave(clave: str) -> str:
    return hashlib.sha256(clave.encode()).hexdigest()


def _cargar_claves(staff_keys: dict[str, str] | None) -> dict[str, str]:
    """{staff_id: sha256(clave)} -> {sha256(clave): staff_id normalizado}. Una clave por persona:
    la identidad sale de la clave, así nadie puede aprobar en nombre de otro cambiando una cabecera."""
    origen = staff_keys if staff_keys is not None else json.loads(os.environ.get("STAFF_KEYS", "{}"))
    return {h.lower(): s.strip().casefold() for s, h in origen.items()}


def _herramientas_del_turno(mensajes: list) -> list[str]:
    inicio = max(i for i, m in enumerate(mensajes) if isinstance(m, HumanMessage))
    return [tc["name"] for m in mensajes[inicio:] if isinstance(m, AIMessage) for tc in m.tool_calls]


def _resumen(nodo: str, v: dict) -> str:
    ultimo = v.get("messages", [None])[-1]
    match nodo:
        case "router":
            return f"categoría: {v.get('categoria')}"
        case "agente":
            calls = getattr(ultimo, "tool_calls", None)
            return "pide " + ", ".join(tc["name"] for tc in calls) if calls else "responde"
        case "herramientas":
            return f"{sum(isinstance(m, ToolMessage) for m in v.get('messages', []))} resultados de herramientas acumulados"
        case "rag":
            return f"{len(v.get('fuentes', []))} fragmentos recuperados"
        case "verificador":
            return {"fin": "respuesta aceptada"}.get(v.get("siguiente"), f"rechazada: reintento en {v.get('siguiente')}")
        case "proponer":
            return f"propuesta {v['propuesta_id'][:8]}" if v.get("propuesta_id") else "sin propuesta válida"
        case "esperar_aprobacion":
            return "esperando aprobaciones"
        case _:
            return getattr(ultimo, "text", "")[:120] if ultimo is not None else ""


def create_app(graph=None, staff_keys: dict[str, str] | None = None, registro: RegistroPropuestas | None = None,
               static_dir: Path | None = None) -> FastAPI:
    claves = _cargar_claves(staff_keys)
    if not claves:
        raise RuntimeError("Falta STAFF_KEYS: la API expone datos de jugadores y no arranca sin claves de staff.")

    cabecera = APIKeyHeader(name="X-API-Key", auto_error=False)

    def staff(valor: str | None = Security(cabecera)) -> str:
        h = hash_clave(valor) if valor else ""
        for conocida, quien in claves.items():  # comparación en tiempo constante
            if hmac.compare_digest(h, conocida):
                return quien
        raise HTTPException(status_code=401, detail="Clave no válida.")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as pila:
            app.state.registro = registro
            if graph is not None:
                app.state.graph = graph
            else:
                app.state.graph, app.state.registro = await _construir(pila)
            yield

    app = FastAPI(title="ai-agents-example", lifespan=lifespan)
    protegido = [Depends(staff)]

    def _cfg(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def _salida(estado: dict) -> ChatOut:
        mensajes = estado["messages"]
        interrupciones = estado.get("__interrupt__") or []
        pendiente = interrupciones[0].value["propuesta"] if interrupciones else None
        respuesta = MENSAJE_PENDIENTE if pendiente else mensajes[-1].text
        return ChatOut(
            respuesta=respuesta,
            categoria=estado.get("categoria") or "",
            herramientas=_herramientas_del_turno(mensajes),
            fuentes=estado.get("fuentes", []),
            pendiente=pendiente,
        )

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    async def _espera_aprobacion(thread_id: str) -> bool:
        """¿El checkpoint de la conversación está detenido en un interrupt?"""
        estado = await app.state.graph.aget_state(_cfg(thread_id))
        return bool(estado.interrupts)

    @app.get("/yo")
    async def yo(quien: str = Depends(staff)) -> dict:
        return {"staff_id": quien}

    @app.post("/chat", response_model=ChatOut)
    async def chat(body: ChatIn, quien: str = Depends(staff)) -> ChatOut:
        reg = app.state.registro
        pendiente = reg.pendiente_de(body.thread_id) if reg is not None else None
        if pendiente is not None:
            if await _espera_aprobacion(body.thread_id):
                raise HTTPException(409, "Hay una propuesta pendiente en esta conversación.")
            reg.anular(pendiente["id"], "conversación sin pausa activa (reinicio)")  # huérfana: no bloquea el hilo
        elif reg is not None and await _espera_aprobacion(body.thread_id):
            raise HTTPException(409, "La conversación espera una reanudación: usa /propuestas/{id}/reanudar.")
        estado = await app.state.graph.ainvoke(
            {"messages": [HumanMessage(body.mensaje)], "solicitado_por": quien}, _cfg(body.thread_id)
        )
        return _salida(estado)

    @app.get("/pendientes", dependencies=protegido)
    async def pendientes() -> list[dict]:
        return app.state.registro.pendientes() if app.state.registro else []

    async def _reanudar(p: dict) -> DecisionOut:
        """Reanuda la conversación de una propuesta. Idempotente: si ya no está en pausa, no hace nada."""
        if await _espera_aprobacion(p["thread_id"]):
            estado = await app.state.graph.ainvoke(Command(resume={"propuesta_id": p["id"]}), _cfg(p["thread_id"]))
            mensaje = MENSAJE_PENDIENTE if estado.get("__interrupt__") else estado["messages"][-1].text
        elif p["estado"] == EstadoPropuesta.PENDIENTE:
            mensaje = MENSAJE_PENDIENTE
        else:
            mensaje = f"Propuesta {p['estado']}."
        p = app.state.registro.obtener(p["id"])
        return DecisionOut(estado=p["estado"], mensaje=mensaje, propuesta=p)

    def _registro():
        if app.state.registro is None:
            raise HTTPException(404, "Las acciones no están habilitadas.")
        return app.state.registro

    @app.post("/aprobaciones", response_model=DecisionOut)
    async def aprobaciones(body: DecisionIn, quien: str = Depends(staff)) -> DecisionOut:
        reg = _registro()
        p = reg.obtener(body.propuesta_id)
        if p is not None and p["estado"] == EstadoPropuesta.PENDIENTE and not await _espera_aprobacion(p["thread_id"]):
            # Registro y checkpoint desincronizados (p. ej. reinicio sin checkpointer persistente):
            # se anula en vez de aceptar una aprobación que nunca podría cerrarse.
            reg.anular(p["id"], "conversación sin pausa activa (reinicio)")
            raise HTTPException(
                409, "La conversación de esta propuesta ya no estaba en pausa: propuesta anulada. Vuelve a pedirla."
            )
        try:
            # Se registra antes de reanudar: el grafo solo relee el registro (ver esperar_aprobacion).
            accion = reg.aprobar if body.aprobado else reg.rechazar
            p = accion(body.propuesta_id, quien, body.comentario)
        except ErrorAprobacion as e:
            raise HTTPException(404 if e.codigo == "no_encontrada" else 409, str(e)) from None
        try:
            return await _reanudar(p)
        except Exception:
            raise HTTPException(
                503,
                f"Decisión registrada, pero no se pudo reanudar la conversación. "
                f"Reintenta con /propuestas/{p['id']}/reanudar.",
            ) from None

    @app.post("/propuestas/{propuesta_id}/reanudar", response_model=DecisionOut, dependencies=protegido)
    async def reanudar(propuesta_id: str) -> DecisionOut:
        p = _registro().obtener(propuesta_id)
        if p is None:
            raise HTTPException(404, "La propuesta no existe.")
        return await _reanudar(p)

    @app.get("/trazas/{thread_id}", response_model=list[PasoTraza], dependencies=protegido)
    async def trazas(thread_id: str) -> list[PasoTraza]:
        historial = [s async for s in app.state.graph.aget_state_history(_cfg(thread_id))][::-1]
        pasos = []
        for i, snap in enumerate(historial):
            resultado = historial[i + 1].values if i + 1 < len(historial) else snap.values
            for nodo in snap.next:
                if nodo != "__start__":
                    pasos.append(PasoTraza(paso=snap.metadata.get("step", i), nodo=nodo,
                                           resumen=_resumen(nodo, resultado), fecha=snap.created_at or ""))
        return pasos

    ui = static_dir or STATIC
    if (ui / "index.html").exists():
        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app


async def _checkpointer(pila: AsyncExitStack):
    """Postgres si hay PG_URL: las conversaciones y las aprobaciones pendientes sobreviven a un reinicio.
    MemorySaver solo para desarrollo (un reinicio perdería las interrupciones pendientes)."""
    pg = os.environ.get("PG_URL")
    if not pg:
        return MemorySaver()
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    # Pool en vez de una conexión única: peticiones concurrentes y reconexión si Postgres se reinicia.
    pool = AsyncConnectionPool(
        pg.replace("+psycopg", ""), max_size=10, open=False, check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open()
    pila.push_async_callback(pool.close)
    saver = AsyncPostgresSaver(pool)
    await saver.setup()
    return saver


async def _construir(pila: AsyncExitStack):
    """Grafo de producción: herramientas MCP, RAG, verificador y registro de propuestas."""
    from .graph import build_graph
    from .mcp_tools import abrir_herramientas_mcp, crear_validador_jugador
    from .models import get_model
    from .rag import crear_recuperador

    tools = await pila.enter_async_context(abrir_herramientas_mcp())
    registro = RegistroPropuestas(os.environ.get("AGENT_DB_URL", "sqlite:///agente.db"))
    graph = build_graph(
        get_model("router"), get_model("agent"), tools, await _checkpointer(pila),
        recuperador=crear_recuperador(),
        verificador_model=get_model("verificador") if os.environ.get("VERIFICAR", "1") != "0" else None,
        registro=registro, validar_jugador=crear_validador_jugador(tools),
    )
    return graph, registro
