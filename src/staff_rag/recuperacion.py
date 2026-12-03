"""Recuperación híbrida: BM25 (términos exactos) + vectores (significado), fusionados con RRF."""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore
from rank_bm25 import BM25Okapi

K_RECUPERAR = 6
K_CANDIDATOS = 20
K_RRF = 60
# Similitud mínima (0-1) para que un resultado vectorial cuente como relevante. Sin umbral, el vector
# siempre devuelve k documentos y el "no lo sé" determinista nunca saltaría.
UMBRAL_VECTOR = float(os.environ.get("UMBRAL_VECTOR", "0.35"))
STOPWORDS = frozenset(
    "a al algo como con cual cuales cuando de del el ella en es esta este hay la las le lo los mas me mi muy "
    "no o para pero por que quien se si sin sobre son su sus te tu un una uno unos y ya yo".split()
)


def _clave(d: Document) -> tuple:
    return d.metadata.get("fuente"), d.metadata.get("seccion"), d.page_content


def rrf(rankings: list[list[Document]], k: int = K_RRF) -> list[Document]:
    """Reciprocal Rank Fusion: puntuación = Σ 1/(k + rango). Empates: orden de primera aparición."""
    puntos: dict[tuple, float] = {}
    docs: dict[tuple, Document] = {}
    for ranking in rankings:
        for rango, d in enumerate(ranking, start=1):
            c = _clave(d)
            docs.setdefault(c, d)
            puntos[c] = puntos.get(c, 0.0) + 1 / (k + rango)
    orden = sorted(docs, key=lambda c: -puntos[c])  # sorted es estable: conserva la primera aparición
    return [docs[c] for c in orden]


class Reranker(Protocol):
    def __call__(self, pregunta: str, docs: list[Document]) -> list[Document]: ...


def sin_rerank(pregunta: str, docs: list[Document]) -> list[Document]:
    return docs


def tokenizar(texto: str) -> list[str]:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return [t for t in re.findall(r"\w+", sin_tildes) if t not in STOPWORDS]


class RecuperadorHibrido:
    def __init__(self, fragmentos: list[Document], store: VectorStore, reranker: Reranker = sin_rerank):
        self._fragmentos = fragmentos
        self._bm25 = BM25Okapi([tokenizar(f.page_content) for f in fragmentos])
        self._store = store
        self._reranker = reranker

    def _bm25_top(self, pregunta: str) -> list[Document]:
        puntos = self._bm25.get_scores(tokenizar(pregunta))
        orden = sorted(range(len(puntos)), key=lambda i: -puntos[i])
        return [self._fragmentos[i] for i in orden[:K_CANDIDATOS] if puntos[i] > 0]

    async def _vector_con_relevancia(self, pregunta: str) -> list[tuple[Document, float]]:
        try:  # PGVector y la mayoría de stores normalizan la puntuación a relevancia 0-1
            return await self._store.asimilarity_search_with_relevance_scores(pregunta, k=K_CANDIDATOS)
        except NotImplementedError:  # InMemoryVectorStore: la puntuación ya es similitud coseno
            return await self._store.asimilarity_search_with_score(pregunta, k=K_CANDIDATOS)

    async def arecuperar(self, pregunta: str) -> list[Document]:
        lexico = self._bm25_top(pregunta)
        semantico = [d for d, p in await self._vector_con_relevancia(pregunta) if p >= UMBRAL_VECTOR]
        return self._reranker(pregunta, rrf([lexico, semantico]))[:K_RECUPERAR]
