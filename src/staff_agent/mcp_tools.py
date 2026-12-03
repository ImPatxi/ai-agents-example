"""Herramientas del servidor game-mcp como herramientas de LangChain, sobre una sesión stdio persistente."""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

# El subproceso solo recibe lo que necesita: ni claves de API ni el resto del entorno.
_ENV_PERMITIDO = ("PATH", "SYSTEMROOT", "PYTHONPATH", "VIRTUAL_ENV")


def mcp_config() -> dict:
    env = {k: os.environ[k] for k in _ENV_PERMITIDO if k in os.environ}
    env["GAME_DB_URL"] = os.environ["GAME_DB_URL"]
    return {"game": {"transport": "stdio", "command": sys.executable, "args": ["-m", "game_mcp"], "env": env}}


@asynccontextmanager
async def abrir_herramientas_mcp() -> AsyncIterator[list[BaseTool]]:
    """Abre UNA sesión MCP durante la vida del contexto: sin un subproceso nuevo por llamada."""
    cliente = MultiServerMCPClient(mcp_config())
    async with cliente.session("game") as sesion:
        yield await load_mcp_tools(sesion)


def _texto(salida) -> str:
    """Las herramientas MCP devuelven str o una lista de bloques de contenido [{"type": "text", "text": ...}]."""
    if isinstance(salida, str):
        return salida
    return "".join(b.get("text", "") for b in salida if isinstance(b, dict))


def crear_validador_jugador(tools: list[BaseTool]):
    """Comprueba con la herramienta MCP buscar_jugador que un citizenid existe."""
    import json

    buscar = next((t for t in tools if t.name == "buscar_jugador"), None)
    if buscar is None:
        raise RuntimeError("El servidor MCP no expone buscar_jugador: no se pueden validar propuestas.")

    async def validar(citizenid: str) -> bool | None:
        """True/False si se pudo comprobar; None si el servidor MCP falló (no es lo mismo que "no existe")."""
        try:
            salida = await buscar.ainvoke({"citizenid": citizenid})
        except Exception:
            return None
        texto = _texto(salida)
        if "citizenid no válido" in texto:
            return False
        try:
            return json.loads(texto).get("total", 0) > 0
        except ValueError:
            return None

    return validar
