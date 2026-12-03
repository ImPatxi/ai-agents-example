"""Registro de propuestas de acción y sus aprobaciones.

Vive en la BD propia del agente (AGENT_DB_URL), nunca en la del juego: aprobar una propuesta la deja
registrada; aplicarla en el juego es un paso manual del staff, como manda su procedimiento.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal

from sqlalchemy import JSON, Column, DateTime, Integer, MetaData, String, Table, create_engine, insert, select, update

APROBACIONES_NECESARIAS = 2


class EstadoPropuesta(StrEnum):
    PENDIENTE = "pendiente"
    APROBADA = "aprobada"
    RECHAZADA = "rechazada"


CodigoError = Literal["no_encontrada", "resuelta", "mismo_revisor", "solicitante", "conflicto"]
_MENSAJES: dict[CodigoError, str] = {
    "no_encontrada": "La propuesta no existe.",
    "resuelta": "La propuesta ya está resuelta.",
    "mismo_revisor": "Ya has aprobado esta propuesta: hace falta otro miembro del staff.",
    "solicitante": "Quien solicita la propuesta no puede aprobarla.",
    "conflicto": "Otra persona ha decidido sobre esta propuesta a la vez. Vuelve a cargarla e inténtalo de nuevo.",
}
REVISOR_SISTEMA = "sistema"


class ErrorAprobacion(ValueError):
    def __init__(self, codigo: CodigoError):
        super().__init__(_MENSAJES[codigo])
        self.codigo = codigo


_meta = MetaData()
_propuestas = Table(
    "propuestas",
    _meta,
    Column("id", String(36), primary_key=True),
    Column("thread_id", String(100), nullable=False, index=True),
    Column("tipo", String(30), nullable=False),
    Column("citizenid", String(8), nullable=False),
    Column("importe", Integer, nullable=False),
    Column("motivo", String(500), nullable=False),
    Column("solicitado_por", String(50), nullable=False),
    Column("aprobaciones", JSON, nullable=False),
    Column("estado", String(12), nullable=False, index=True),
    # Concurrencia optimista: cada decisión exige la versión que leyó; si otra la cambió antes, conflicto.
    Column("version", Integer, nullable=False, default=0),
    Column("creada", DateTime(timezone=True), nullable=False),
    Column("resuelta", DateTime(timezone=True)),
)


def _norm(staff: str) -> str:
    return staff.strip().casefold()


def _ahora() -> datetime:
    return datetime.now(UTC)


def _fila(r) -> dict:
    d = dict(r._mapping)
    for k in ("creada", "resuelta"):
        if d[k] is not None:
            d[k] = d[k].isoformat()
    return d


class RegistroPropuestas:
    def __init__(self, url: str):
        self._engine = create_engine(url, pool_pre_ping=True)
        _meta.create_all(self._engine)

    def crear(self, thread_id: str, tipo: str, citizenid: str, importe: int, motivo: str, solicitado_por: str) -> dict:
        valores = dict(
            id=str(uuid.uuid4()), thread_id=thread_id, tipo=tipo, citizenid=citizenid, importe=importe,
            motivo=motivo, solicitado_por=_norm(solicitado_por), aprobaciones=[], estado=EstadoPropuesta.PENDIENTE,
            creada=_ahora(), resuelta=None, version=0,
        )
        with self._engine.begin() as con:
            con.execute(insert(_propuestas).values(**valores))
        return self.obtener(valores["id"])

    def obtener(self, id: str) -> dict | None:
        with self._engine.connect() as con:
            r = con.execute(select(_propuestas).where(_propuestas.c.id == id)).first()
        return _fila(r) if r else None

    def pendiente_de(self, thread_id: str) -> dict | None:
        with self._engine.connect() as con:
            r = con.execute(
                select(_propuestas).where(
                    _propuestas.c.thread_id == thread_id, _propuestas.c.estado == EstadoPropuesta.PENDIENTE
                )
            ).first()
        return _fila(r) if r else None

    def pendientes(self) -> list[dict]:
        with self._engine.connect() as con:
            filas = con.execute(
                select(_propuestas).where(_propuestas.c.estado == EstadoPropuesta.PENDIENTE).order_by(_propuestas.c.creada)
            ).all()
        return [_fila(r) for r in filas]

    def similar(self, citizenid: str, importe: int, horas: int = 24) -> dict | None:
        """Propuesta igual pendiente o aprobada en las últimas horas: evita pagar dos veces lo mismo."""
        desde = _ahora() - timedelta(hours=horas)
        with self._engine.connect() as con:
            r = con.execute(
                select(_propuestas).where(
                    _propuestas.c.citizenid == citizenid, _propuestas.c.importe == importe,
                    _propuestas.c.estado.in_([EstadoPropuesta.PENDIENTE, EstadoPropuesta.APROBADA]),
                    _propuestas.c.creada >= desde,
                ).order_by(_propuestas.c.creada.desc())
            ).first()
        return _fila(r) if r else None

    def comprobar(self, id: str, revisor: str, aprobado: bool) -> dict:
        """Valida una decisión sin aplicarla."""
        revisor = _norm(revisor)
        p = self.obtener(id)
        if p is None:
            raise ErrorAprobacion("no_encontrada")
        if p["estado"] != EstadoPropuesta.PENDIENTE:
            raise ErrorAprobacion("resuelta")
        if aprobado and revisor == p["solicitado_por"]:
            raise ErrorAprobacion("solicitante")
        if aprobado and revisor in {a["revisor"] for a in p["aprobaciones"]}:
            raise ErrorAprobacion("mismo_revisor")
        return p

    def _aplicar(self, p: dict, revisor: str, comentario: str, *, aprobado: bool) -> dict:
        """Escribe la decisión solo si la propuesta sigue en la versión leída (sin pisar decisiones simultáneas)."""
        entrada = {"revisor": _norm(revisor), "comentario": comentario, "fecha": _ahora().isoformat()}
        if aprobado:
            aprobaciones = [*p["aprobaciones"], entrada]
            listas = sum(1 for a in aprobaciones if not a.get("rechazo"))
            estado = EstadoPropuesta.APROBADA if listas >= APROBACIONES_NECESARIAS else EstadoPropuesta.PENDIENTE
        else:
            aprobaciones = [*p["aprobaciones"], {**entrada, "rechazo": True}]
            estado = EstadoPropuesta.RECHAZADA
        with self._engine.begin() as con:
            r = con.execute(
                update(_propuestas)
                .where(_propuestas.c.id == p["id"], _propuestas.c.version == p["version"],
                       _propuestas.c.estado == EstadoPropuesta.PENDIENTE)
                .values(aprobaciones=aprobaciones, estado=estado, version=p["version"] + 1,
                        resuelta=None if estado == EstadoPropuesta.PENDIENTE else _ahora())
            )
        if r.rowcount != 1:
            raise ErrorAprobacion("conflicto")
        return self.obtener(p["id"])

    def aprobar(self, id: str, revisor: str, comentario: str) -> dict:
        return self._aplicar(self.comprobar(id, revisor, aprobado=True), revisor, comentario, aprobado=True)

    def rechazar(self, id: str, revisor: str, comentario: str) -> dict:
        return self._aplicar(self.comprobar(id, revisor, aprobado=False), revisor, comentario, aprobado=False)

    def anular(self, id: str, motivo: str) -> dict:
        """Cierra como rechazada una propuesta cuya conversación ya no espera aprobación (p. ej. tras un reinicio)."""
        p = self.comprobar(id, REVISOR_SISTEMA, aprobado=False)
        return self._aplicar(p, REVISOR_SISTEMA, motivo, aprobado=False)
