from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from rdagent.crypto.config import CRYPTO_SETTINGS


RunKind = Literal["research_run", "model_run", "paper_job"]


def _canonical_payload(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def stable_digest(payload: Any) -> str:
    return hashlib.sha256(_canonical_payload(payload).encode("utf-8")).hexdigest()


def bounded_float(seed: str, *, lower: float, upper: float, precision: int = 4) -> float:
    if upper < lower:
        lower, upper = upper, lower
    digest = stable_digest(seed)
    scale = int(digest[:16], 16) / float(16**16 - 1)
    value = lower + (upper - lower) * scale
    return round(value, precision)


def _resolve_run_id(payload: dict[str, Any], kind: RunKind) -> str:
    key_map = {
        "research_run": "research_run_id",
        "model_run": "model_run_id",
        "paper_job": "paper_job_id",
    }
    key = key_map[kind]
    return str(payload.get(key) or payload.get("run_id") or payload.get("id") or stable_digest({kind: payload})[:32])


def _namespace_for_kind(kind: RunKind) -> str:
    return {
        "research_run": "research_runs",
        "model_run": "model_runs",
        "paper_job": "paper_jobs",
    }[kind]


def _default_command(kind: RunKind, payload: dict[str, Any]) -> str:
    loop_n = int(payload.get("loop_n") or 0)
    if kind == "research_run":
        return f"python -m rdagent.app.cli crypto_factor --loop-n {loop_n}"
    if kind == "model_run":
        return f"python -m rdagent.app.cli crypto_quant --loop-n {loop_n}"
    return "python -m rdagent.app.cli crypto_paper"


def _coerce_checkpoint(checkpoint: dict[str, Any] | None, checkpoint_path: str | Path | None, artifact_root: Path, kind: RunKind, run_id: str) -> tuple[dict[str, Any], Path]:
    normalized_path = Path(checkpoint_path) if checkpoint_path else artifact_root / _namespace_for_kind(kind) / run_id / "checkpoint.json"
    if not normalized_path.is_absolute():
        normalized_path = artifact_root / normalized_path
    normalized_checkpoint = dict(checkpoint or {})
    normalized_checkpoint.setdefault("checkpoint_path", str(normalized_path))
    return normalized_checkpoint, normalized_path


def _source_uri_from_payload(payload: dict[str, Any]) -> str | None:
    for key in ("report_url", "report_file_path", "source", "uri"):
        value = payload.get(key)
        if value:
            return str(value)
    return None


@dataclass(slots=True)
class RunContext:
    kind: RunKind
    run_id: str
    trace_id: str
    offline_safe: bool
    budget_mode: str
    max_llm_calls: int | None
    artifact_root: Path
    checkpoint: dict[str, Any] = field(default_factory=dict)
    checkpoint_path: Path | None = None
    dataset_snapshot: dict[str, Any] | None = None
    run_payload: dict[str, Any] = field(default_factory=dict)
    command: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    source_uri: str | None = None

    @property
    def namespace(self) -> str:
        return _namespace_for_kind(self.kind)

    @property
    def run_dir(self) -> Path:
        return self.artifact_root / self.namespace / self.run_id

    @property
    def checkpoint_file(self) -> Path:
        if self.checkpoint_path is not None:
            return self.checkpoint_path
        return self.run_dir / "checkpoint.json"

    @property
    def command_hint(self) -> str:
        return self.command or _default_command(self.kind, self.run_payload)

    def artifact_uri(self, suffix: str) -> str:
        return f"metadata://{self.namespace}/{self.run_id}/{suffix.lstrip('/')}"

    def checkpoint_marker(self) -> dict[str, Any]:
        payload = {
            "kind": self.kind,
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "offline_safe": self.offline_safe,
            "budget_mode": self.budget_mode,
            "max_llm_calls": self.max_llm_calls,
            "command": self.command_hint,
            "checkpoint_path": str(self.checkpoint_file),
            "artifact_root": str(self.artifact_root),
            "resume_from": self.checkpoint or None,
            "dataset_snapshot": self.dataset_snapshot,
            "metadata": self.metadata,
        }
        return {key: value for key, value in payload.items() if value is not None}

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "offline_safe": self.offline_safe,
            "budget_mode": self.budget_mode,
            "max_llm_calls": self.max_llm_calls,
            "artifact_root": str(self.artifact_root),
            "checkpoint": self.checkpoint,
            "checkpoint_path": str(self.checkpoint_file),
            "dataset_snapshot": self.dataset_snapshot,
            "run_payload": self.run_payload,
            "command": self.command_hint,
            "metadata": self.metadata,
            "source_uri": self.source_uri,
        }

    def step_result(self, *, name: str, status: str, summary: str, details: dict[str, Any] | None = None, artifacts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return {
            "name": name,
            "status": status,
            "summary": summary,
            "details": details or {},
            "artifacts": artifacts or [],
        }

    def checkpoint_result(
        self,
        *,
        last_completed_step: str,
        stdout: str,
        stderr: str,
        result: dict[str, Any],
        artifact_refs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        checkpoint = {
            "version": 1,
            "kind": self.kind,
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "last_completed_step": last_completed_step,
            "stdout_digest": stable_digest(stdout),
            "stderr_digest": stable_digest(stderr),
            "result_digest": stable_digest(result),
            "artifact_refs": artifact_refs,
            "context": self.checkpoint_marker(),
        }
        return checkpoint

    def to_runtime_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["artifact_root"] = str(self.artifact_root)
        payload["checkpoint_path"] = str(self.checkpoint_file)
        payload["command"] = self.command_hint
        return payload


def build_run_context(
    payload: dict[str, Any],
    *,
    kind: RunKind,
    dataset_snapshot: dict[str, Any] | None = None,
    artifact_root: str | Path | None = None,
    trace_id: str | None = None,
    checkpoint: dict[str, Any] | None = None,
    checkpoint_path: str | Path | None = None,
    offline_safe: bool | None = None,
    budget_mode: str | None = None,
) -> RunContext:
    run_id = _resolve_run_id(payload, kind)
    artifact_root_path = Path(artifact_root) if artifact_root is not None else CRYPTO_SETTINGS.artifacts_data_dir
    if not artifact_root_path.is_absolute():
        artifact_root_path = Path.cwd() / artifact_root_path
    artifact_root_path.mkdir(parents=True, exist_ok=True)
    normalized_checkpoint, resolved_checkpoint_path = _coerce_checkpoint(checkpoint, checkpoint_path, artifact_root_path, kind, run_id)
    resolved_trace_id = str(trace_id or payload.get("trace_id") or stable_digest({kind: run_id})[:24])
    resolved_budget_mode = str(budget_mode or payload.get("budget_mode") or "low")
    resolved_offline_safe = bool(offline_safe if offline_safe is not None else payload.get("run_mode") != "real_llm_run")
    metadata = dict(payload.get("metadata") or {})
    source_uri = _source_uri_from_payload(payload)
    command = metadata.get("command") or payload.get("command")
    return RunContext(
        kind=kind,
        run_id=run_id,
        trace_id=resolved_trace_id,
        offline_safe=resolved_offline_safe,
        budget_mode=resolved_budget_mode,
        max_llm_calls=payload.get("max_llm_calls"),
        artifact_root=artifact_root_path,
        checkpoint=normalized_checkpoint,
        checkpoint_path=resolved_checkpoint_path,
        dataset_snapshot=dataset_snapshot or payload.get("dataset_snapshot"),
        run_payload=dict(payload),
        command=str(command) if command else None,
        metadata=metadata,
        source_uri=source_uri,
    )

