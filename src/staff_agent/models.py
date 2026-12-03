"""Selección de modelo por rol, configurable por entorno, con fallback solo ante errores transitorios."""

from __future__ import annotations

import os
from typing import Literal

import anthropic
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable

Rol = Literal["router", "agent", "verificador"]
DEFECTO: dict[Rol, str] = {
    "router": "anthropic:claude-haiku-5-5",
    "agent": "anthropic:claude-sonnet-5-5",
    # Al menos tan capaz como el que genera: un verificador más débil rechaza sumas correctas.
    "verificador": "anthropic:claude-sonnet-5-5",
}
# 429, 5xx y caídas de conexión. Un 400 es un bug nuestro y no debe ocultarse cambiando de modelo.
ERRORES_TRANSITORIOS = (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError)


# Sin temperature/top_p: Sonnet 5.5 y Haiku 5.5 los rechazan (400) y la API los retira en todos los modelos.
def get_model(role: Rol) -> BaseChatModel | Runnable:
    principal = init_chat_model(os.environ.get(f"MODEL_{role.upper()}", DEFECTO[role]))
    fallback = os.environ.get("MODEL_AGENT_FALLBACK") if role == "agent" else None
    if fallback:
        return principal.with_fallbacks(
            [init_chat_model(fallback)], exceptions_to_handle=ERRORES_TRANSITORIOS
        )
    return principal
