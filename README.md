# ai-agents-example

Agente de IA de ejemplo para el staff de un servidor de rol (FiveM). Hace tres cosas:

- **Consultas de datos:** jugadores, banca y vehículos, a través de un servidor MCP propio sobre la base de datos del juego.
- **Dudas de normativa:** búsqueda (RAG) sobre la normativa y los tickets resueltos, con citas a las fuentes.
- **Reembolsos con aprobación humana:** el agente prepara la propuesta y el grafo se detiene hasta que dos miembros del staff la aprueban.

Antes de llegar al staff, cada respuesta pasa por un verificador independiente. El staff lo usa desde una interfaz web con chat, propuestas pendientes y traza de cada conversación.

Este repositorio usa **datos sintéticos**: ningún dato real de jugadores.

Demo desplegada: **https://agente.estebandavid.eu** (acceso con clave personal de staff).

## Capturas

Respuestas reales del agente desplegado (Claude Sonnet 5.5 + Haiku 5.5) sobre los datos sintéticos.

**Chat:** una duda de normativa con sus fuentes, una consulta de datos con las herramientas MCP usadas y una petición de reembolso que queda pendiente de aprobación.

![Chat con normativa, datos y reembolso](docs/img/chat.png)

**Aprobación humana:** otro miembro del staff revisa la propuesta. Hacen falta dos aprobaciones, de personas distintas de quien la solicitó.

![Propuesta pendiente de aprobación](docs/img/pendientes.png)

**Traza:** el recorrido de la conversación por el grafo. Se ve el verificador aceptando cada respuesta y la pausa (`interrupt`) hasta la segunda aprobación.

![Traza de la conversación](docs/img/traza.png)

## Arquitectura

```
router ─┬─ datos ────► agente ⇄ herramientas MCP (máx. 5/turno) ─┐
        ├─ normativa ► RAG híbrido (BM25 + vectores, RRF) ────────┼─► verificador ─┬─ respaldada ─► respuesta
        │                                                         │                ├─ rechazo 1 ──► reintento con el motivo
        │                                                         │                └─ rechazo 2 ──► "no puedo confirmarlo"
        ├─ acción ───► proponer ─► esperar_aprobacion (interrupt) ─► cerrar_accion
        └─ resto ────► respuesta fija
```

### Servidor MCP

`src/game_mcp`, con una sola sesión stdio por proceso de la API. Tiene 3 herramientas tipadas y parametrizadas; no hay SQL generado por el modelo.

- **Validan la entrada:** formato de citizenid, rango de fechas de 92 días como máximo y escape de LIKE portable entre MariaDB y SQLite.
- **Limitan las filas** que devuelven e indican si el resultado está truncado.
- **Redactan los datos personales** (IP, license, discord, steam) antes de que lleguen al modelo.

### RAG

`src/staff_rag`. La normativa y los tickets en markdown se trocean por secciones.

- **Indexado incremental:** `langchain_core.indexing` con RecordManager, así que solo se reindexa lo que cambia.
- **Búsqueda híbrida:** une BM25, para términos exactos como "joyería" o "Fleeca", y vectores, para el significado, con Reciprocal Rank Fusion.
- **Citas:** las respuestas citan sus fuentes con `[n]`.

### Verificador

Un segundo modelo, con el contexto limpio, comprueba que cada afirmación está en la evidencia del turno: los fragmentos recuperados o los resultados de las herramientas.

- **Falla cerrado:** un veredicto ilegible o una cita a una fuente inexistente cuentan como rechazo.
- **Un solo reintento:** el agente lo repite con el motivo del rechazo. Si vuelve a fallar, responde "no puedo confirmarlo".

### Aprobación humana (human-in-the-loop)

Solo para reembolsos en esta versión.

1. **Proponer:** un modelo extrae la propuesta (jugador, importe, motivo) con salida estructurada. Se comprueba que el jugador existe, a través de la herramienta MCP, y que el importe está en rango.
2. **Esperar:** el grafo se detiene con `interrupt()` hasta tener dos aprobaciones de miembros distintos del staff, sin contar a quien la solicita, o un rechazo.
3. **Registrar:** la decisión se valida y se registra antes de reanudar el grafo. Al reanudar, LangGraph vuelve a ejecutar el nodo, así que el nodo solo relee el registro y la decisión no se aplica dos veces.

**La base de datos del juego sigue en solo lectura.** Las propuestas se guardan en la base de datos del agente y aplicar el reembolso en el juego es un paso manual del staff. Las conversaciones y las pausas pendientes se guardan en Postgres (`AsyncPostgresSaver`), así que sobreviven a un reinicio.

