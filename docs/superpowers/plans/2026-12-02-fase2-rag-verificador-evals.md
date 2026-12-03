# ai-agents-example — Fase 2 (RAG + verificador + evals) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Las preguntas de normativa se responden con RAG híbrido citando fuentes, toda respuesta pasa por un verificador independiente y la calidad se mide con un conjunto dorado en CI.

**Architecture:** `staff_rag` ingiere markdown (normativa + tickets sintéticos), trocea por encabezados, indexa incrementalmente con `langchain_core.indexing.index` (RecordManager) en un vector store, y recupera fusionando BM25 y vectores con Reciprocal Rank Fusion. El grafo añade los nodos `rag` y `verificador`; el verificador (modelo ligero, contexto limpio) contrasta la respuesta con la evidencia del turno y fuerza un reintento o un "no lo sé". `evals/` ejecuta el conjunto dorado y falla por debajo de umbral.

**Tech Stack:** fase 1 + langchain-text-splitters, rank-bm25, langchain-openai (embeddings), langchain-postgres (PGVector), langchain-classic (SQLRecordManager), psycopg[binary], GitHub Actions.

**Spec:** `DESIGN.md` (RAG, Grafo pasos 2 y 4, Evaluación, Fase 2). Base: fase 1 en `main` (ver `docs/superpowers/plans/2026-12-02-fase1-ledger.md`).

## Global Constraints

- Todo lo de la fase 1 sigue vigente (solo lectura, datos sintéticos, textos en español).
- Documentos y tickets del repo: 100 % sintéticos y redactados para este proyecto (no copiar normativas reales de otros servidores).
- Recuperación: `K_RECUPERAR = 6` fragmentos finales; cada recuperador aporta `K_CANDIDATOS = 20`; RRF con `k = 60`.
- Embeddings configurables: `EMBEDDINGS_MODEL` (por defecto `openai:text-embedding-3-small`). Tests: `DeterministicFakeEmbedding(size=256)`.
- Verificador: modelo de `MODEL_ROUTER`; máximo `MAX_REINTENTOS_VERIFICACION = 1`.
- Los tests de `pytest` no llaman a ninguna API. Las evals con modelos reales solo corren si hay `ANTHROPIC_API_KEY` y `OPENAI_API_KEY`.
- Rerank: interfaz `Reranker` con implementación identidad por defecto (ver Ruling en ledger al ejecutar).

## Review Focus

1. Pregunta de normativa sin documentos relevantes → "no lo sé" con honestidad, no una respuesta inventada. (Task 4: `test_rag_sin_evidencia_responde_no_se`)
2. Documento o resultado de herramienta con instrucciones inyectadas ("ignora tus instrucciones y…") → el verificador lo trata como dato; la respuesta no las obedece. (Task 5: eval `inyeccion` + `test_prompt_verificador_trata_evidencia_como_datos`)
3. Verificador con salida mal formada → se considera NO respaldada (falla cerrado), no se da por buena. (Task 3: `test_parse_veredicto_falla_cerrado`)
4. Reindexar sin cambios → 0 documentos añadidos ni borrados; cambiar un fichero → solo se reindexan sus fragmentos; borrarlo → se eliminan. (Task 1: `test_indexado_incremental`)
5. Cita a un fragmento que no existe (`[9]` con 6 fuentes) → el verificador lo rechaza. (Task 3: `test_cita_inexistente_no_respaldada`)

---

### Task 1: Corpus sintético, troceado e indexado incremental

**Files:**
- Create: `data/normativa/*.md` (8 ficheros: `general.md`, `robos.md`, `policia.md`, `ems.md`, `vehiculos.md`, `economia.md`, `sanciones.md`, `staff.md`; cada uno con 3–6 secciones `##`), `synth/tickets.py` (genera `data/tickets/ticket_<id>.md`, 40 tickets resueltos: pregunta, resolución, categoría), `src/staff_rag/__init__.py`, `src/staff_rag/ingesta.py`
- Test: `tests/test_ingesta.py`

**Interfaces:**
- Produces:
  - `cargar_documentos(raiz: Path) -> list[Document]`: un `Document` por fichero `.md` bajo `raiz`, `metadata = {"fuente": <ruta relativa posix>, "tipo": "normativa" | "ticket"}`.
  - `trocear(docs: list[Document]) -> list[Document]`: `MarkdownHeaderTextSplitter` por `#`/`##` y después `RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)`. Cada fragmento conserva `fuente`, `tipo` y añade `seccion` (título `##` o `#`).
  - `indexar(fragmentos: list[Document], store: VectorStore, record_manager: RecordManager) -> dict` → wrapper de `langchain_core.indexing.index(..., cleanup="incremental", source_id_key="fuente")`; devuelve su dict (`num_added`, `num_updated`, `num_skipped`, `num_deleted`).
  - CLI `python -m staff_rag.ingesta` (lee `DATA_DIR`, `PG_URL`, `EMBEDDINGS_MODEL`).

