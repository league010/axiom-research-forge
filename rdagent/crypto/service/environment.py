from __future__ import annotations

import importlib.util
import json
import os
import hmac
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from rdagent.app.utils.health_check import env_check, health_snapshot
from rdagent.app.utils.health_check import test_chat, test_embedding
from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import utc_now_iso
from rdagent.crypto.service.configuration import parse_env
from rdagent.crypto.service.repositories.migrate import main as migrate_main


STATUS_PATH = CRYPTO_SETTINGS.metadata_dir / "environment_status.json"


def _runtime_env() -> dict[str, str]:
    file_env = parse_env()
    runtime_keys = {key: value for key, value in os.environ.items() if key.isupper()}
    return {**file_env, **runtime_keys}


def _running_in_container() -> bool:
    if Path("/.dockerenv").exists():
        return True
    try:
        cgroup = Path("/proc/1/cgroup")
        if cgroup.exists():
            text = cgroup.read_text(encoding="utf-8", errors="ignore")
            return any(token in text for token in ("docker", "containerd", "kubepods"))
    except Exception:
        pass
    return False


def _step(name: str, fn, *, required: bool = False) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        payload = fn()
        status = payload.pop("status", "ok")
    except Exception as exc:  # noqa: BLE001
        status = "failed" if required else "blocked"
        payload = {"error": str(exc)}
    return {
        "name": name,
        "status": status,
        "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        **payload,
    }


def _run_command(command: list[str], *, cwd: Path | None = None, timeout: int = 30) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
    )
    return {
        "status": "ok" if result.returncode == 0 else "failed",
        "command": " ".join(command),
        "returncode": result.returncode,
        "stdout": result.stdout[-2000:],
        "stderr": result.stderr[-2000:],
    }


def verify_environment(options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    root = Path.cwd()
    env = _runtime_env()
    steps = [
        _step("python", lambda: {"status": "ok", "version": sys.version, "executable": sys.executable}),
        _step("python_dependencies", _verify_python_dependencies),
        _step("node", _verify_node),
        _step("docker", _verify_docker),
        _step("postgres", lambda: _verify_postgres(env), required=False),
        _step("redis", lambda: _verify_redis(env), required=False),
        _step("backend", lambda: health_snapshot(check_env=True, check_docker=False, check_ports=True, live_llm=False)),
        _step("frontend", lambda: _verify_frontend(root) if options.get("run_frontend_build") else {"status": "skipped", "reason": "run_frontend_build=false"}),
        _step("llm_config", lambda: env_check(live_llm=False)),
        _step("llm_chat_probe", lambda: _verify_llm_chat(env) if options.get("live_llm_probe") else {"status": "skipped", "reason": "live_llm_probe=false"}),
        _step("llm_embedding_probe", lambda: _verify_llm_embedding(env) if options.get("live_embedding_probe") else {"status": "skipped", "reason": "live_embedding_probe=false"}),
        _step("binance_public", lambda: _verify_binance_public(env) if options.get("binance_public_probe") else {"status": "skipped", "reason": "binance_public_probe=false"}),
        _step("binance_spot_demo", lambda: _verify_binance_spot_demo(env) if options.get("binance_spot_demo_probe") else {"status": "skipped", "reason": "binance_spot_demo_probe=false"}),
        _step("binance_spot_testnet", lambda: _verify_binance_spot_testnet(env) if options.get("binance_spot_testnet_probe") else {"status": "skipped", "reason": "binance_spot_testnet_probe=false"}),
        _step("binance_testnet", lambda: _verify_binance_testnet(env) if options.get("binance_testnet_probe") else {"status": "skipped", "reason": "binance_testnet_probe=false"}),
        _step("execution_safety", _verify_execution_safety),
    ]
    overall = "ok" if all(step["status"] in {"ok", "skipped"} for step in steps) else "warning"
    payload = {"status": overall, "steps": steps, "created_at": utc_now_iso()}
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def latest_environment_status() -> dict[str, Any]:
    if not STATUS_PATH.exists():
        return {"status": "missing", "steps": [], "created_at": None}
    return json.loads(STATUS_PATH.read_text(encoding="utf-8"))


def _verify_python_dependencies() -> dict[str, Any]:
    modules = ["fastapi", "sqlalchemy", "pandas", "redis", "requests"]
    missing = [module for module in modules if importlib.util.find_spec(module) is None]
    return {"status": "ok" if not missing else "failed", "missing": missing}


def _verify_node() -> dict[str, Any]:
    if _running_in_container():
        return {"status": "skipped", "reason": "node check is skipped inside container runtime"}
    node_cmd = shutil.which("node")
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd")
    if node_cmd is None or npm_cmd is None:
        return {"status": "blocked", "error": "node or npm command not found"}
    node = _run_command([node_cmd, "--version"])
    npm = _run_command([npm_cmd, "--version"])
    return {"status": "ok" if node["status"] == npm["status"] == "ok" else "failed", "node": node, "npm": npm}


def _verify_frontend(root: Path) -> dict[str, Any]:
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd")
    if npm_cmd is None:
        return {"status": "blocked", "error": "npm command not found"}
    return _run_command([npm_cmd, "run", "build"], cwd=root / "web", timeout=180)


def _verify_docker() -> dict[str, Any]:
    if _running_in_container():
        return {"status": "skipped", "reason": "docker CLI check is skipped inside container runtime"}
    if shutil.which("docker") is None:
        return {
            "status": "blocked",
            "error": "docker command not found",
            "suggestions": ["Install Docker Desktop, enable WSL2 integration if needed, then rerun verification."],
        }
    return _run_command(["docker", "compose", "-f", "docker-compose.dev.yml", "config"], timeout=60)


def _verify_postgres(env: dict[str, str]) -> dict[str, Any]:
    if (env.get("CRYPTO_METADATA_BACKEND") or "file") == "file":
        return {"status": "skipped", "reason": "CRYPTO_METADATA_BACKEND=file"}
    migrate_main(["--url", env.get("CRYPTO_POSTGRES_URL") or CRYPTO_SETTINGS.postgres_url, "--no-backfill"])
    return {"status": "ok"}


def _verify_redis(env: dict[str, str]) -> dict[str, Any]:
    url = env.get("CRYPTO_REDIS_URL") or CRYPTO_SETTINGS.redis_url
    try:
        import redis
    except ImportError:
        return {"status": "blocked", "error": "redis package is not installed"}
    client = redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)
    return {"status": "ok" if client.ping() else "failed", "url": url}


