from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


class ResearchSetupService:
    def __init__(self, platform) -> None:
        self.platform = platform
        self.repo = platform.repo

    def create_template(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = {
            "template_id": payload.get("template_id") or uuid4().hex,
            "title": payload.get("title") or "Experiment template",
            "template_type": payload.get("template_type", "research"),
            "payload": payload.get("payload") or {},
            "created_at": payload.get("created_at") or utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        return self.repo.append_record("experiment_templates", record)

    def list_templates(self, template_type: str | None = None) -> list[dict[str, Any]]:
        rows = self.repo.load_records("experiment_templates")
        if template_type:
            rows = [row for row in rows if str(row.get("template_type")) == str(template_type)]
        return sorted(rows, key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)

    def research_preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        dataset_id = payload.get("dataset_id")
        dataset = self.platform.get_dataset(dataset_id) if dataset_id else None
        symbols = (dataset or {}).get("symbols") or payload.get("symbols") or []
        data_types = (dataset or {}).get("data_types") or payload.get("data_types") or []
        loop_n = int(payload.get("loop_n", 1))
        budget_mode = payload.get("budget_mode", "low")
        multiplier = {"low": 8, "balanced": 16, "full": 24}.get(budget_mode, 8)
        return {
            "dataset_id": dataset_id,
            "symbol_count": len(symbols),
            "data_type_count": len(data_types),
            "estimated_artifacts": max(1, loop_n * max(1, len(data_types))),
            "estimated_llm_calls": min(int(payload.get("max_llm_calls", 10**9)), loop_n * multiplier),
            "dependencies": {
                "dataset_exists": dataset is not None,
                "data_quality_reports": bool(self.platform.list_data_quality()),
                "materializations": bool(dataset_id and self.platform.list_materializations(dataset_id)),
            },
            "preview_generated_at": utc_now_iso(),
        }