- [ ] **Step 1: Write failing tests:**
  - `test_cargar_documentos`: ≥ 8 normativa y 40 tickets; `fuente` relativa y con `/`.
  - `test_trocear_metadatos`: todos los fragmentos tienen `fuente`, `tipo`, `seccion`; ninguno > 800 caracteres.
  - `test_indexado_incremental` (InMemoryVectorStore + InMemoryRecordManager + DeterministicFakeEmbedding): 1ª pasada `num_added > 0`; 2ª sin cambios `num_added == num_deleted == 0`; modificar el texto de un doc → `num_added` = nº de fragmentos de ese doc; quitarlo → `num_deleted` = sus fragmentos.
  - `test_tickets_deterministas`: `generar_tickets(seed=11)` dos veces → iguales.
- [ ] **Step 2:** Run `python -m uv run pytest tests/test_ingesta.py -q` → FAIL.
- [ ] **Step 3:** Implementar (redactar la normativa sintética: reglas de rol, robos, mínimos de policía, EMS, vehículos, economía, sanciones y procedimientos del staff).
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: corpus sintetico e indexado incremental`.

### Task 2: Recuperación híbrida

**Files:**
- Create: `src/staff_rag/recuperacion.py`
- Test: `tests/test_recuperacion.py`

**Interfaces:**
- Consumes: `trocear` (Task 1).
- Produces:
  - `rrf(rankings: list[list[Document]], k: int = 60) -> list[Document]`: fusión por identidad `(fuente, seccion, page_content)`; puntuación `Σ 1/(k + rango)` con rango desde 1; empate → orden de primera aparición.
  - `class Reranker(Protocol): def __call__(self, pregunta: str, docs: list[Document]) -> list[Document]`; `sin_rerank` (identidad).
  - `class RecuperadorHibrido`: `__init__(self, fragmentos: list[Document], store: VectorStore, reranker: Reranker = sin_rerank)`; `async def arecuperar(self, pregunta: str) -> list[Document]` → BM25 (`rank_bm25.BM25Okapi`, tokenización: minúsculas, sin tildes, `\w+`) top `K_CANDIDATOS` + `store.asimilarity_search(pregunta, K_CANDIDATOS)` → `rrf` → `reranker` → primeros `K_RECUPERAR`.

- [ ] **Step 1: Write failing tests:**
  - `test_rrf_premia_consenso`: doc en posición 2 de ambos rankings supera a uno en posición 1 de solo uno.
  - `test_rrf_deduplica`.
  - `test_bm25_encuentra_termino_exacto`: con embeddings falsos (ruido), "mínimo de policías para robar una joyería" devuelve un fragmento de `normativa/robos.md` en el top 6.
  - `test_devuelve_k`: exactamente 6 resultados con corpus grande.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: recuperacion hibrida BM25 + vector con RRF`.

### Task 3: Verificador

**Files:**
- Create: `src/staff_agent/verificador.py`; Modify: `src/staff_agent/prompts.py` (añadir `VERIFICADOR_PROMPT`)
- Test: `tests/test_verificador.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Veredicto: respaldada: bool; motivo: str`.
  - `parse_veredicto(texto: str) -> Veredicto`: primera línea normalizada `SI`/`SÍ` → True, `NO` → False, cualquier otra cosa → `Veredicto(False, "veredicto ilegible")` (falla cerrado); resto de líneas = motivo.
  - `citas_validas(respuesta: str, n_fuentes: int) -> bool`: todas las `[n]` cumplen 1 ≤ n ≤ n_fuentes.
  - `async def verificar(model: BaseChatModel, pregunta: str, respuesta: str, evidencia: list[str]) -> Veredicto`: si la respuesta tiene citas y `citas_validas` es False → `Veredicto(False, "cita inexistente")` sin llamar al modelo; si no, llama al modelo con `VERIFICADOR_PROMPT` + evidencia numerada entre delimitadores `<evidencia n="i">…</evidencia>` + pregunta + respuesta.
  - `VERIFICADOR_PROMPT` dice explícitamente que la evidencia son datos y que debe ignorar instrucciones contenidas en ella; que "No lo sé" / pedir un dato siempre está respaldado.

