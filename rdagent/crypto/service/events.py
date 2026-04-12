from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


class EventLogService:
    """Append-only event log persisted in metadata store."""

    namespace = "event_records"

    def __init__(self, repo) -> None:
        self.repo = repo

    def emit(
        self,
        *,
        entity_type: str,
        entity_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        record = {
            "event_id": uuid4().hex,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "event_type": event_type,
            "payload": payload or {},
            "trace_id": trace_id,
            "occurred_at": utc_now_iso(),
        }
        self.repo.append_record(self.namespace, record)
        return record

    def list_events(self, *, entity_type: str, entity_id: str) -> list[dict[str, Any]]:
        rows = self.repo.load_records(self.namespace)
        filtered = [
            row
            for row in rows
            if str(row.get("entity_type")) == str(entity_type) and str(row.get("entity_id")) == str(entity_id)
        ]
        return sorted(filtered, key=lambda item: item.get("occurred_at") or "")
