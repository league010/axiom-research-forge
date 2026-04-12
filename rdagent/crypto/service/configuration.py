from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rdagent.crypto.contracts import utc_now_iso


ENV_PATH = Path.cwd() / ".env"
SECRET_RE = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD)", re.IGNORECASE)


@dataclass(frozen=True)
class ConfigField:
    key: str
    group: str
    label: str
    description: str
    field_type: str = "text"
    secret: bool = False
    required: bool = False
    default: str = ""
    rows: int = 5

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "group": self.group,
            "label": self.label,
            "description": self.description,
            "field_type": self.field_type,
            "secret": self.secret,
            "required": self.required,
            "default": self.default,
            "rows": self.rows,
        }


CONFIG_FIELDS: tuple[ConfigField, ...] = (
    ConfigField("BACKEND", "llm", "Backend", "LLM backend class.", default="rdagent.oai.backend.LiteLLMAPIBackend"),
    ConfigField("CHAT_MODEL", "llm", "Chat model", "Chat model identifier."),
    ConfigField("DEFAULT_CHAT_MODEL", "llm", "Default chat model", "Reserved default chat route model. Falls back to CHAT_MODEL when empty."),
    ConfigField("RESEARCH_FACTOR_MODEL", "llm", "Research factor model", "Reserved model for factor research and loop generation."),
    ConfigField("MODEL_LAB_MODEL", "llm", "Model lab model", "Reserved model for model-lab specific generation and diagnostics."),
    ConfigField("PAPER_EXTRACTION_MODEL", "llm", "Paper extraction model", "Reserved model for paper parsing and proposal extraction."),
    ConfigField("IDEA_STUDIO_MODEL", "llm", "Idea studio model", "Reserved model for idea-to-candidate generation."),
    ConfigField("ANALYSIS_REVIEW_MODEL", "llm", "Analysis review model", "Reserved model for memos, comparison, and review assistance."),
    ConfigField("FALLBACK_CHAT_MODEL", "llm", "Fallback chat model", "Reserved fallback model when the primary chat model is unavailable."),
    ConfigField(
        "CHAT_MODEL_MAP_JSON",
        "llm",
        "Advanced routing JSON",
        "Reserved JSON string for future per-module model routing.",
        field_type="textarea_json",
        default="{}",
        rows=8,
    ),
    ConfigField("EMBEDDING_MODEL", "llm", "Embedding model", "Embedding model identifier."),
    ConfigField("EMBEDDING_OPENAI_BASE_URL", "llm", "Embedding OpenAI-compatible base", "OpenAI-compatible embedding endpoint base."),
    ConfigField("EMBEDDING_OPENAI_API_KEY", "llm", "Embedding OpenAI-compatible key", "OpenAI-compatible embedding key.", secret=True),
    ConfigField("OPENAI_API_BASE", "llm", "OpenAI API base", "OpenAI-compatible chat endpoint."),
    ConfigField("OPENAI_API_KEY", "llm", "OpenAI API key", "OpenAI-compatible chat key.", secret=True),
    ConfigField("DEEPSEEK_API_KEY", "llm", "DeepSeek API key", "DeepSeek chat key.", secret=True),
    ConfigField("LITELLM_PROXY_API_BASE", "llm", "LiteLLM proxy base", "Embedding/proxy endpoint."),
    ConfigField("LITELLM_PROXY_API_KEY", "llm", "LiteLLM proxy key", "Embedding/proxy API key.", secret=True),
    ConfigField("BINANCE_API_KEY", "exchange", "Binance live API key", "Live Binance API key.", secret=True),
    ConfigField("BINANCE_API_SECRET", "exchange", "Binance live API secret", "Live Binance API secret.", secret=True),
    ConfigField("BINANCE_TESTNET_API_KEY", "exchange", "Binance futures demo API key", "Binance futures demo/testnet API key.", secret=True),
    ConfigField("BINANCE_TESTNET_API_SECRET", "exchange", "Binance futures demo API secret", "Binance futures demo/testnet API secret.", secret=True),
    ConfigField("BINANCE_SPOT_DEMO_API_KEY", "exchange", "Binance Spot Demo API key", "Spot Demo Mode API key.", secret=True),
    ConfigField("BINANCE_SPOT_DEMO_API_SECRET", "exchange", "Binance Spot Demo API secret", "Spot Demo Mode API secret.", secret=True),
    ConfigField("BINANCE_SPOT_TESTNET_API_KEY", "exchange", "Binance Spot Test Network API key", "Spot Test Network API key.", secret=True),
    ConfigField("BINANCE_SPOT_TESTNET_API_SECRET", "exchange", "Binance Spot Test Network API secret", "Spot Test Network API secret.", secret=True),
    ConfigField("CRYPTO_BINANCE_REST_BASE", "exchange", "USDT-M REST base", "Binance futures REST base.", default="https://fapi.binance.com"),
    ConfigField("CRYPTO_BINANCE_SPOT_DEMO_REST_BASE", "exchange", "Spot Demo REST base", "Binance Spot Demo Mode REST base.", default="https://demo-api.binance.com/api"),
    ConfigField("CRYPTO_BINANCE_SPOT_TESTNET_REST_BASE", "exchange", "Spot Test Network REST base", "Binance Spot Test Network REST base.", default="https://testnet.binance.vision/api"),
    ConfigField("CRYPTO_BINANCE_WS_BASE", "exchange", "USDT-M WS base", "Binance futures websocket base.", default="wss://fstream.binance.com/ws"),
    ConfigField("CRYPTO_BINANCE_TESTNET_REST_BASE", "exchange", "Futures demo REST base", "Binance futures demo/testnet REST base.", default="https://demo-fapi.binance.com"),
    ConfigField("CRYPTO_METADATA_BACKEND", "infra", "Metadata backend", "file, postgres, or auto.", default="file"),
    ConfigField("CRYPTO_POSTGRES_URL", "infra", "Postgres URL", "SQLAlchemy URL for Postgres metadata.", default="postgresql+psycopg://rdagent:rdagent@localhost:5432/rdagent_crypto"),
    ConfigField("CRYPTO_REDIS_URL", "infra", "Redis URL", "Redis URL for queue and worker heartbeat.", default="redis://localhost:6379/0"),
    ConfigField("CRYPTO_WORKSPACE_DATA_DIR", "infra", "Workspace data dir", "Workspace data/artifact root.", default="./data"),
    ConfigField("CRYPTO_API_HOST", "infra", "API host", "Crypto API bind host.", default="0.0.0.0"),
    ConfigField("CRYPTO_API_PORT", "infra", "API port", "Crypto API port.", default="18081"),
    ConfigField("CRYPTO_LIVE_TRADING_ENABLED", "safety", "Live trading enabled", "Feature flag for live trading.", default="false"),
    ConfigField("CRYPTO_RESEARCH_WITH_KNOWLEDGE", "safety", "Research with knowledge", "Allow knowledge/LLM-assisted research.", default="false"),
    ConfigField("MAX_LLM_CALLS", "safety", "Max LLM calls", "Global maximum LLM calls.", default="0"),
    ConfigField("BUDGET_MODE", "safety", "Budget mode", "Budget mode hint.", default="strict"),
    ConfigField("OFFLINE_SAFE", "safety", "Offline safe", "Default offline-safe mode.", default="true"),
)


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def redact_secret(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


def parse_env(path: Path = ENV_PATH) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw = stripped.split("=", 1)
        values[key.strip()] = _strip_quotes(raw)
    return values


def config_schema() -> dict[str, Any]:
    groups = []
    for group in ["llm", "exchange", "infra", "safety"]:
        groups.append({"group": group, "fields": [field.to_dict() for field in CONFIG_FIELDS if field.group == group]})
    return {"groups": groups, "env_path": str(ENV_PATH)}


def read_config(path: Path = ENV_PATH) -> dict[str, Any]:
    file_values = parse_env(path)
    values = {}
    for field in CONFIG_FIELDS:
        raw = file_values.get(field.key, os.environ.get(field.key, field.default))
        values[field.key] = {
            "value": redact_secret(raw) if field.secret else raw,
            "present": bool(raw),
            "secret": field.secret,
            "source": "file" if field.key in file_values else "environment" if field.key in os.environ else "default",
        }
    return {"env_path": str(path), "values": values, "updated_at": utc_now_iso()}


def validate_config_values(values: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    merged = {**parse_env(), **{key: str(value) for key, value in values.items() if value not in (None, "")}}
    for field in CONFIG_FIELDS:
        value = merged.get(field.key, field.default)
        if field.required and not value:
            errors.append(f"{field.key} is required.")
    backend = merged.get("CRYPTO_METADATA_BACKEND", "file")
    if backend not in {"file", "postgres", "auto"}:
        errors.append("CRYPTO_METADATA_BACKEND must be file, postgres, or auto.")
    if str(merged.get("CRYPTO_LIVE_TRADING_ENABLED", "false")).lower() in {"true", "1", "yes"}:
        warnings.append("Live trading is enabled; approval, risk and kill-switch gates remain mandatory.")
    return {"valid": not errors, "errors": errors, "warnings": warnings, "suggestions": []}


def write_config(values: dict[str, Any], path: Path = ENV_PATH) -> dict[str, Any]:
    validation = validate_config_values(values)
    if not validation["valid"]:
        return {**validation, "written": False}
    old_values = parse_env(path)
    new_values = dict(old_values)
    known = {field.key: field for field in CONFIG_FIELDS}
    for key, value in values.items():
        if key not in known:
            continue
        if known[key].secret and value in (None, ""):
            continue
        new_values[key] = str(value)
    if path.exists():
        backup = path.with_name(f"{path.name}.bak.{utc_now_iso().replace(':', '').replace('.', '')}")
        backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    lines = []
    existing_lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    written_keys: set[str] = set()
    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            lines.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in new_values:
            lines.append(f"{key}={_quote(new_values[key])}")
            written_keys.add(key)
        else:
            lines.append(line)
    for key in new_values:
        if key not in written_keys:
            lines.append(f"{key}={_quote(new_values[key])}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"valid": True, "written": True, "env_path": str(path), "config": read_config(path)}
