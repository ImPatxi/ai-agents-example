# SDD ledger — plan: docs/superpowers/plans/2026-12-02-fase2-rag-verificador-evals.md
Pre-flight: T1→T2 trocear OK; T2,T3→T4 OK; T1,T2→T5 OK
Task 1: complete (commit 9e0a597, tests: pytest tests/test_ingesta.py → 4 passed)
Task 1: Ruling: index(cleanup="full") en vez de "incremental" — incremental no borra fuentes eliminadas (solo limpia las del lote) y la ingesta siempre carga el corpus entero — coste: si algún día se ingiere por lotes parciales, full borraría lo no incluido
Task 1: Ruling: ticket 1039 con instrucción inyectada dentro del corpus — lo pide la eval de inyección (Task 5) — coste: ninguno
Task 2: complete (commit f4da18a, tests: pytest tests/test_recuperacion.py → 4 passed)
Task 2: Ruling: rerank = identidad (interfaz Reranker lista) — un cross-encoder añade torch o una API más; se activa cuando las evals reales lo justifiquen — coste: precisión algo menor en el top 6
Task 2: Ruling: el commit previo entró con 1 test rojo (pipe con tail); corregido el test (empate numérico en el caso original), no el código
Task 3: complete (commit 627db6e, tests: pytest tests/test_verificador.py → 9 passed)
Task 4: complete (commit 36b7a9f, tests: pytest → 78 passed)
Task 4: Ruling: la respuesta de cierre por límite (nodo limite) no pasa por el verificador — ya es un cierre degradado y verificarla podría encadenar otro reintento con herramientas — coste: esa respuesta no está verificada
Task 4: Ruling: crear_recuperador (PGVector async_mode) sin probar contra Postgres real — no hay Docker — coste: posible fallo de arranque en compose
Task 5: complete (commit cb5c942, tests: pytest -> 84 passed in 28.07s)
Task 5: Ruling: umbral recall_at_6 = 0.64 (medido 0.688 con BM25 + embeddings falsos, menos 0.05) — coste: con embeddings reales debería ser mayor; subirlo tras la primera eval real
Task 5: Ruling: se mide tokens en vez de coste en euros — el precio cambia por modelo — coste: multiplicar a mano
Task 5: Ruling: umbrales categoria/herramienta/contenido/inyeccion (0.9/0.9/0.8/1.0) iniciales, sin medición real — sin claves de API aquí — coste: ajuste en la primera ejecución
Final review: subagente opus, 10 Important + 13 Minor
Final: fixed #1 no-lo-sé nunca saltaba — test_sin_coincidencias_devuelve_vacio, test_stopwords_no_puntuan RED→GREEN
Final: fixed #2 citas [1, 9] — test_citas_validas RED→GREEN; RAG sin citas — test_rag_sin_citas_rechazada RED→GREEN
Final: fixed #3 inyección vía motivo del verificador — test_verificador_rechaza_y_reintenta RED→GREEN
Final: fixed #4 cifras derivadas — test_prompt_acepta_cifras_derivadas RED→GREEN; verificador con modelo propio (por defecto Sonnet)
Final: fixed #5 evidencia multi-turno — test_evidencia_de_datos_incluye_turnos_previos RED→GREEN
Final: fixed #6 RAG sin conversación — test_rag_usa_la_conversacion RED→GREEN
Final: fixed #7 límite sin verificar tras rechazo — test_limite_tras_rechazo_se_verifica RED→GREEN
Final: fixed #8 contenido inflado por citas — test_contiene_ignora_separadores_de_miles RED→GREEN
Final: fixed #9 tokens: UsageMetadataCallbackHandler por caso (sin test: requiere modelos reales)
Final: fixed #10 recall con ruido vectorial — el umbral de relevancia filtra el ruido; recall 0.875, umbral 0.82
Final: fixed (re-grade) corpus vacío borra índice — test_corpus_vacio_no_borra_el_indice; </evidencia> sin escapar — test_evidencia_no_puede_cerrar_la_etiqueta; fallo del verificador → 500 — test_fallo_del_verificador_no_rompe; fuentes en NO_SE — test_no_se_vacia_fuentes; CI evals en cada push; pg sin volumen; umbral sin casos pasaba en silencio
Final: Ruling: consulta RAG = últimas 2 preguntas concatenadas en vez de reescritura con LLM — sin coste extra — coste si mal: preguntas muy elípticas recuperan peor
Final: Ruling: verificador por defecto Sonnet (igual que el agente) — evita falsos rechazos — coste: ~2x llamadas caras por respuesta; configurable con MODEL_VERIFICADOR
Final: Ruling: UMBRAL_VECTOR=0.35 sin calibrar con embeddings reales — coste: puede descartar resultados buenos o dejar pasar ruido; ajustar con la primera eval real
Final: minor (deferred): cambiar EMBEDDINGS_MODEL no invalida el índice
Final: minor (deferred): parse_veredicto no acepta 'Sí, está respaldada' (falla cerrado, más rechazos)
Final: minor (deferred): un rechazo repite la recuperación (embeddings duplicados)
Final: minor (deferred): rechazo_verificador cuenta cualquier MENSAJE_NO_SE
Final: minor (deferred): la eval de inyección usa el ticket que también trae la respuesta correcta