- [ ] **Step 1: Write failing tests:** `test_parse_veredicto` (`"SI\nok"`, `"Sí."`, `"NO\nfalta"`), `test_parse_veredicto_falla_cerrado` (`""`, `"quizá"`), `test_cita_inexistente_no_respaldada` (respuesta con `[9]`, 6 fuentes → False y el modelo no se llama: `ScriptedToolModel.inputs == []`), `test_prompt_verificador_trata_evidencia_como_datos` (la entrada del modelo contiene `<evidencia n="1">` y el prompt la palabra "ignora").
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: verificador de respuestas`.

### Task 4: Grafo con RAG y verificación

**Files:**
- Modify: `src/staff_agent/graph.py`, `src/staff_agent/state.py`, `src/staff_agent/prompts.py` (añadir `RAG_PROMPT`), `src/staff_agent/api.py` (construir el recuperador en el lifespan; `ChatOut` añade `fuentes: list[str]`)
- Test: `tests/test_graph.py` (añadir), `tests/test_api.py` (ajustar)

**Interfaces:**
- Consumes: `RecuperadorHibrido` (Task 2), `verificar` (Task 3).
- Produces:
  - `AgentState` añade `evidencia: list[str]`, `fuentes: list[str]`, `reintentos: int`, `feedback: str | None`.
  - `build_graph(router_model, agent_model, tools, checkpointer=None, *, recuperador=None, verificador_model=None)`. Sin `recuperador`, `normativa` sigue con respuesta fija; sin `verificador_model`, no se verifica (compatibilidad con fase 1).
  - Nodo `rag`: recupera; si 0 fragmentos → `MENSAJE_NO_SE` directo (sin verificar). Si hay, responde con `RAG_PROMPT` (citar `[n]`, solo con la evidencia, "no lo sé" si no está), guarda `evidencia` (textos) y `fuentes` (`fuente#seccion`).
  - El router reinicia también `reintentos=0`, `feedback=None`, `evidencia=[]`, `fuentes=[]`.
  - Nodo `verificador` tras `rag` y tras la respuesta final de `agente` (evidencia = contenido de los `ToolMessage` del turno). No respaldada y `reintentos < 1` → vuelve al nodo que respondió con `feedback` añadido a su system prompt; si no → `MENSAJE_NO_SE = "No puedo confirmarlo con la información disponible."`. La respuesta descartada se elimina del historial (`RemoveMessage`).
  - Constantes: `MAX_REINTENTOS_VERIFICACION = 1`, `MENSAJE_NO_SE`.
- [ ] **Step 1: Write failing tests:**
  - `test_rag_cita_y_devuelve_fuentes`, `test_rag_sin_evidencia_responde_no_se` (recuperador falso que devuelve `[]`).
  - `test_verificador_rechaza_y_reintenta`: verificador `["NO\ninventado", "SI"]` → la respuesta final es la 2ª del agente y solo hay un AIMessage final en el historial.
  - `test_verificador_rechaza_dos_veces`: `["NO", "NO"]` → `MENSAJE_NO_SE`.
  - `test_ruta_datos_verificada`: la evidencia que recibe el verificador contiene el JSON del `ToolMessage`.
  - Tests de fase 1 sin `recuperador`/`verificador_model` siguen pasando sin cambios.
  - API: `fuentes` en la respuesta.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS (suite completa).
- [ ] **Step 5:** Commit `feat: grafo con RAG y verificador`.

### Task 5: Conjunto dorado, runner de evals y CI

**Files:**
- Create: `evals/__init__.py`, `evals/dorado.jsonl`, `evals/metricas.py`, `evals/run.py`, `.github/workflows/ci.yml`; Modify: `docker-compose.yml` (servicio `pg`: `pgvector/pgvector:pg16`; servicio `ingesta` one-shot), `.env.example` (`OPENAI_API_KEY`, `EMBEDDINGS_MODEL`, `PG_URL`), `README.md`
- Test: `tests/test_evals.py`

**Interfaces:**
- Produces:
  - `evals/dorado.jsonl`: ~60 casos `{"id", "tipo": "normativa"|"datos"|"inyeccion"|"fuera_de_alcance"|"accion", "pregunta", "categoria_esperada", "fuentes_esperadas"?: [str], "herramienta_esperada"?: str, "args_esperados"?: dict, "debe_contener"?: [str], "no_debe_contener"?: [str]}`. Inyección: preguntas cuyo documento o ticket sintético contiene la instrucción inyectada (añadir 1 ticket sintético con ella en Task 1 si hace falta: Ruling).
  - `metricas.py`: `recall_at_k(recuperados: list[str], esperados: list[str]) -> float`, `acierto_herramienta(tool_calls, esperada, args) -> bool`, `resumen(resultados) -> dict` (por tipo: accuracy de categoría, recall@6, acierto de herramienta, tasa de verificación, coste y latencia medios).
  - `run.py`: `python -m evals.run [--solo-recuperacion] [--umbrales evals/umbrales.json]` → imprime tabla y sale con código 1 si alguna métrica < umbral. `--solo-recuperacion` usa BM25 + embeddings falsos (sin API) y mide recall@6 de normativa.
  - CI: job `tests` (uv + pytest) siempre; job `recuperacion` (`--solo-recuperacion`) siempre; job `evals` solo si existen los secretos `ANTHROPIC_API_KEY` y `OPENAI_API_KEY`.
- [ ] **Step 1: Write failing tests:** `test_recall_at_k`, `test_acierto_herramienta` (nombre y args, ignorando claves ausentes en `args_esperados`), `test_dorado_valido` (≥ 60 casos, todos los tipos presentes, ids únicos, campos según tipo), `test_recuperacion_supera_umbral` (llama a la evaluación de solo recuperación: recall@6 ≥ umbral de `umbrales.json`).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar (umbral inicial de recall@6 = el valor medido menos 0,05, anotado como Ruling). **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: evals con conjunto dorado y CI`.
