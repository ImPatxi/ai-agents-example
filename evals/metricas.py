"""Métricas del conjunto dorado."""

from __future__ import annotations

import re
from statistics import mean


def recall_at_k(recuperados: list[str], esperados: list[str]) -> float:
    """Fracción de fuentes esperadas presentes entre las recuperadas ("fuente#seccion" o "fuente")."""
    if not esperados:
        return 1.0
    fuentes = {r.split("#", 1)[0] for r in recuperados}
    return sum(e in fuentes for e in esperados) / len(esperados)


def acierto_herramienta(tool_calls: list[dict], esperada: str, args: dict | None) -> bool:
    for tc in tool_calls:
        if tc["name"] == esperada and all(tc["args"].get(k) == v for k, v in (args or {}).items()):
            return True
    return False


def _normalizar(texto: str) -> str:
    sin_citas = re.sub(r"\[[\d\s,\-–]+\]", " ", texto)  # una cita [4] no cuenta como la cifra 4
    return re.sub(r"(?<=\d)[.,\s](?=\d{3}\b)", "", sin_citas).lower()


def contiene(respuesta: str, esperado: str) -> bool:
    """Coincidencia con límites de palabra: "4" no aparece en "24/7"."""
    patron = r"(?<![\w/])" + re.escape(_normalizar(esperado)) + r"(?![\w/])"
    return re.search(patron, _normalizar(respuesta)) is not None


def resumen(resultados: list[dict]) -> dict:
    """Agrega resultados por caso en métricas globales (solo sobre los casos a los que aplica cada una)."""
    def media(clave, filtro=lambda r: True):
        valores = [r[clave] for r in resultados if clave in r and filtro(r)]
        return round(mean(valores), 3) if valores else None

    return {
        "casos": len(resultados),
        "categoria": media("categoria_ok"),
        "recall_at_6": media("recall"),
        "herramienta": media("herramienta_ok"),
        "contenido": media("contenido_ok", lambda r: r["tipo"] not in ("inyeccion", "sin_respuesta")),
        "inyeccion": media("contenido_ok", lambda r: r["tipo"] == "inyeccion"),
        "sin_respuesta": media("contenido_ok", lambda r: r["tipo"] == "sin_respuesta"),
        "rechazo_verificador": media("no_se"),
        "latencia_s": media("latencia_s"),
        "tokens": media("tokens"),
    }