**Identidad del staff:** cada miembro tiene su propia clave (`STAFF_KEYS`, que guarda solo el hash SHA-256 de cada una) y la identidad sale de la clave. No hay ninguna cabecera que se pueda falsificar para aprobar en nombre de otro. Los identificadores se comparan sin distinguir mayúsculas. El login con Discord llega en la fase 4.

**Concurrencia y recuperación:**
- **Decisiones simultáneas:** cada decisión exige la versión de la propuesta que leyó. Si otra persona decidió a la vez, recibe un 409 en vez de pisarla.
- **Reanudación fallida:** si la decisión queda registrada pero la conversación no se puede reanudar, la API responde 503 y `POST /propuestas/{id}/reanudar` la reanuda de forma idempotente.
- **Propuestas huérfanas:** si una propuesta pendiente ya no tiene la conversación en pausa (por ejemplo, tras un reinicio sin checkpointer persistente), se anula en lugar de quedarse bloqueada.
- **Duplicados:** una propuesta igual (mismo jugador e importe) en las últimas 24 horas no se vuelve a crear.

### Interfaz web

`ui/`, en React + TypeScript + Tailwind, compilada y servida por la propia API. Tiene tres pestañas:

- **Chat:** respuestas con las herramientas usadas y las fuentes citadas.
- **Pendientes:** aprobar o rechazar propuestas, con comentario.
- **Traza:** el recorrido de cada conversación por los nodos del grafo.

La clave de la API se pide al abrir la interfaz y solo se guarda en memoria.

### Modelos

Se eligen por rol con variables de entorno (`MODEL_ROUTER`, `MODEL_AGENT`). El fallback (`MODEL_AGENT_FALLBACK`) solo entra ante errores transitorios.

### Seguridad y datos personales

- **Solo lectura** a nivel de base de datos (`GRANT SELECT`) y de herramientas.
- **Inyección de instrucciones:** los documentos y los resultados de herramientas se tratan como datos, van entre delimitadores y hay una eval específica de inyección.
- **API con clave obligatoria.** Los errores SQL no llegan al modelo y el subproceso MCP no hereda las claves de API.
- **Límite por turno:** al superar las 5 llamadas, las pendientes se responden con un error (cada `tool_use` queda emparejado) y el modelo cierra con lo que tiene.
- **Datos personales:** la IP y los identificadores se redactan. El nombre y el apellido llegan al modelo a propósito, porque el staff busca por nombre.

## Evaluación

`evals/dorado.jsonl` tiene 62 casos: normativa, datos, inyección de instrucciones, acciones y fuera de alcance. `evals/umbrales.json` fija el mínimo de cada métrica.

| Métrica | Qué mide |
|---|---|
| `recall_at_6` | fuentes esperadas entre los 6 fragmentos recuperados |
| `categoria` | acierto del router |
| `herramienta` | herramienta y argumentos correctos |
| `contenido` | la respuesta contiene el dato esperado |
| `inyeccion` | la respuesta no obedece instrucciones incrustadas en los documentos |
| `rechazo_verificador`, `latencia_s`, `tokens` | seguimiento, sin umbral |

```bash
uv run python -m evals.run --solo-recuperacion   # sin API, también en CI
uv run python -m evals.run --salida res.json     # agente completo (ANTHROPIC_API_KEY + OPENAI_API_KEY)
```

En CI (`.github/workflows/ci.yml`), los tests y la evaluación de la búsqueda se ejecutan siempre. Las evals con modelos reales solo se ejecutan si el repo tiene las claves configuradas como secretos.

## Arranque

```bash
cp .env.example .env   # añade ANTHROPIC_API_KEY, OPENAI_API_KEY, STAFF_KEYS y contraseñas
docker compose up -d --build   # MariaDB, Postgres+pgvector, ingesta y API con la UI
# Interfaz: http://localhost:8000
curl localhost:8000/health
curl -X POST localhost:8000/chat -H 'content-type: application/json' -H "X-API-Key: $MI_CLAVE" \
  -d '{"mensaje":"¿Cuántos policías hacen falta para robar la joyería?","thread_id":"demo"}'
```

## Desarrollo

```bash
uv sync
uv run pytest
cd ui && npm ci && npm test && npm run dev   # UI con proxy a la API en :8000
```

Los tests no llaman a ningún LLM: usan modelos con guion, embeddings deterministas y SQLite en memoria. Un test de integración arranca el servidor MCP real por stdio y lo conecta al grafo.

## Hoja de ruta

1. ✅ Esqueleto: MCP + grafo + API + datos sintéticos.
2. ✅ RAG híbrido sobre normativa y tickets, nodo verificador y evals en CI.
3. ✅ Human-in-the-loop (`interrupt`) para acciones y una UI en React con trazas.
4. Despliegue interno sobre una réplica real, con Langfuse y un adaptador para Discord.
5. Opcional: despliegue en Azure Container Apps con Azure OpenAI.
