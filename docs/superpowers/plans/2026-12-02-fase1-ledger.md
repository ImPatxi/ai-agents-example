# SDD ledger — plan: docs/superpowers/plans/2026-12-02-fase1-esqueleto.md
Pre-flight: T1→T2 (schema/generate/to_sql) OK; T2→T3 (db funcs) OK; T4→T5 (AgentState, router) OK; T5→T6 (build_graph) OK; T3→T6 (python -m game_mcp) OK
Ruling: sin Docker en este PC — Task 7 escribe ficheros y su verificación (steps 2-4) queda pendiente de una máquina con Docker — coste: compose sin probar
Task 1: complete (commit 41c1eba, tests: pytest tests/test_synth.py → 6 passed)
Task 2: complete (commit ef4856e, tests: pytest tests/test_db.py tests/test_redact.py → 12 passed)
Task 3: complete (commit 3994716, tests: pytest tests/test_mcp_server.py → 4 passed)
Task 4: complete (commit 7fda05b, tests: pytest tests/test_router.py → 8 passed)
Task 5: complete (commit 0ecb164, tests: pytest tests/test_graph.py → 4 passed)
Task 5: Ruling: al superar MAX_TOOL_CALLS se elimina (RemoveMessage) el AIMessage con tool_calls sin ejecutar antes de pedir la respuesta final — la API de Anthropic rechaza tool_use sin tool_result — coste si mal: se pierde del historial esa última intención del modelo
Task 5: Ruling: nodos con versión sync y async (RunnableLambda afunc) — las herramientas MCP son solo async y los tests son sync — coste: duplicación pequeña
Task 6: complete (commit e62e21f, tests: pytest tests/test_api.py tests/test_models.py tests/test_mcp_tools.py → 13 passed)
Task 6: Ruling: el contador tool_calls_count se reinicia por turno en la entrada de /chat — con checkpointer persistía entre turnos y bloqueaba herramientas — coste: ninguno
Task 6: Ruling: _bind_tools soporta RunnableWithFallbacks — with_fallbacks no expone bind_tools — coste: ninguno
Task 6: Ruling: añadido test_mcp_tools (MCP real por stdio + grafo) no previsto en el plan — cubre el camino de producción — coste: +30 s de suite
Task 7: partial (commit 0b509ca, tests: pytest → 45 passed; docker compose up NO verificado: no hay Docker en este PC)
Task 7: Ruling: usuario de solo lectura creado con 03-usuario.sh en lugar de .sql — un .sql de initdb no lee variables de entorno — coste: ninguno
Task 7: Ruling: añadido test_ficheros_docker_sincronizados — evita que el seed de Docker se desincronice del generador — coste: ninguno
Final review: subagente opus, 1 Critical + 9 Important + 13 Minor
Final: fixed #1 LIKE ESCAPE con barra invertida (MariaDB) — test_sql_sin_barras_invertidas RED→GREEN, suite 56/56
Final: fixed #2 cierre por límite sin tools enlazadas / system intermedio — test_limite_tool_calls RED→GREEN
Final: fixed #3 LIMITE_PROMPT al usuario y str(content) — test_limite_tool_calls + test_chat_misma_conversacion RED→GREEN
Final: fixed #4 router sin contexto — test_router_ve_la_conversacion RED→GREEN
Final: fixed #5 subproceso MCP por llamada — sesión persistente (abrir_herramientas_mcp), cubierto por test_mcp_tools
Final: fixed #6 truncado silencioso — test_movimientos_truncado RED→GREEN
Final: fixed #7 API sin autenticación — test_sin_clave_401, test_create_app_exige_clave RED→GREEN; compose en 127.0.0.1
Final: fixed #8 SQL filtrado al modelo — test_error_sql_no_se_filtra RED→GREEN
Final: fixed #9 fallback ante cualquier excepción — test_get_model_fallback RED→GREEN
Final: fixed #10 nombre completo — test_buscar_nombre_completo RED→GREEN
Final: fixed (re-grade Important) #11 rango 93 días, #13 ambos parámetros, #14 orden estable, #17 entorno del subproceso, #18 root password en api, #19 init script, #20 Dockerfile
Final: Ruling: router sigue con parseo por palabra en vez de with_structured_output — independiente del proveedor y testeable; "no es datos, es normativa" devuelve datos — coste: alguna clasificación errónea en frases negativas
Final: Ruling: thread_id lo envía el cliente y MemorySaver no tiene límite — una sola clave de staff en fase 1; checkpointer Postgres con TTL en fase 4 — coste: memoria creciente si se abusa con la clave
Final: Ruling: sin job de CI con MariaDB — no hay Docker en este PC; el test de SQL sin barras cubre el fallo concreto — coste: otras diferencias de dialecto pueden pasar
Final: minor (deferred): fechas como string ISO en vez de date/datetime
Final: minor (deferred): colación SQLite vs MariaDB (acentos) no reflejada en tests
Final: minor (deferred): redacción solo de IPv4, no IPv6
Final: minor (deferred): sin lock por thread_id ante peticiones concurrentes
Final: minor (deferred): /chat devuelve 500 genérico si falla el LLM o MCP
