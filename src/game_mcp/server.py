"""Servidor MCP de solo lectura para el staff del servidor."""

from __future__ import annotations

import json
import logging
from datetime import date

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from . import db

log = logging.getLogger(__name__)


def _fecha(valor: str, campo: str) -> date:
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise ToolError(f"Fecha no válida en '{campo}': usa el formato AAAA-MM-DD.") from None


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def build_server(engine: Engine) -> FastMCP:
    mcp = FastMCP("game-mcp")

    def _ejecutar(fn, *args, **kwargs) -> str:
        try:
            return _json(fn(engine, *args, **kwargs))
        except db.ErrorConsulta as e:
            raise ToolError(str(e)) from None
        except SQLAlchemyError:
            log.exception("Error de base de datos en %s", fn.__name__)
            raise ToolError("Error interno de base de datos.") from None

    @mcp.tool()
    def buscar_jugador(citizenid: str | None = None, nombre: str | None = None) -> str:
        """Busca jugadores por citizenid exacto (8 caracteres) o por nombre (palabras sueltas o nombre completo), no ambos.
        Devuelve {total, jugadores}: como máximo 10 jugadores con citizenid, nombre, apellido, trabajo, banco y efectivo."""
        return _ejecutar(db.buscar_jugador, citizenid=citizenid, nombre=nombre)

    @mcp.tool()
    def movimientos_banco(citizenid: str, desde: str, hasta: str) -> str:
        """Movimientos bancarios de un jugador entre dos fechas AAAA-MM-DD (ambas incluidas, máximo 92 días).
        Devuelve {total, truncado, movimientos}: como máximo 200 movimientos, del más reciente al más antiguo.
        Si truncado es true, la lista está incompleta: no sumes importes como si fuera el total."""
        return _ejecutar(db.movimientos_banco, citizenid, _fecha(desde, "desde"), _fecha(hasta, "hasta"))

    @mcp.tool()
    def vehiculos_jugador(citizenid: str) -> str:
        """Vehículos de un jugador: matrícula, modelo, si está guardado y en qué garaje."""
        return _ejecutar(db.vehiculos_jugador, citizenid)

    return mcp
