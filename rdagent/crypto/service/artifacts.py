from __future__ import annotations

import json
from hashlib import sha256
from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


class ArtifactRegistry:
    """Stores run artifacts and report metadata in the metadata store."""

    namespace = "artifact_manifests"

    def __init__(self, repo) -> None:
        self.repo = repo

    @staticmethod
    def _checksum(payload: Any) -> str | None:
        if payload is None:
            return None
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return sha256(serialized.encode("utf-8")).hexdigest()

    def register(
        self,
        *,
        artifact_type: str,
        owner_type: str,
        owner_id: str,
        uri: str,
        fmt: str = "json",
        payload: Any = None,
        trace_id: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        record = {
            "artifact_id": uuid4().hex,
            "artifact_type": artifact_type,
            "owner_type": owner_type,
            "owner_id": owner_id,
            "uri": uri,
            "format": fmt,
            "checksum": self._checksum(payload),
            "trace_id": trace_id,
            "meta": meta or {},
            "created_at": utc_now_iso(),
        }
        self.repo.append_record(self.namespace, record)
        return record

    def list_artifacts(self, *, owner_type: str, owner_id: str) -> list[dict[str, Any]]:
        rows = self.repo.load_records(self.namespace)
        filtered = [
            row
            for row in rows
            if str(row.get("owner_type")) == str(owner_type) and str(row.get("owner_id")) == str(owner_id)
        ]
        return sorted(filtered, key=lambda item: item.get("created_at") or "", reverse=True)

    def list_reports(self, *, owner_type: str, owner_id: str) -> list[dict[str, Any]]:
        return [
            row
            for row in self.list_artifacts(owner_type=owner_type, owner_id=owner_id)
            if "report" in str(row.get("artifact_type") or "").lower()
        ]
