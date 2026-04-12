from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import ComparisonSet, ResearchMemo, ResearchSession, ReviewRecord, utc_now_iso


class CollaborationService:
    def __init__(self, repo) -> None:
        self.repo = repo

    def create_memo(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        record = ResearchMemo(
            memo_id=payload.get("memo_id") or uuid4().hex,
            owner_type=payload["owner_type"],
            owner_id=payload["owner_id"],
            title=payload.get("title") or "Research memo",
            summary=payload.get("summary", ""),
            body_markdown=payload.get("body_markdown", ""),
            author=payload.get("author"),
            review_state=payload.get("review_state", "draft"),
            attachments=payload.get("attachments") or [],
            created_at=payload.get("created_at") or now,
            updated_at=now,
            metadata=payload.get("metadata") or {},
        ).to_dict()
        return self.repo.append_record("research_memos", record)

    def get_memo(self, memo_id: str) -> dict[str, Any]:
        return self.repo.get_record("research_memos", "memo_id", memo_id)

    def list_memos(self, owner_type: str | None = None, owner_id: str | None = None) -> list[dict[str, Any]]:
        rows = self.repo.load_records("research_memos")
        if owner_type:
            rows = [row for row in rows if str(row.get("owner_type")) == str(owner_type)]
        if owner_id:
            rows = [row for row in rows if str(row.get("owner_id")) == str(owner_id)]
        return sorted(rows, key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)

    def create_review(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = ReviewRecord(
            review_id=payload.get("review_id") or uuid4().hex,
            target_type=payload["target_type"],
            target_id=payload["target_id"],
            reviewer=payload.get("reviewer"),
            review_state=payload.get("review_state", "pending"),
            comment=payload.get("comment", ""),
            created_at=payload.get("created_at") or utc_now_iso(),
            metadata=payload.get("metadata") or {},
        ).to_dict()
        return self.repo.append_record("review_records", record)

    def list_reviews(self, target_type: str | None = None, target_id: str | None = None) -> list[dict[str, Any]]:
        rows = self.repo.load_records("review_records")
        if target_type:
            rows = [row for row in rows if str(row.get("target_type")) == str(target_type)]
        if target_id:
            rows = [row for row in rows if str(row.get("target_id")) == str(target_id)]
        return sorted(rows, key=lambda item: item.get("created_at") or "", reverse=True)

    def create_comparison(self, payload: dict[str, Any]) -> dict[str, Any]:
        members = payload.get("members") or []
        metrics = {"member_count": len(members), "member_ids": [item.get("id") or item.get("owner_id") for item in members]}
        record = ComparisonSet(
            comparison_id=payload.get("comparison_id") or uuid4().hex,
            comparison_type=payload.get("comparison_type", "generic"),
            members=members,
            owner=payload.get("owner"),
            metrics={**metrics, **(payload.get("metrics") or {})},
            created_at=payload.get("created_at") or utc_now_iso(),
            metadata=payload.get("metadata") or {},
        ).to_dict()
        for key in ("resolved_members", "aligned_metrics", "differences", "winner_by_metric", "warnings", "baseline_id"):
            if key in payload:
                record[key] = payload[key]
        return self.repo.append_record("comparison_sets", record)

    def get_comparison(self, comparison_id: str) -> dict[str, Any]:
        return self.repo.get_record("comparison_sets", "comparison_id", comparison_id)

    def list_comparisons(self, comparison_type: str | None = None) -> list[dict[str, Any]]:
        rows = self.repo.load_records("comparison_sets")
        if comparison_type:
            rows = [row for row in rows if str(row.get("comparison_type")) == str(comparison_type)]
        return sorted(rows, key=lambda item: item.get("created_at") or "", reverse=True)

    def create_shortlist(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = {
            "shortlist_id": payload.get("shortlist_id") or uuid4().hex,
            "target_type": payload["target_type"],
            "target_id": payload["target_id"],
            "status": payload.get("status", "shortlisted"),
            "reason": payload.get("reason", ""),
            "created_at": payload.get("created_at") or utc_now_iso(),
            "metadata": payload.get("metadata") or {},
        }
        return self.repo.append_record("shortlists", record)

    def create_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        record = ResearchSession(
            session_id=payload.get("session_id") or uuid4().hex,
            title=payload.get("title") or "Research session",
            snapshot_ids=payload.get("snapshot_ids") or [],
            run_ids=payload.get("run_ids") or [],
            model_ids=payload.get("model_ids") or [],
            factor_ids=payload.get("factor_ids") or [],
            memo_ids=payload.get("memo_ids") or [],
            status=payload.get("status", "active"),
            created_at=payload.get("created_at") or now,
            updated_at=now,
            metadata=payload.get("metadata") or {},
        ).to_dict()
        return self.repo.append_record("research_sessions", record)

    def get_session(self, session_id: str) -> dict[str, Any]:
        return self.repo.get_record("research_sessions", "session_id", session_id)
