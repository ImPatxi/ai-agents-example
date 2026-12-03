from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedToolModel(BaseChatModel):
    """Devuelve mensajes de un guion en orden (repite el último si se agota) y registra lo que recibe."""

    script: list[AIMessage]
    i: int = 0
    inputs: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedToolModel":
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.inputs.append(list(messages))
        msg = self.script[min(self.i, len(self.script) - 1)]
        self.i += 1
        return ChatResult(generations=[ChatGeneration(message=msg.model_copy())])


def tool_call(nombre: str, args: dict, n: int = 0) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nombre, "args": args, "id": f"call_{nombre}_{n}"}])


class FakeStructuredModel(ScriptedToolModel):
    """Modelo cuyo with_structured_output devuelve siempre el mismo objeto."""

    salida: Any = None

    def with_structured_output(self, schema: Any, **kwargs: Any):
        from langchain_core.runnables import RunnableLambda

        return RunnableLambda(lambda _: self.salida)
