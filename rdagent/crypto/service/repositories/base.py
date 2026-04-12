from __future__ import annotations

from dataclasses import dataclass
from typing import Any


LEGACY_NAMESPACE = "crypto_records"

RECORD_ID_KEYS: dict[str, str] = {
    "approvals": "approval_id",
    "artifact_manifests": "artifact_id",
    "backtests": "backtest_id",
    "data_availability": "availability_id",
    "data_quality_reports": "quality_id",
    "coverage_reports": "coverage_id",
    "datasets": "dataset_id",
    "event_records": "event_id",
    "execution_plans": "plan_id",
    "backfill_jobs": "job_id",
    "data_readiness": "readiness_id",
    "markets": "instrument_id",
    "model_runs": "model_run_id",
    "order_events": "event_id",
    "orders": "order_id",
    "paper_jobs": "paper_job_id",
    "positions": "snapshot_id",
    "research_runs": "research_run_id",
    "risk_events": "risk_event_id",
    "strategies": "strategy_id",
    "tasks": "task_id",
    "feature_materializations": "materialization_id",
    "research_memos": "memo_id",
    "review_records": "review_id",
    "comparison_sets": "comparison_id",
    "shortlists": "shortlist_id",
    "research_sessions": "session_id",
    "idea_jobs": "idea_job_id",
    "idea_candidates": "candidate_id",
    "experiment_templates": "template_id",
    "factor_proposals": "proposal_id",
}

EXPLICIT_NAMESPACES: tuple[str, ...] = (
    "datasets",
    "research_runs",
    "model_runs",
    "paper_jobs",
    "backtests",
    "strategies",
    "tasks",
    "execution_plans",
    "approvals",
    "orders",
    "order_events",
    "positions",
    "risk_events",
    "artifact_manifests",
    "event_records",
    "data_readiness",
    "data_quality_reports",
    "backfill_jobs",
    "feature_materializations",
    "research_memos",
    "review_records",
    "comparison_sets",
    "shortlists",
    "research_sessions",
    "idea_jobs",
    "idea_candidates",
    "experiment_templates",
    "factor_proposals",
)


@dataclass(frozen=True)
class NamespaceSpec:
    namespace: str
    record_id_key: str


def split_namespace_list(value: str | None) -> tuple[str, ...]:
    if not value:
        return EXPLICIT_NAMESPACES
    items = [item.strip() for item in value.split(",")]
    return tuple(item for item in items if item)


def infer_record_id(namespace: str, record: dict[str, Any]) -> str:
    preferred_key = RECORD_ID_KEYS.get(namespace)
    if preferred_key is not None and record.get(preferred_key) is not None:
        return str(record[preferred_key])
    for key, value in record.items():
        if key.endswith("_id") and value is not None:
            return str(value)
    raise KeyError(f"Unable to infer record id for namespace={namespace!r}")
