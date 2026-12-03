# ai-agents-example — Fase 3 (human-in-the-loop + UI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** El agente puede proponer reembolsos que solo quedan aprobados tras la aprobación de dos miembros distintos del staff (`interrupt` de LangGraph), y el staff usa una interfaz web para chatear, aprobar o rechazar y ver la traza de cada conversación.

**Architecture:** Nueva ruta `accion` en el grafo. Un modelo extrae la propuesta con salida estructurada, se valida (el jugador existe, importe en rango) y el grafo se detiene con `interrupt()` hasta tener dos aprobaciones de revisores distintos, o un rechazo. Las propuestas se guardan en una base de datos propia del agente, nunca en la del juego: aplicar el reembolso en el juego sigue siendo un paso manual del staff, según su procedimiento. La API expone pendientes, aprobaciones y trazas (historial de checkpoints). La UI es React + Vite + TypeScript + Tailwind y se compila en ficheros estáticos que sirve FastAPI.

**Tech Stack:** fase 2 + `langgraph.types.interrupt/Command`, SQLAlchemy (tabla `propuestas`), React 19, Vite, TypeScript, Tailwind 4, Vitest + Testing Library.

**Spec:** `DESIGN.md` (Grafo paso 5, "Aprobaciones", Fase 3; normativa sintética `data/normativa/staff.md`: "Un reembolso necesita la aprobación de dos miembros del staff… Nunca se reembolsa a un jugador conectado").

## Global Constraints

- La BD del juego sigue siendo **solo lectura**. Las propuestas viven en `AGENT_DB_URL` (por defecto `sqlite:///agente.db`; Postgres en compose).
- Acciones soportadas en v1: solo `reembolso`. Cualquier otra acción → mensaje fijo "Esa acción no está habilitada; solo puedo preparar reembolsos para aprobación."
- `APROBACIONES_NECESARIAS = 2`, revisores distintos entre sí y distintos de quien la solicitó (`X-Staff-Id`).
- `IMPORTE_MAX = 1_000_000`; el importe debe ser un entero positivo.
- El revisor se identifica con la cabecera `X-Staff-Id` (1–50 caracteres `[\w.-]`), además de `X-API-Key`.
- La UI no guarda la API key en `localStorage`: la pide al abrirla y la mantiene en memoria.
- Textos de la UI en español.

## Review Focus

1. La misma persona aprueba dos veces, o quien solicita aprueba la suya → 409, no cuenta como segunda aprobación. (Task 3: `test_mismo_revisor_no_cuenta`, `test_solicitante_no_aprueba`)
2. Aprobación sobre un `thread_id` sin nada pendiente, o ya resuelto → 404/409, no reanuda nada. (Task 3: `test_aprobar_sin_pendiente`)
3. Propuesta con citizenid inexistente o importe ≤ 0 o > máximo → no se crea interrupción; respuesta clara. (Task 2: `test_propuesta_invalida_no_interrumpe`)
4. Un rechazo tras una aprobación → la propuesta queda rechazada, no aprobada. (Task 2: `test_rechazo_tras_una_aprobacion`)
5. Mensaje nuevo en una conversación con una propuesta pendiente → 409 "hay una propuesta pendiente", no se pierde la interrupción. (Task 3: `test_chat_con_pendiente`)

---

### Task 1: Registro de propuestas

**Files:** Create `src/staff_agent/propuestas.py`; Test `tests/test_propuestas.py`

**Interfaces:**
- `class EstadoPropuesta(StrEnum): PENDIENTE, APROBADA, RECHAZADA`.
- `class RegistroPropuestas`: `__init__(self, url: str)` (crea la tabla `propuestas`: `id` uuid str PK, `thread_id`, `tipo`, `citizenid`, `importe` int, `motivo`, `solicitado_por`, `aprobaciones` JSON list[{revisor, comentario, fecha}], `estado`, `creada`, `resuelta`); `crear(thread_id, tipo, citizenid, importe, motivo, solicitado_por) -> dict`; `obtener(id) -> dict | None`; `pendiente_de(thread_id) -> dict | None`; `pendientes() -> list[dict]`; `aprobar(id, revisor, comentario) -> dict`; `rechazar(id, revisor, comentario) -> dict`.
- `class ErrorAprobacion(ValueError)` con `codigo: Literal["no_encontrada", "resuelta", "mismo_revisor", "solicitante"]`.
- `aprobar` pasa a `APROBADA` al llegar a `APROBACIONES_NECESARIAS`; `rechazar` resuelve como `RECHAZADA` en cualquier momento.

