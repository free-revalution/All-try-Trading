import os

import pytest

from app.llm import minimax_client as mm


def test_forbidden_openai_host(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "sk-test")
    monkeypatch.setenv("MINIMAX_BASE_URL", "https://api.openai.com/v1")
    with pytest.raises(RuntimeError, match="Forbidden LLM host"):
        mm.resolve_base_url()


def test_forbidden_anthropic_host(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "sk-test")
    monkeypatch.setenv("MINIMAX_BASE_URL", "https://api.anthropic.com")
    with pytest.raises(RuntimeError, match="Forbidden LLM host"):
        mm.resolve_base_url()


def test_minimax_cn_host_ok(monkeypatch):
    monkeypatch.setenv("MINIMAX_BASE_URL", "https://api.minimax.cn/v1")
    assert mm.resolve_base_url().endswith("minimax.cn/v1")


def test_missing_key(monkeypatch, tmp_path):
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    empty = tmp_path / ".env"
    empty.write_text("", encoding="utf-8")
    mm._ENV_LOADED = False
    monkeypatch.setattr(mm, "load_dotenv", lambda path=None: empty)
    # force require_env to see empty after fake load
    def _load(_path=None):
        mm._ENV_LOADED = True
        return empty

    monkeypatch.setattr(mm, "load_dotenv", _load)
    with pytest.raises(RuntimeError, match="MINIMAX_API_KEY"):
        mm.make_client()


def test_smoke_chat_mocked(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "sk-test")
    monkeypatch.setenv("MINIMAX_BASE_URL", "https://api.minimax.cn/v1")

    class Msg:
        content = "pong"

    class Choice:
        message = Msg()

    class Resp:
        choices = [Choice()]

    class FakeCompletions:
        def create(self, **kwargs):
            assert kwargs["model"]
            assert kwargs.get("messages")
            return Resp()

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    monkeypatch.setattr(mm, "make_client", lambda: FakeClient())
    assert mm.smoke_chat() == "pong"
