from __future__ import annotations

from pathlib import Path


def test_config_read_write_redacts_and_preserves_secrets(tmp_path: Path):
    from rdagent.crypto.service.configuration import read_config, write_config

    env_path = tmp_path / ".env"
    env_path.write_text('OPENAI_API_KEY="sk-oldsecret"\nCHAT_MODEL="gpt-test"\n', encoding="utf-8")
    result = write_config({"OPENAI_API_KEY": "", "CHAT_MODEL": "gpt-new"}, path=env_path)
    assert result["written"] is True
    text = env_path.read_text(encoding="utf-8")
    assert 'OPENAI_API_KEY="sk-oldsecret"' in text
    assert 'CHAT_MODEL="gpt-new"' in text
    config = read_config(env_path)
    assert config["values"]["OPENAI_API_KEY"]["value"].startswith("sk-o")
    assert "secret" not in config["values"]["OPENAI_API_KEY"]["value"]
    assert list(tmp_path.glob(".env.bak.*"))


def test_environment_verify_reports_docker_missing_without_throwing(monkeypatch):
    import shutil

    from rdagent.crypto.service.environment import verify_environment

    real_which = shutil.which

    def fake_which(command):
        if command == "docker":
            return None
        return real_which(command)

    monkeypatch.setattr(shutil, "which", fake_which)
    result = verify_environment({"run_frontend_build": False, "binance_public_probe": False})
    docker = next(step for step in result["steps"] if step["name"] == "docker")
    assert docker["status"] == "blocked"
    llm = next(step for step in result["steps"] if step["name"] == "llm_chat_probe")
    assert llm["status"] == "skipped"


def test_environment_verify_skips_node_and_docker_inside_container(monkeypatch):
    from rdagent.crypto.service import environment

    monkeypatch.setattr(environment, "_running_in_container", lambda: True)
    result = environment.verify_environment({"run_frontend_build": False, "binance_public_probe": False})
    node = next(step for step in result["steps"] if step["name"] == "node")
    docker = next(step for step in result["steps"] if step["name"] == "docker")
    assert node["status"] == "skipped"
    assert docker["status"] == "skipped"


def test_config_and_environment_api_roundtrip(tmp_path: Path, monkeypatch):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.configuration as configuration
    import rdagent.crypto.service.environment as environment
    from rdagent.crypto.service.api import create_fastapi_app

    env_path = tmp_path / ".env"
    env_path.write_text('CHAT_MODEL="old"\nOPENAI_API_KEY="sk-oldsecret"\n', encoding="utf-8")
    monkeypatch.setattr(configuration, "ENV_PATH", env_path)
    monkeypatch.setattr(environment, "STATUS_PATH", tmp_path / "environment_status.json")

    client = TestClient(create_fastapi_app())
    assert client.get("/api/crypto/config/schema").status_code == 200
    config = client.get("/api/crypto/config").json()
    assert config["values"]["OPENAI_API_KEY"]["secret"] is True
    saved = client.put("/api/crypto/config", json={"values": {"CHAT_MODEL": "new", "OPENAI_API_KEY": ""}}).json()
    assert saved["written"] is True
    assert 'OPENAI_API_KEY="sk-oldsecret"' in env_path.read_text(encoding="utf-8")
    verify = client.post("/api/crypto/environment/verify", json={"run_frontend_build": False, "binance_public_probe": False}).json()
    assert "steps" in verify
    assert client.get("/api/crypto/environment/status").json()["steps"]


def test_config_schema_exposes_reserved_model_routing_fields():
    from rdagent.crypto.service.configuration import config_schema

    schema = config_schema()
    llm_group = next(group for group in schema["groups"] if group["group"] == "llm")
    keys = {field["key"]: field for field in llm_group["fields"]}
    assert "DEFAULT_CHAT_MODEL" in keys
    assert "RESEARCH_FACTOR_MODEL" in keys
    assert "MODEL_LAB_MODEL" in keys
    assert "PAPER_EXTRACTION_MODEL" in keys
    assert "IDEA_STUDIO_MODEL" in keys
    assert "ANALYSIS_REVIEW_MODEL" in keys
    assert "FALLBACK_CHAT_MODEL" in keys
    assert keys["CHAT_MODEL_MAP_JSON"]["field_type"] == "textarea_json"


def test_chat_probe_base_resolves_claude_to_root_base():
    from rdagent.app.utils.health_check import _resolve_chat_probe_base

    assert _resolve_chat_probe_base("claude-sonnet-4-6", "https://openqa.cn/v1") == "https://openqa.cn"
    assert _resolve_chat_probe_base("gpt-4o", "https://openqa.cn/v1") == "https://openqa.cn/v1"
