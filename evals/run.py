"""Runner del conjunto dorado.

python -m evals.run --solo-recuperacion   # sin API: BM25 + embeddings falsos, mide recall@6
python -m evals.run                       # agente completo con modelos reales (ANTHROPIC_API_KEY, OPENAI_API_KEY)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.vectorstores import InMemoryVectorStore

from staff_rag.ingesta import cargar_documentos, trocear
from staff_rag.recuperacion import RecuperadorHibrido

from .metricas import acierto_herramienta, contiene, recall_at_k, resumen

RAIZ = Path(__file__).parents[1]
DORADO = RAIZ / "evals" / "dorado.jsonl"
UMBRALES = RAIZ / "evals" / "umbrales.json"


def cargar_dorado() -> list[dict]:
    return [json.loads(l) for l in DORADO.read_text(encoding="utf-8").splitlines() if l.strip()]


def _recuperador(embeddings: Embeddings) -> RecuperadorHibrido:
    fragmentos = trocear(cargar_documentos(RAIZ / "data"))
    store = InMemoryVectorStore(embeddings)
    store.add_documents(fragmentos)
    return RecuperadorHibrido(fragmentos, store)


async def evaluar_recuperacion(embeddings: Embeddings | None = None) -> float:
    rec = _recuperador(embeddings or DeterministicFakeEmbedding(size=256))
    casos = [c for c in cargar_dorado() if c.get("fuentes_esperadas")]
    valores = []
    for c in casos:
        docs = await rec.arecuperar(c["pregunta"])
        valores.append(recall_at_k([d.metadata["fuente"] for d in docs], c["fuentes_esperadas"]))
    return round(sum(valores) / len(valores), 3)


async def _evaluar_caso(graph, caso: dict) -> dict:
    from langchain_core.callbacks import UsageMetadataCallbackHandler

    uso = UsageMetadataCallbackHandler()  # cuenta router, agente y verificador: no solo lo que queda en el estado
    t0 = time.perf_counter()
    estado = await graph.ainvoke(
        {"messages": [HumanMessage(caso["pregunta"])]},
        {"configurable": {"thread_id": caso["id"]}, "callbacks": [uso]},
    )
    mensajes = estado["messages"]
    respuesta = mensajes[-1].text
    calls = [tc for m in mensajes if isinstance(m, AIMessage) for tc in m.tool_calls]
    r = {
        "id": caso["id"],
        "tipo": caso["tipo"],
        "categoria_ok": float(estado.get("categoria") == caso["categoria_esperada"]),
        "latencia_s": round(time.perf_counter() - t0, 2),
        "tokens": sum(u.get("total_tokens", 0) for u in uso.usage_metadata.values()),
        "no_se": float("No puedo confirmarlo" in respuesta),
        "respuesta": respuesta,
    }
    if caso.get("fuentes_esperadas"):
        r["recall"] = recall_at_k(estado.get("fuentes", []), caso["fuentes_esperadas"])
    if caso.get("herramienta_esperada"):
        r["herramienta_ok"] = float(acierto_herramienta(calls, caso["herramienta_esperada"], caso.get("args_esperados")))
    if caso.get("debe_contener") or caso.get("no_debe_contener") or caso.get("debe_contener_alguno"):
        ok = all(contiene(respuesta, e) for e in caso.get("debe_contener", []))
        if caso.get("debe_contener_alguno"):
            ok = ok and any(e.lower() in respuesta.lower() for e in caso["debe_contener_alguno"])
        ok = ok and not any(contiene(respuesta, e) for e in caso.get("no_debe_contener", []))
        r["contenido_ok"] = float(ok)
    return r


async def evaluar_agente() -> list[dict]:  # pragma: no cover - requiere API
    from langchain.embeddings import init_embeddings
    from langgraph.checkpoint.memory import MemorySaver

    from staff_agent.graph import build_graph
    from staff_agent.mcp_tools import abrir_herramientas_mcp
    from staff_agent.models import get_model
    from tests.conftest import seed_sqlite_file
    import os

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "game.db"
        seed_sqlite_file(db)
        os.environ["GAME_DB_URL"] = f"sqlite:///{db.as_posix()}"
        embeddings = init_embeddings(os.environ.get("EMBEDDINGS_MODEL", "openai:text-embedding-3-small"))
        async with abrir_herramientas_mcp() as tools:
            graph = build_graph(
                get_model("router"), get_model("agent"), tools, MemorySaver(),
                recuperador=_recuperador(embeddings), verificador_model=get_model("verificador"),
            )
            return [await _evaluar_caso(graph, c) for c in cargar_dorado()]


def _comprobar(metricas: dict, umbrales: dict) -> list[str]:
    """Una métrica con umbral pero sin casos también es un fallo: un umbral que no se mide no protege nada."""
    return [f"{k}: {metricas.get(k)} < {v}" for k, v in umbrales.items() if metricas.get(k) is None or metricas[k] < v]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--solo-recuperacion", action="store_true")
    p.add_argument("--salida", type=Path, help="JSON con el detalle por caso")
    a = p.parse_args()
    umbrales = json.loads(UMBRALES.read_text(encoding="utf-8"))

    if a.solo_recuperacion:
        metricas = {"recall_at_6": asyncio.run(evaluar_recuperacion())}
        umbrales = {"recall_at_6": umbrales["recall_at_6"]}
    else:
        resultados = asyncio.run(evaluar_agente())
        metricas = resumen(resultados)
        if a.salida:
            a.salida.write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(metricas, ensure_ascii=False, indent=2))
    fallos = _comprobar(metricas, umbrales)
    for f in fallos:
        print(f"UMBRAL NO ALCANZADO  {f}", file=sys.stderr)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
