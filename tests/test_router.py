import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from staff_agent.router import make_router_node, parse_categoria
from tests.fakes import ScriptedToolModel, tool_call


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("datos", "datos"),
        ("Categoría: DATOS.", "datos"),
        ("acción", "accion"),
        ("Normativa", "normativa"),
        ("fuera_de_alcance", "fuera_de_alcance"),
        ("no sé", "fuera_de_alcance"),
        ("", "fuera_de_alcance"),
    ],
)
def test_parse_categoria(texto, esperado):
    assert parse_categoria(texto) == esperado


async def test_router_node_reinicia_contador():
    nodo = make_router_node(ScriptedToolModel(script=[AIMessage("normativa")]))
    salida = await nodo({"messages": [HumanMessage("¿Se puede robar a un EMS?")]})
    assert salida["categoria"] == "normativa"
    assert salida["tool_calls_count"] == 0 and salida["reintentos"] == 0
    assert salida["evidencia"] == [] and salida["fuentes"] == [] and salida["feedback"] is None


async def test_router_ve_la_conversacion():
    modelo = ScriptedToolModel(script=[AIMessage("datos")])
    historial = [
        HumanMessage("¿Movimientos de ABCD1234?"),
        tool_call("buscar_jugador", {"citizenid": "ABCD1234"}),
        ToolMessage("{}", tool_call_id="call_buscar_jugador_0"),
        AIMessage("¿Desde qué fecha?"),
        HumanMessage("2026-11-01"),
    ]
    await make_router_node(modelo)({"messages": historial})
    vistos = [m.content for m in modelo.inputs[0][1:]]
    # Ve la pregunta previa y la respuesta del agente, pero no los mensajes de herramientas.
    assert vistos == ["¿Movimientos de ABCD1234?", "¿Desde qué fecha?", "2026-11-01"]


def test_prompt_router_da_contexto_de_juego():
    """Sin este contexto, Haiku clasificó "¿policías para robar la joyería?" como fuera de alcance (visto en producción)."""
    from staff_agent.prompts import ROUTER_PROMPT

    assert "videojuego" in ROUTER_PROMPT and "robar la joyería?\" -> normativa" in ROUTER_PROMPT
