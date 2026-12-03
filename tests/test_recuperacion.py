from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.vectorstores import InMemoryVectorStore

from staff_rag.ingesta import cargar_documentos, trocear
from staff_rag.recuperacion import K_RECUPERAR, RecuperadorHibrido, rrf

DATA = Path(__file__).parents[1] / "data"


def _d(t):
    return Document(t, metadata={"fuente": t, "seccion": ""})


def test_rrf_premia_consenso():
    a, b, c = _d("a"), _d("b"), _d("c")
    # b es 2º en ambos (2/62) y supera a a y c, que son 1º en solo uno (1/61).
    fusion = rrf([[a, b], [c, b.model_copy()]])
    assert fusion[0].page_content == "b"


def test_rrf_deduplica():
    a = _d("a")
    assert [d.page_content for d in rrf([[a], [a.model_copy()]])] == ["a"]


@pytest.fixture(scope="module")
def recuperador():
    frags = trocear(cargar_documentos(DATA))
    store = InMemoryVectorStore(DeterministicFakeEmbedding(size=256))
    store.add_documents(frags)
    return RecuperadorHibrido(frags, store)


async def test_bm25_encuentra_termino_exacto(recuperador):
    docs = await recuperador.arecuperar("mínimo de policías para robar una joyería")
    assert any(d.metadata["fuente"] == "normativa/robos.md" for d in docs)


async def test_devuelve_k(recuperador):
    assert len(await recuperador.arecuperar("vehículo depósito multas")) == K_RECUPERAR == 6


async def test_sin_coincidencias_devuelve_vacio(recuperador):
    assert await recuperador.arecuperar("¿Cuál es la capital de Francia?") == []


def test_stopwords_no_puntuan():
    from staff_rag.recuperacion import tokenizar

    assert tokenizar("¿Cuál es la de los?") == []
