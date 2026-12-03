# ai-agents-example — diseño v0.1 (2026-12-02)

## Qué es
Agente para el staff del servidor: responde dudas de normativa y soporte (RAG sobre documentación y tickets) y consulta datos del juego (jugadores, economía, vehículos, logs) mediante herramientas expuestas por un servidor MCP. Las acciones con efecto (p. ej. proponer un reembolso) requieren aprobación humana.

## Por qué
Un ejemplo completo y defendible de agente de IA en producción: Python, LangGraph, RAG, MCP, tool calling, evaluación, guardrails, aprobación humana, backend y frontend.

## Objetivos
- Uso real por el staff del servidor.
- Repositorio público en GitHub con datos sintéticos, demostrable en 5 minutos (`docker compose up`).
- Métricas de calidad medidas, no afirmadas: evals en CI.

## No objetivos (v1)
- Escritura directa en la BD de producción.
- Fine-tuning de modelos.
- Interfaz para jugadores.

## Anti-objetivos
- Que el repo público contenga datos reales de jugadores.
- SQL libre generado por el LLM contra producción.
- Abstracción innecesaria: nada de capas que no use la v1.

## Enfoques considerados
| | Enfoque | A favor | En contra |
|---|---|---|---|
| **A (elegido)** | LangGraph + servidor MCP propio + pgvector | Estándar de facto para agentes con estado; independiente del proveedor de modelo | Más piezas que un SDK directo |
| B | Google ADK + Gemini | Buena integración con Gemini y Vertex | Menos demanda en el mercado; ata a Google |
| C | SDK del proveedor sin framework | Más simple | Sin persistencia de estado, interrupciones ni orquestación: habría que reconstruirlas a mano |

## Arquitectura
```
React (chat + panel de trazas) ── FastAPI ── LangGraph ──┬── LLM (router de modelos)
                                                         ├── Retriever (pgvector)
                                                         └── Cliente MCP ── game-mcp (FastMCP) ── MariaDB (réplica, usuario solo lectura)
Langfuse (trazas, coste, latencia)      Evals en GitHub Actions
```

### Grafo (LangGraph)
1. **router** — clasifica la petición: `normativa` | `datos` | `accion` | `fuera_de_alcance`. Modelo barato.
2. **rag** — recupera k fragmentos (híbrido: BM25 + vector, reranking) y responde citando fuentes.
3. **tools** — agente ReAct con las herramientas MCP; máximo N llamadas por turno.
4. **verificador** — segundo modelo, contexto limpio: comprueba que cada afirmación está respaldada por una fuente o por el resultado de una herramienta. Si falla, reintenta una vez o responde "no lo sé".
5. **aprobacion** — `interrupt()` de LangGraph para cualquier acción; el staff aprueba o rechaza desde la UI. Estado persistido (checkpointer Postgres).

### Servidor MCP `game-mcp` (Python, SDK oficial `mcp`)
Herramientas tipadas, parametrizadas, de solo lectura:
- `buscar_jugador(citizenid | nombre)`
- `movimientos_banco(citizenid, desde, hasta)`
- `vehiculos_jugador(citizenid)`
- `eventos_log(tipo, desde, hasta, filtro)`
- `buscar_ticket(id | texto)`
- `proponer_reembolso(citizenid, importe, motivo)` → no ejecuta: crea una propuesta pendiente de aprobación.

Usuario MariaDB con `SELECT` solo sobre las vistas necesarias. Redacción de PII (IP, identificadores de Rockstar o Discord) antes de devolver al modelo.

### RAG
- **Fuentes:** normativa del servidor, documentación interna exportada a markdown, transcripts de tickets resueltos.
- **Ingesta:** chunking por encabezados, metadatos (fuente, fecha, categoría) y reindexado incremental por hash.
- **Embeddings:** proveedor configurable (OpenAI `text-embedding-3-small` por defecto).
- **Almacén:** Postgres + pgvector, el mismo Postgres del checkpointer.

### Routing de modelos
Configuración por nodo (router y verificador baratos; tools y rag de gama media), con fallback ante 429/503 y límite de coste por conversación. Proveedores intercambiables: Anthropic, OpenAI y Azure OpenAI.

### Guardrails
- El contenido de tickets y documentos se trata como dato: delimitado y nunca ejecutado como instrucción. Hay un test específico de prompt injection en las evals.
- Límite de llamadas a herramientas y de tokens por turno.
- Toda acción pasa por aprobación humana y queda registrada.

### Evaluación
- **Conjunto dorado:** unas 60 preguntas (normativa, datos, acciones, injection, fuera de alcance).
- **Métricas:** recall@k del retriever, precisión del tool calling (herramienta y argumentos), fidelidad a las fuentes (LLM juez más revisión manual de una muestra), tasa de "no lo sé" correcta, coste y latencia por respuesta.
- **CI:** se ejecuta en cada PR; falla si alguna métrica baja del umbral.

## Datos
- **Repo público:** generador de datos sintéticos con el mismo esquema (jugadores, banco, vehículos, logs, tickets).
- **Despliegue real:** réplica o snapshot de MariaDB, nunca la BD de producción directa; acceso desde la red interna.

## Stack
Python 3.12, LangGraph, langchain-core, FastAPI, SDK `mcp`, Postgres 16 + pgvector, Langfuse, React + Vite + TypeScript + Tailwind, Docker Compose, GitHub Actions, pytest.

## Fases
1. **Esqueleto:** compose, datos sintéticos, servidor MCP con 3 herramientas, grafo router → tools → respuesta.
2. **RAG:** híbrido + reranking, verificador, primeras evals en CI.
3. **Aprobaciones:** HITL con interrupt + UI de trazas y aprobaciones.
4. **Producción interna:** réplica real, Langfuse, adaptador Discord para el staff.
5. **Opcional:** despliegue de la demo en Azure Container Apps con Azure OpenAI (cubre el requisito de cloud).

## Decisiones tomadas por Claude (revisables)
- Interfaz web primero; Discord en la fase 4.
- pgvector en vez de Qdrant u OpenSearch, para tener menos servicios.
- Langfuse autoalojado en vez de LangSmith (gratuito y open source).
- Repo nuevo e independiente de los recursos de FiveM.

## Lo que queda al implementador
Esquema exacto de las vistas MariaDB, prompts, umbrales de las evals, estructura de carpetas.