def _verify_binance_public(env: dict[str, str]) -> dict[str, Any]:
    base = (env.get("CRYPTO_BINANCE_REST_BASE") or CRYPTO_SETTINGS.binance_rest_base).rstrip("/")
    response = requests.get(f"{base}/fapi/v1/time", timeout=5)
    return {"status": "ok" if response.ok else "failed", "status_code": response.status_code}


def _verify_binance_testnet(env: dict[str, str]) -> dict[str, Any]:
    api_key = env.get("BINANCE_TESTNET_API_KEY")
    api_secret = env.get("BINANCE_TESTNET_API_SECRET")
    if not api_key or not api_secret:
        return {"status": "blocked", "error": "Missing Binance testnet key/secret"}
    base = (env.get("CRYPTO_BINANCE_TESTNET_REST_BASE") or CRYPTO_SETTINGS.binance_testnet_rest_base).rstrip("/")
    params = {"timestamp": int(time.time() * 1000), "recvWindow": 5000}
    query = urlencode(params)
    params["signature"] = hmac.new(api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    response = requests.get(
        f"{base}/fapi/v2/account",
        params=params,
        headers={"X-MBX-APIKEY": api_key},
        timeout=10,
    )
    if not response.ok:
        try:
            body = response.json()
        except Exception:
            body = {"msg": response.text[:200]}
        return {"status": "failed", "status_code": response.status_code, "error": body.get("msg"), "code": body.get("code")}
    body = response.json()
    positions = body.get("positions") or []
    return {
        "status": "ok",
        "status_code": response.status_code,
        "can_trade": body.get("canTrade"),
        "assets_count": len(body.get("assets") or []),
        "positions_count": len(positions),
    }


def _verify_binance_spot_demo(env: dict[str, str]) -> dict[str, Any]:
    api_key = env.get("BINANCE_SPOT_DEMO_API_KEY")
    api_secret = env.get("BINANCE_SPOT_DEMO_API_SECRET")
    if not api_key or not api_secret:
        return {"status": "blocked", "error": "Missing Binance Spot Demo API key/secret"}
    base = (env.get("CRYPTO_BINANCE_SPOT_DEMO_REST_BASE") or "https://demo-api.binance.com/api").rstrip("/")
    params = {"timestamp": int(time.time() * 1000), "recvWindow": 5000}
    query = urlencode(params)
    params["signature"] = hmac.new(api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    response = requests.get(
        f"{base}/v3/account",
        params=params,
        headers={"X-MBX-APIKEY": api_key},
        timeout=10,
    )
    if not response.ok:
        try:
            body = response.json()
        except Exception:
            body = {"msg": response.text[:200]}
        return {"status": "failed", "status_code": response.status_code, "error": body.get("msg"), "code": body.get("code")}
    body = response.json()
    return {
        "status": "ok",
        "status_code": response.status_code,
        "account_type": body.get("accountType"),
        "can_trade": body.get("canTrade"),
        "balances_count": len(body.get("balances") or []),
    }


def _verify_binance_spot_testnet(env: dict[str, str]) -> dict[str, Any]:
    api_key = env.get("BINANCE_SPOT_TESTNET_API_KEY") or env.get("BINANCE_SPOT_DEMO_API_KEY")
    api_secret = env.get("BINANCE_SPOT_TESTNET_API_SECRET") or env.get("BINANCE_SPOT_DEMO_API_SECRET")
    if not api_key or not api_secret:
        return {"status": "blocked", "error": "Missing Binance Spot Test Network API key/secret"}
    base = (env.get("CRYPTO_BINANCE_SPOT_TESTNET_REST_BASE") or env.get("CRYPTO_BINANCE_SPOT_DEMO_REST_BASE") or "https://testnet.binance.vision/api").rstrip("/")
    params = {"timestamp": int(time.time() * 1000), "recvWindow": 5000}
    query = urlencode(params)
    params["signature"] = hmac.new(api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    response = requests.get(
        f"{base}/v3/account",
        params=params,
        headers={"X-MBX-APIKEY": api_key},
        timeout=10,
    )
    if not response.ok:
        try:
            body = response.json()
        except Exception:
            body = {"msg": response.text[:200]}
        return {"status": "failed", "status_code": response.status_code, "error": body.get("msg"), "code": body.get("code")}
    body = response.json()
    return {
        "status": "ok",
        "status_code": response.status_code,
        "account_type": body.get("accountType"),
        "can_trade": body.get("canTrade"),
        "balances_count": len(body.get("balances") or []),
    }


def _with_env(env: dict[str, str]) -> None:
    for key, value in env.items():
        os.environ[key] = value


def _verify_llm_chat(env: dict[str, str]) -> dict[str, Any]:
    _with_env(env)
    chat_model = env.get("CHAT_MODEL")
    chat_key = env.get("DEEPSEEK_API_KEY") or env.get("OPENAI_API_KEY")
    chat_base = env.get("DEEPSEEK_API_BASE") or env.get("OPENAI_API_BASE")
    if not chat_model or not chat_key:
        return {"status": "blocked", "error": "Missing CHAT_MODEL or chat API key"}
    ok, detail = test_chat(chat_model, chat_key, chat_base)
    return {"status": "ok" if ok else "failed", "detail": detail, "model": chat_model}


def _verify_llm_embedding(env: dict[str, str]) -> dict[str, Any]:
    _with_env(env)
    embedding_model = env.get("EMBEDDING_MODEL")
    embedding_key = env.get("EMBEDDING_OPENAI_API_KEY") or env.get("LITELLM_PROXY_API_KEY") or env.get("OPENAI_API_KEY")
    embedding_base = env.get("EMBEDDING_OPENAI_BASE_URL") or env.get("LITELLM_PROXY_API_BASE") or env.get("OPENAI_API_BASE")
    if not embedding_model or not embedding_key:
        return {"status": "blocked", "error": "Missing EMBEDDING_MODEL or embedding API key"}
    ok, detail = test_embedding(embedding_model, embedding_key, embedding_base)
    return {"status": "ok" if ok else "failed", "detail": detail, "model": embedding_model}


def _verify_execution_safety() -> dict[str, Any]:
    live_enabled = str(_runtime_env().get("CRYPTO_LIVE_TRADING_ENABLED", "false")).lower() in {"1", "true", "yes"}
    return {"status": "ok", "live_enabled": live_enabled, "live_default_safe": not live_enabled}
