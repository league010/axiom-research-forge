from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


def freeze_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    metadata = dict(snapshot.get("metadata") or {})
    metadata.update({"frozen": True, "frozen_at": metadata.get("frozen_at") or utc_now_iso()})
    return {**snapshot, "status": "frozen", "metadata": metadata}


def assert_snapshot_mutable(snapshot: dict[str, Any]) -> None:
    if snapshot.get("status") == "frozen" or (snapshot.get("metadata") or {}).get("frozen"):
        raise ValueError("Dataset snapshot is frozen; derive a new version instead of mutating it.")


def derive_snapshot_version(snapshot: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    base = deepcopy(snapshot)
    metadata = dict(base.get("metadata") or {})
    parent_id = base.get("dataset_id")
    metadata.update({"parent_dataset_id": parent_id, "derived_at": utc_now_iso(), "frozen": False})
    derived = {**base, **patch}
    derived["dataset_id"] = patch.get("dataset_id") or uuid4().hex
    derived["metadata"] = {**metadata, **(patch.get("metadata") or {})}
    derived["status"] = patch.get("status") or "ready"
    derived["created_at"] = utc_now_iso()
    return derived


def materialization_record(
    *,
    snapshot_id: str,
    materialization_type: str,
    uri: str,
    columns: list[str],
    artifact_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "materialization_id": uuid4().hex,
        "snapshot_id": snapshot_id,
        "materialization_type": materialization_type,
        "uri": uri,
        "columns": columns,
        "artifact_id": artifact_id,
        "created_at": utc_now_iso(),
        "metadata": metadata or {},
    }
