from __future__ import annotations

from rdagent.app.utils import health_check as health_mod


def test_env_check_does_not_probe_llm_without_config(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)

    called = {"chat": 0, "embedding": 0}
    monkeypatch.setattr(health_mod, "test_chat", lambda *args, **kwargs: called.__setitem__("chat", called["chat"] + 1))
    monkeypatch.setattr(
        health_mod,
        "test_embedding",
        lambda *args, **kwargs: called.__setitem__("embedding", called["embedding"] + 1),
    )

    result = health_mod.env_check(live_llm=False)
    assert result["status"] == "invalid_config"
    assert result["quota_safe"] is True
    assert called == {"chat": 0, "embedding": 0}


def test_env_check_stays_offline_safe_by_default(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("CHAT_MODEL", "openai/test-chat")
    monkeypatch.setenv("EMBEDDING_MODEL", "openai/test-embed")

    called = {"chat": 0, "embedding": 0}
    monkeypatch.setattr(health_mod, "test_chat", lambda *args, **kwargs: called.__setitem__("chat", called["chat"] + 1))
    monkeypatch.setattr(
        health_mod,
        "test_embedding",
        lambda *args, **kwargs: called.__setitem__("embedding", called["embedding"] + 1),
    )

    result = health_mod.env_check()
    assert result["status"] == "ok"
    assert result["mode"] == "config_only"
    assert result["quota_safe"] is True
    assert called == {"chat": 0, "embedding": 0}


def test_live_llm_check_runs_explicit_probe(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("CHAT_MODEL", "openai/test-chat")
    monkeypatch.setenv("EMBEDDING_MODEL", "openai/test-embed")
    monkeypatch.setattr(health_mod, "test_chat", lambda *args, **kwargs: (True, "chat-ok"))
    monkeypatch.setattr(health_mod, "test_embedding", lambda *args, **kwargs: (True, "embed-ok"))

    result = health_mod.env_check(live_llm=True)
    assert result["status"] == "ok"
    assert result["mode"] == "live_llm"
    assert result["quota_safe"] is False
    assert result["live_llm"]["chat_ok"] is True
