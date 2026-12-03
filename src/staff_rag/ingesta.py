"""Carga, troceado e indexado incremental de la normativa y los tickets."""

from __future__ import annotations

import os
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.indexing import RecordManager, index
from langchain_core.vectorstores import VectorStore
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
_TIPOS = {"normativa": "normativa", "tickets": "ticket"}

_cabeceras = MarkdownHeaderTextSplitter([("#", "titulo"), ("##", "apartado")], strip_headers=False)
_trozos = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)


def cargar_documentos(raiz: Path) -> list[Document]:
    docs = []
    for ruta in sorted(raiz.rglob("*.md")):
        relativa = ruta.relative_to(raiz).as_posix()
        tipo = _TIPOS.get(relativa.split("/", 1)[0], "normativa")
        docs.append(Document(ruta.read_text(encoding="utf-8"), metadata={"fuente": relativa, "tipo": tipo}))
    return docs


def trocear(docs: list[Document]) -> list[Document]:
    fragmentos = []
    for doc in docs:
        for seccion in _cabeceras.split_text(doc.page_content):
            nombre = seccion.metadata.get("apartado") or seccion.metadata.get("titulo") or ""
            meta = {**doc.metadata, "seccion": nombre}
            fragmentos += [Document(t, metadata=meta) for t in _trozos.split_text(seccion.page_content)]
    return fragmentos


def indexar(fragmentos: list[Document], store: VectorStore, record_manager: RecordManager) -> dict:
    """Solo (re)indexa lo que cambió y borra los fragmentos de fuentes modificadas o eliminadas."""
    if not fragmentos:
        # cleanup="full" borraría el índice entero (p. ej. con un DATA_DIR mal configurado).
        raise ValueError("Corpus vacío: no se indexa para no borrar el índice existente.")
    return index(fragmentos, record_manager, store, cleanup="full", source_id_key="fuente", key_encoder="sha256")


def _main() -> None:  # pragma: no cover - integración con Postgres
    from langchain.embeddings import init_embeddings
    from langchain_classic.indexes import SQLRecordManager
    from langchain_postgres import PGVector

    pg = os.environ["PG_URL"]
    store = PGVector(init_embeddings(os.environ.get("EMBEDDINGS_MODEL", "openai:text-embedding-3-small")),
                     connection=pg, collection_name="normativa", use_jsonb=True)
    rm = SQLRecordManager("pgvector/normativa", db_url=pg)
    rm.create_schema()
    print(indexar(trocear(cargar_documentos(Path(os.environ.get("DATA_DIR", "data")))), store, rm))


if __name__ == "__main__":
    _main()
