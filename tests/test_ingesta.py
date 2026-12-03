import shutil
from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.indexing import InMemoryRecordManager
from langchain_core.vectorstores import InMemoryVectorStore

from staff_rag.ingesta import cargar_documentos, indexar, trocear
from synth.tickets import a_markdown, generar_tickets

DATA = Path(__file__).parents[1] / "data"


def test_cargar_documentos():
    docs = cargar_documentos(DATA)
    tipos = [d.metadata["tipo"] for d in docs]
    assert tipos.count("normativa") >= 8 and tipos.count("ticket") == 40
    assert all("\\" not in d.metadata["fuente"] and not d.metadata["fuente"].startswith("/") for d in docs)


def test_trocear_metadatos():
    frags = trocear(cargar_documentos(DATA))
    assert frags
    assert all({"fuente", "tipo", "seccion"} <= set(f.metadata) for f in frags)
    assert all(len(f.page_content) <= 800 for f in frags)


def test_tickets_deterministas_y_sincronizados():
    assert generar_tickets(11) == generar_tickets(11)
    for t in generar_tickets(11):
        assert (DATA / "tickets" / f"ticket_{t['id']}.md").read_text(encoding="utf-8") == a_markdown(t)


@pytest.fixture
def indice():
    store = InMemoryVectorStore(DeterministicFakeEmbedding(size=256))
    rm = InMemoryRecordManager("test")
    rm.create_schema()
    return store, rm


def test_indexado_incremental(tmp_path, indice):
    store, rm = indice
    shutil.copytree(DATA / "normativa", tmp_path / "normativa")

    primera = indexar(trocear(cargar_documentos(tmp_path)), store, rm)
    assert primera["num_added"] > 0

    segunda = indexar(trocear(cargar_documentos(tmp_path)), store, rm)
    assert segunda["num_added"] == segunda["num_deleted"] == 0

    ems = tmp_path / "normativa" / "ems.md"
    n_ems = len(trocear([d for d in cargar_documentos(tmp_path) if d.metadata["fuente"] == "normativa/ems.md"]))
    ems.write_text(ems.read_text(encoding="utf-8").replace("10 minutos", "12 minutos"), encoding="utf-8")
    tercera = indexar(trocear(cargar_documentos(tmp_path)), store, rm)
    assert 1 <= tercera["num_added"] <= n_ems
    assert tercera["num_added"] == tercera["num_deleted"]

    ems.unlink()
    cuarta = indexar(trocear(cargar_documentos(tmp_path)), store, rm)
    assert cuarta["num_deleted"] == n_ems and cuarta["num_added"] == 0


def test_corpus_vacio_no_borra_el_indice(indice):
    store, rm = indice
    indexar(trocear(cargar_documentos(DATA)), store, rm)
    with pytest.raises(ValueError):
        indexar([], store, rm)
