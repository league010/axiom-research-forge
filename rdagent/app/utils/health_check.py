from __future__ import annotations

import os
import socket
from urllib.parse import urlparse

import fire
from litellm import completion, embedding
from litellm.utils import ModelResponse

from rdagent.log import rdagent_logger as logger
from rdagent.utils.env import cleanup_container

try:
    import docker
except Exception:  # pragma: no cover - optional dependency behavior
    docker = None


def _normalize_api_base(base: str | None) -> str | None:
    if not base:
        return None
    return str(base).rstrip("/")


def _looks_anthropic_model(model: str | None) -> bool:
    lowered = str(model or "").lower()
    return lowered.startswith("claude") or lowered.startswith("anthropic/")


def _resolve_chat_probe_base(model: str | None, base: str | None) -> str | None:
    normalized = _normalize_api_base(base)
    if not normalized:
        return None
    if _looks_anthropic_model(model) and normalized.endswith("/v1"):
        return normalized[: -len("/v1")]
    return normalized


def _redact_secret(value: str | None) -> str:
    if not value:
        return ""
    return f"{value[:4]}***{value[-4:]}" if len(value) >= 8 else "***"


def _maybe_log_connection_hint(api_base: str | None, exc: BaseException) -> None:
    if not api_base:
        return
    msg = str(exc).lower()
    markers = ("connection", "connect", "refused", "unreachable", "timed out", "timeout", "name or service not known", "getaddrinfo", "errno")
    if not any(marker in msg for marker in markers):
        return
    normalized = _normalize_api_base(api_base) or api_base
    parsed = urlparse(normalized)
    hostport = f"{parsed.hostname}:{parsed.port}" if parsed.hostname and parsed.port else (parsed.hostname or normalized)
    logger.warning(
        "连接提示 / Connection hint: "
        f"api_base={normalized} is not reachable. "
        f"Try `curl -sS '{normalized}/models'` and verify service startup, routing, firewall, and 0.0.0.0 binding. "
        f"Target host: {hostport}"
    )


def _configured_model_env() -> dict:
    backend = os.getenv("BACKEND", "")
    chat_model = os.getenv("CHAT_MODEL", "")
    embedding_model = os.getenv("EMBEDDING_MODEL", "")

    if "DEEPSEEK_API_KEY" in os.environ:
        chat_api_key = os.getenv("DEEPSEEK_API_KEY")
        chat_api_base = os.getenv("DEEPSEEK_API_BASE") or os.getenv("OPENAI_API_BASE")
        embedding_api_key = os.getenv("LITELLM_PROXY_API_KEY")
        embedding_api_base = os.getenv("LITELLM_PROXY_API_BASE")
        provider = "deepseek"
    elif "OPENAI_API_KEY" in os.environ:
        chat_api_key = os.getenv("OPENAI_API_KEY")
        chat_api_base = os.getenv("OPENAI_API_BASE")
        embedding_api_key = os.getenv("EMBEDDING_OPENAI_API_KEY") or os.getenv("LITELLM_PROXY_API_KEY") or chat_api_key
        embedding_api_base = os.getenv("EMBEDDING_OPENAI_BASE_URL") or os.getenv("LITELLM_PROXY_API_BASE") or chat_api_base
        provider = "openai-compatible"
    else:
        chat_api_key = None
        chat_api_base = None
        embedding_api_key = None
        embedding_api_base = None
        provider = "missing"

    return {
        "backend": backend,
        "provider": provider,
        "chat_model": chat_model,
        "embedding_model": embedding_model,
        "chat_api_key_present": bool(chat_api_key),
        "embedding_api_key_present": bool(embedding_api_key),
        "chat_api_key_preview": _redact_secret(chat_api_key),
        "embedding_api_key_preview": _redact_secret(embedding_api_key),
        "chat_api_base": _normalize_api_base(chat_api_base),
        "embedding_api_base": _normalize_api_base(embedding_api_base),
    }


def _validate_config_only() -> dict:
    config = _configured_model_env()
    issues: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []

    if not config["backend"]:
        warnings.append("Missing BACKEND. Default backend fallback may be used, but explicit configuration is recommended.")
        suggestions.append("Set BACKEND=rdagent.oai.backend.LiteLLMAPIBackend.")
    if not config["chat_model"]:
        issues.append("Missing CHAT_MODEL.")
    if not config["embedding_model"]:
        issues.append("Missing EMBEDDING_MODEL.")
    if not config["chat_api_key_present"]:
        issues.append("Missing chat API key.")
    if not config["embedding_api_key_present"]:
        issues.append("Missing embedding API key.")

    status = "ok" if not issues else "invalid_config"
    return {
        "status": status,
        "mode": "config_only",
        "config": config,
        "issues": issues,
        "warnings": warnings,
        "suggestions": suggestions,
        "quota_safe": True,
    }