- [ ] Tests (SQLite en `tmp_path`): `test_crear_y_pendientes`, `test_dos_aprobaciones_distintas_aprueban`, `test_mismo_revisor_error`, `test_solicitante_error`, `test_rechazar_resuelve`, `test_operar_resuelta_error`.
- [ ] FAIL → implementar (SQLAlchemy Core) → PASS → commit `feat: registro de propuestas`.

### Task 2: Ruta de acciones con interrupt

**Files:** Modify `src/staff_agent/graph.py`, `state.py`, `prompts.py` (añadir `ACCION_PROMPT`); Test `tests/test_acciones.py`

**Interfaces:**
- `class PropuestaReembolso(BaseModel)`: `es_reembolso: bool`, `citizenid: str | None`, `importe: int | None`, `motivo: str | None`.
- `build_graph(..., registro: RegistroPropuestas | None = None, validar_jugador: Callable[[str], Awaitable[bool]] | None = None)`. Sin `registro`, `accion` sigue con respuesta fija (compatibilidad).
- Estado: `solicitado_por: str | None` (llega en la entrada del turno).
- Nodo `accion`: `router_model.with_structured_output(PropuestaReembolso)` sobre la conversación visible. No es reembolso → `MENSAJE_ACCION_NO_HABILITADA`. Datos inválidos (citizenid con formato incorrecto o inexistente según `validar_jugador`, importe fuera de rango) → mensaje que explica qué falta, sin propuesta. Válida → `registro.crear(...)` y bucle: `decision = interrupt({"propuesta": <dict>})`. La decisión `{"aprobado": bool, "revisor": str, "comentario": str}` se aplica con `registro.aprobar/rechazar`. Termina cuando la propuesta está `APROBADA` o `RECHAZADA` y responde con un mensaje fijo que incluye el id y los revisores. Aprobada: "…queda registrada; aplícala cuando el jugador esté desconectado".
- La validación de revisores (`ErrorAprobacion`) se comprueba en la API **antes** de reanudar (Task 3), así que el nodo nunca recibe una decisión inválida.
- [ ] Tests (MemorySaver, `FakeStructuredModel` en `tests/fakes.py` que devuelve un `PropuestaReembolso` fijo): `test_reembolso_interrumpe` (`graph.ainvoke` devuelve `__interrupt__` con la propuesta; estado pendiente en el registro), `test_dos_aprobaciones_completan` (`Command(resume=...)` ×2 → mensaje final de aprobado, estado `APROBADA`), `test_rechazo_tras_una_aprobacion`, `test_propuesta_invalida_no_interrumpe` (importe 0, citizenid "x", jugador inexistente), `test_otra_accion_no_habilitada`.
- [ ] FAIL → implementar → PASS → commit `feat: acciones con aprobacion humana (interrupt)`.

### Task 3: API de aprobaciones y trazas

**Files:** Modify `src/staff_agent/api.py`; Test `tests/test_api.py` (añadir), `tests/test_api_aprobaciones.py`

