"""Verificador independiente: contrasta una respuesta con la evidencia del turno."""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from .prompts import VERIFICADOR_PROMPT

log = logging.getLogger(__name__)

_GRUPO_CITA = re.compile(r"\[([\d\s,\-–]+)\]")
_NO_SE = re.compile(r"no lo s[eé]|no puedo confirmar|no (?:aparece|consta|est[aá]) en", re.IGNORECASE)
MAX_EVIDENCIA_CHARS = 4000

# Motivos que genera el propio código. Cualquier otro motivo del modelo se trata como texto no confiable.
CITA_INEXISTENTE = "cita inexistente"
SIN_CITAS = "sin citas"
ERROR_VERIFICADOR = "error del verificador"


@dataclass(frozen=True)
class Veredicto:
    respaldada: bool
    motivo: str


def parse_veredicto(texto: str) -> Veredicto:
    """Falla cerrado: todo lo que no sea un SI/NO claro en la primera línea cuenta como no respaldada."""
    lineas = (texto or "").strip().splitlines()
    if not lineas:
        return Veredicto(False, "veredicto ilegible")
    primera = unicodedata.normalize("NFKD", lineas[0]).encode("ascii", "ignore").decode().strip(" .:*").upper()
    motivo = "\n".join(lineas[1:]).strip()
    if primera == "SI":
        return Veredicto(True, motivo)
    if primera == "NO":
        return Veredicto(False, motivo)
    return Veredicto(False, "veredicto ilegible")


def _numeros_citados(respuesta: str) -> list[int]:
    return [int(n) for grupo in _GRUPO_CITA.findall(respuesta) for n in re.findall(r"\d+", grupo)]


def citas_validas(respuesta: str, n_fuentes: int) -> bool:
    """Toda cita, también en listas o rangos ([1, 9], [1-9]), debe apuntar a una fuente existente."""
    return all(1 <= n <= n_fuentes for n in _numeros_citados(respuesta))


def es_no_se(respuesta: str) -> bool:
    return bool(_NO_SE.search(respuesta))


def _neutralizar(texto: str) -> str:
    """Impide que el contenido cierre o abra etiquetas de evidencia."""
    return re.sub(r"</?\s*evidencia[^>]*>", "[etiqueta eliminada]", texto, flags=re.IGNORECASE)


def formatear_evidencia(evidencia: list[str]) -> str:
    return "\n".join(
        f'<evidencia n="{i}">\n{_neutralizar(e)[:MAX_EVIDENCIA_CHARS]}\n</evidencia>' for i, e in enumerate(evidencia, start=1)
    )


async def verificar(
    model: BaseChatModel, contexto: str, respuesta: str, evidencia: list[str], *, exigir_cita: bool = False
) -> Veredicto:
    if not citas_validas(respuesta, len(evidencia)):
        return Veredicto(False, CITA_INEXISTENTE)
    if exigir_cita and not _numeros_citados(respuesta) and not es_no_se(respuesta):
        return Veredicto(False, SIN_CITAS)
    contenido = f"{formatear_evidencia(evidencia)}\n\nConversación:\n{contexto}\n\nRespuesta a verificar: {respuesta}"
    try:
        salida = await model.ainvoke([SystemMessage(VERIFICADOR_PROMPT), HumanMessage(contenido)])
    except Exception:  # un 429/529 del verificador no debe convertirse en un 500 ni dar la respuesta por buena
        log.exception("Fallo del verificador")
        return Veredicto(False, ERROR_VERIFICADOR)
    return parse_veredicto(salida.text)
