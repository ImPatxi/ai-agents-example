"""Construye el recuperador de producción (PGVector + BM25 sobre el corpus en disco)."""

from __future__ import annotations

import os
from pathlib import Path

from staff_rag.ingesta import cargar_documentos, trocear
from staff_rag.recuperacion import RecuperadorHibrido


def crear_recuperador() -> RecuperadorHibrido | None:
    """None si no hay PG_URL: el agente responde normativa con el mensaje fijo."""
    pg = os.environ.get("PG_URL")
    if not pg:
        return None
    from langchain.embeddings import init_embeddings
    from langchain_postgres import PGVector

    store = PGVector(
        init_embeddings(os.environ.get("EMBEDDINGS_MODEL", "openai:text-embedding-3-small")),
        connection=pg, collection_name="normativa", use_jsonb=True, async_mode=True,
    )
    fragmentos = trocear(cargar_documentos(Path(os.environ.get("DATA_DIR", "data"))))
    return RecuperadorHibrido(fragmentos, store)