**Interfaces:**
- `ChatIn` igual; cabecera `X-Staff-Id` obligatoria en `/chat` y `/aprobaciones`.
- `ChatOut` añade `pendiente: dict | None` (la propuesta si el grafo quedó interrumpido).
- `POST /chat`: si hay una propuesta pendiente en el `thread_id` → 409 `{"detail": "Hay una propuesta pendiente en esta conversación."}`.
- `GET /pendientes` → `list[propuesta]`.
- `POST /aprobaciones` body `{"propuesta_id": str, "aprobado": bool, "comentario": str (0–500)}` → valida con el registro (que la propuesta existe y está pendiente; revisor distinto del solicitante y de los anteriores: `ErrorAprobacion` → 404 si no existe, 409 en el resto) y después reanuda el grafo con `Command(resume=…)` en el `thread_id` de la propuesta. Devuelve `ChatOut`.
- `GET /trazas/{thread_id}` → `list[{"paso": int, "nodo": str, "resumen": str, "fecha": str}]` a partir de `graph.aget_state_history`, del más antiguo al más reciente. `resumen`: categoría, herramientas llamadas, nº de fuentes o veredicto del verificador según el nodo.
- `create_app(graph=None, api_key=None, registro=None)`.
- [ ] Tests: `test_chat_devuelve_pendiente`, `test_chat_con_pendiente` (409), `test_aprobar_dos_revisores` (estado final aprobado y `pendiente` None), `test_mismo_revisor_no_cuenta` (409), `test_solicitante_no_aprueba` (409), `test_aprobar_sin_pendiente` (404), `test_pendientes_lista`, `test_trazas_ordenadas` (contiene `router` y `agente` en orden), `test_staff_id_obligatorio` (422 o 401 sin cabecera).
- [ ] FAIL → implementar → PASS → commit `feat: API de aprobaciones, pendientes y trazas`.

### Task 4: UI React

**Files:** Create `ui/` (Vite + React + TS + Tailwind 4): `ui/src/api.ts` (cliente con `X-API-Key` y `X-Staff-Id` en memoria), `ui/src/App.tsx` (pestañas Chat · Pendientes · Traza), `ui/src/components/Chat.tsx`, `Pendientes.tsx`, `Traza.tsx`, `Acceso.tsx`; tests `ui/src/**/*.test.tsx`. Modify `src/staff_agent/api.py` (servir `src/staff_agent/static/` en `/` si existe), `.gitignore` (`ui/node_modules`, `src/staff_agent/static/`).

**Interfaces:**
- `Acceso`: formulario de API key y staff id → los guarda en estado de React (no en `localStorage`).
- `Chat`: muestra mensajes, `categoria`, `herramientas` como etiquetas, `fuentes` como lista; si `pendiente` existe, muestra la tarjeta de la propuesta y enlaza a Pendientes.
- `Pendientes`: lista `GET /pendientes`; botones Aprobar / Rechazar con comentario; muestra los errores 409 tal cual (`detail`).
- `Traza`: selector de `thread_id` (de las conversaciones de la sesión) → timeline de `GET /trazas/{id}`.
- Build: `npm run build` → `../src/staff_agent/static`.
- [ ] Tests Vitest + Testing Library con `fetch` simulado: `Chat envía cabeceras y pinta fuentes`, `Pendientes muestra el 409 del mismo revisor`, `Acceso no usa localStorage`.
- [ ] Test Python `test_sirve_ui` (con un `index.html` temporal en un directorio estático inyectado).
- [ ] `npm test` y `npm run build` sin errores → commit `feat: interfaz web del staff`.

### Task 5: Integración, compose, CI y README

**Files:** Modify `Dockerfile` (etapa `node:22-slim` que compila la UI y copia `static/` a la imagen final), `docker-compose.yml` (`AGENT_DB_URL` en Postgres), `.github/workflows/ci.yml` (job `ui`: `npm ci`, `npm test`, `npm run build`), `.env.example`, `README.md` (aprobaciones, UI, captura de la arquitectura actualizada), `src/staff_agent/api.py` (lifespan: crea `RegistroPropuestas(AGENT_DB_URL)` y `validar_jugador` vía la herramienta MCP `buscar_jugador`).
- [ ] Test `test_lifespan_sin_graph_construye_registro` con monkeypatch (sin MCP real: se inyectan fakes).
- [ ] Suite completa Python + `npm test` → commit `chore: integracion fase 3 (docker, CI, README)`.
