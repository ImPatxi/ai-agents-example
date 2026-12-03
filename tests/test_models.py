from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.runnables import RunnableWithFallbacks

from staff_agent import models


def test_get_model_fallback(monkeypatch):
    usados = []
    monkeypatch.setattr(models, "init_chat_model", lambda m, **kw: usados.append(m) or FakeListChatModel(responses=["x"]))
    monkeypatch.setenv("MODEL_AGENT", "anthropic:a")
    monkeypatch.setenv("MODEL_AGENT_FALLBACK", "anthropic:b")
    assert isinstance(models.get_model("agent"), RunnableWithFallbacks)
    assert usados == ["anthropic:a", "anthropic:b"]
    # Solo errores transitorios: un 400 (petición mal formada) no debe esconderse cambiando de modelo.
    import anthropic

    m = models.get_model("agent")
    assert anthropic.BadRequestError not in m.exceptions_to_handle
    assert anthropic.RateLimitError in m.exceptions_to_handle


def test_get_model_sin_fallback_y_defecto(monkeypatch):
    usados = []
    monkeypatch.setattr(models, "init_chat_model", lambda m, **kw: usados.append(m) or FakeListChatModel(responses=["x"]))
    monkeypatch.delenv("MODEL_ROUTER", raising=False)
    monkeypatch.delenv("MODEL_AGENT_FALLBACK", raising=False)
    assert isinstance(models.get_model("router"), FakeListChatModel)
    assert usados == [models.DEFECTO["router"]]


def test_build_graph_acepta_modelo_con_fallback(monkeypatch):
    from langchain_core.tools import tool

    from staff_agent.graph import build_graph
    from tests.fakes import ScriptedToolModel

    monkeypatch.setattr(models, "init_chat_model", lambda m, **kw: ScriptedToolModel(script=[]))
    monkeypatch.setenv("MODEL_AGENT_FALLBACK", "anthropic:b")

    @tool
    def t() -> str:
        """t"""
        return "x"

    build_graph(FakeListChatModel(responses=["datos"]), models.get_model("agent"), [t])