def test_chat(chat_model, chat_api_key, chat_api_base):
    logger.info(f"Chat probe / 聊天模型探针: {chat_model}")
    normalized = _resolve_chat_probe_base(chat_model, chat_api_base)
    try:
        if normalized is None:
            response: ModelResponse = completion(model=chat_model, api_key=chat_api_key, messages=[{"role": "user", "content": "Hello!"}])
        else:
            response = completion(model=chat_model, api_key=chat_api_key, api_base=normalized, messages=[{"role": "user", "content": "Hello!"}])
        logger.info("Chat live probe passed.")
        return True, getattr(response, "model", chat_model)
    except Exception as exc:  # noqa: BLE001
        logger.error(f"Chat live probe failed: {exc}")
        _maybe_log_connection_hint(normalized, exc)
        return False, str(exc)


def test_embedding(embedding_model, embedding_api_key, embedding_api_base):
    logger.info(f"Embedding probe / 向量模型探针: {embedding_model}")
    normalized = _normalize_api_base(embedding_api_base)
    try:
        response = embedding(model=embedding_model, api_key=embedding_api_key, api_base=normalized, input="Hello world!", encoding_format="float")
        logger.info("Embedding live probe passed.")
        return True, bool(response)
    except Exception as exc:  # noqa: BLE001
        logger.error(f"Embedding live probe failed: {exc}")
        _maybe_log_connection_hint(normalized, exc)
        return False, str(exc)


def env_check(live_llm: bool = False) -> dict:
    summary = _validate_config_only()
    if summary["status"] != "ok" or not live_llm:
        if summary["status"] != "ok":
            logger.error("Configuration check failed. Live LLM probes skipped.")
        else:
            logger.info("Offline-safe config check passed. Live LLM probes are disabled by default.")
        return summary

    config = summary["config"]
    logger.info("Starting live LLM probes. This consumes quota.")
    embedding_ok, embedding_detail = test_embedding(config["embedding_model"], os.getenv("EMBEDDING_OPENAI_API_KEY") or os.getenv("LITELLM_PROXY_API_KEY") or os.getenv("OPENAI_API_KEY"), config["embedding_api_base"])
    chat_ok, chat_detail = test_chat(config["chat_model"], os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY"), config["chat_api_base"])
    summary["mode"] = "live_llm"
    summary["quota_safe"] = False
    summary["live_llm"] = {
        "chat_ok": chat_ok,
        "chat_detail": chat_detail,
        "embedding_ok": embedding_ok,
        "embedding_detail": embedding_detail,
    }
    summary["status"] = "ok" if chat_ok and embedding_ok else "live_probe_failed"
    return summary


def config_check() -> dict:
    result = env_check(live_llm=False)
    logger.info(f"Config check summary: {result['status']}")
    return result


def live_llm_check() -> dict:
    result = env_check(live_llm=True)
    logger.info(f"Live LLM check summary: {result['status']}")
    return result


def check_docker_status() -> dict:
    if docker is None:
        return {"status": "unavailable", "issue": "docker-py is not installed."}
    container = None
    try:
        client = docker.from_env()
        client.images.pull("hello-world")
        container = client.containers.run("hello-world", detach=True)
        logs = container.logs().decode("utf-8", errors="replace")
        logger.info(logs)
        logger.info("Docker health check passed.")
        return {"status": "ok"}
    except Exception as exc:  # noqa: BLE001
        logger.error(f"Docker check failed: {exc}")
        return {
            "status": "failed",
            "issue": str(exc),
            "suggestion": "Check Docker daemon, permissions, and local installation.",
        }
    finally:
        cleanup_container(container, "health check")


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as handle:
        return handle.connect_ex(("127.0.0.1", port)) == 0


def check_and_list_free_ports(start_port: int = 19899, max_ports: int = 10) -> dict:
    occupied = is_port_in_use(port=start_port)
    if not occupied:
        logger.info("Port 19899 is free.")
        return {"status": "ok", "occupied": False, "port": start_port, "free_ports": []}

    free_ports = [port for port in range(start_port, start_port + max_ports) if not is_port_in_use(port)]
    logger.warning(f"Port {start_port} is occupied. Suggested alternatives: {free_ports}")
    return {"status": "occupied", "occupied": True, "port": start_port, "free_ports": free_ports}


def health_snapshot(
    check_env: bool = True,
    check_docker: bool = True,
    check_ports: bool = True,
    live_llm: bool = False,
) -> dict:
    payload: dict[str, object] = {"status": "ok", "quota_safe": not live_llm}
    if check_env:
        payload["env"] = env_check(live_llm=live_llm)
    if check_docker:
        payload["docker"] = check_docker_status()
    if check_ports:
        payload["ports"] = check_and_list_free_ports()

    child_statuses = [item.get("status") for key, item in payload.items() if isinstance(item, dict) and key in {"env", "docker", "ports"}]
    if any(status not in {"ok", "occupied"} for status in child_statuses):
        payload["status"] = "warning"
    return payload


def health_check(
    check_env: bool = True,
    check_docker: bool = True,
    check_ports: bool = True,
    live_llm: bool = False,
):
    """
    Default mode is offline-safe and does not consume LLM quota.
    Set live_llm=True only when you explicitly want a minimal real model probe.
    """
    result = health_snapshot(check_env=check_env, check_docker=check_docker, check_ports=check_ports, live_llm=live_llm)
    logger.info(f"Health check summary: {result['status']}")
    return result


if __name__ == "__main__":
    fire.Fire(
        {
            "health_check": health_check,
            "config_check": config_check,
            "live_llm_check": live_llm_check,
        }
    )
