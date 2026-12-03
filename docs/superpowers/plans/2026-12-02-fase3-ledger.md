# SDD ledger — plan: docs/superpowers/plans/2026-12-02-fase3-hitl-ui.md
Pre-flight: T1→T2,T3 RegistroPropuestas OK; T2→T3 interrupt payload {propuesta} OK; T3→T4 contrato HTTP OK
Task 1: complete (commit 5693475, tests: pytest tests/test_propuestas.py -> 6 passed in 0.52s)
Task 1: Ruling: añadido RegistroPropuestas.comprobar() (no estaba en el plan) — la API valida antes de reanudar el grafo con el mismo código que aplica la decisión — coste: ninguno
Task 2: complete (commit 7f3d84e, tests: pytest -> 110 passed in 62.88s (0:01:02))
Task 2: Ruling: el nodo no aplica aprobaciones; las aplica la API y el nodo relee el registro — al reanudar LangGraph re-ejecuta el nodo y re-devuelve los resume anteriores, así que aplicar en el nodo duplicaría aprobaciones — coste: el grafo depende de que quien reanuda haya registrado la decisión
Task 2: Ruling: acción dividida en proponer → esperar_aprobacion → cerrar_accion — el estado de un nodo interrumpido no se persiste; así propuesta_id queda en el checkpoint y no se crean propuestas duplicadas — coste: ninguno
Task 3: complete (commit 202b4b5, tests: pytest -> 120 passed in 63.63s (0:01:03))
Task 3: Ruling: la API aplica la decisión en el registro antes de reanudar (en vez de solo validar) — consecuencia del Ruling de Task 2 — coste: si el grafo falla al reanudar, la aprobación ya consta; reanudar de nuevo es idempotente
Task 4: complete (commit 0dae0c2, tests: pytest -> 121 passed in 63.65s (0:01:03); vitest 3 passed; vite build OK)
Task 4: Ruling: tests de UI en un solo App.test.tsx (integración por pestañas) en vez de uno por componente — cubren los flujos reales con fetch simulado — coste: menos granularidad
Task 5: complete (commit aa045a2, tests: pytest -> 124 passed in 91.10s (0:01:31); vitest + build OK)
Task 5: Ruling: checkpointer AsyncPostgresSaver cuando hay PG_URL (no estaba en el plan) — con MemorySaver un reinicio perdía las interrupciones mientras el registro las daba por pendientes — coste: sin probar contra Postgres real (no hay Docker)
Task 5: Ruling: validar_jugador extraído a mcp_tools.crear_validador_jugador y probado con el MCP real — la salida de las herramientas MCP es una lista de bloques, no un str — coste: ninguno
Task 5: Ruling: el commit de integración se hizo en dos partes (un bloque de script falló por comillas y solo entraron Dockerfile + checkpointer); completado en el commit 3fbf547
Final review: subagente opus, 0 Critical + 6 Important + 9 Minor
Final: fixed I1 aprobaciones simultáneas — test_decision_concurrente_no_se_pierde RED→GREEN
Final: fixed I2 registro↔checkpoint — test_propuesta_huerfana_tras_reinicio, test_reanudar_es_idempotente RED→GREEN
Final: fixed I3 X-Staff-Id sin autenticar — test_identidad_sale_de_la_clave, test_staff_keys_desde_entorno, test_revisor_sin_distinguir_mayusculas RED→GREEN; UI: Clave incorrecta, No ofrece aprobar las propuestas propias
Final: fixed I4 propuestas duplicadas — test_no_duplica_propuesta_igual, test_similar_reciente RED→GREEN
Final: fixed I5 Dockerfile sin .dockerignore — .dockerignore + job docker build en CI (sin probar aquí: no hay Docker)
Final: fixed I6 conexión única a Postgres — AsyncConnectionPool + tests/test_postgres.py (se salta sin PG_TEST_URL; corre en el job postgres de CI)
Final: fixed (re-grade) M4 validador engañoso, M5 importe decimal → 500, M8 tsbuildinfo versionado, M9 tests de API de rechazo y resuelta
Final: Ruling: STAFF_KEYS guarda hashes SHA-256 sin sal — claves aleatorias largas generadas por el admin; con claves débiles convendría un KDF — coste: claves débiles serían atacables si se filtra el .env
Final: Ruling: nueva columna version sin migración — la BD del agente es nueva en esta fase — coste: una BD creada con el commit previo necesita recrearse
Final: minor (deferred): SQLAlchemy síncrono dentro de endpoints async (bloquea el event loop)
Final: minor (deferred): /trazas y /chat permiten acceder a hilos de otros miembros del staff
Final: minor (deferred): dos /chat simultáneos en el mismo hilo sin lock
Final: minor (deferred): Traza.tsx no sigue a conversaciones nuevas ni limpia pasos tras error
