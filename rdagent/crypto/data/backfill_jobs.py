from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

import pandas as pd

from rdagent.crypto.contracts import utc_now_iso


@dataclass
class BackfillChunk:
    chunk_id: str
    symbol: str
    data_type: str
    start: str | None
    end: str | None
    status: str = "queued"
    attempt: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def split_backfill_chunks(
    *,
    symbols: list[str],
    data_types: list[str],
    start: str | None,
    end: str | None,
    chunk_days: int = 7,
) -> list[dict[str, Any]]:
    if not start or not end:
        return [
            BackfillChunk(uuid4().hex, symbol, data_type, start, end).to_dict()
            for symbol in symbols
            for data_type in data_types
        ]
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    chunks: list[dict[str, Any]] = []
    current = start_ts
    while current < end_ts:
        chunk_end = min(current + pd.Timedelta(days=max(1, int(chunk_days))), end_ts)
        for symbol in symbols:
            for data_type in data_types:
                chunks.append(BackfillChunk(uuid4().hex, symbol, data_type, current.isoformat(), chunk_end.isoformat()).to_dict())
        current = chunk_end
    return chunks


def create_backfill_job(payload: dict[str, Any], *, job_id: str | None = None) -> dict[str, Any]:
    chunks = split_backfill_chunks(
        symbols=list(payload.get("symbols") or []),
        data_types=list(payload.get("data_types") or ["bars"]),
        start=payload.get("start"),
        end=payload.get("end"),
        chunk_days=int(payload.get("chunk_days", 7)),
    )
    return {
        "job_id": job_id or uuid4().hex,
        "status": "queued",
        "payload": payload,
        "chunks": chunks,
        "progress": progress_summary(chunks),
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
    }


def mark_chunk(job: dict[str, Any], chunk_id: str, status: str, *, error: str | None = None) -> dict[str, Any]:
    chunks = []
    for chunk in job.get("chunks") or []:
        updated = dict(chunk)
        if updated.get("chunk_id") == chunk_id:
            updated["status"] = status
            updated["attempt"] = int(updated.get("attempt") or 0) + 1
            updated["error"] = error
        chunks.append(updated)
    updated_job = {**job, "chunks": chunks, "progress": progress_summary(chunks), "updated_at": utc_now_iso()}
    if updated_job["progress"]["failed"]:
        updated_job["status"] = "failed"
    elif updated_job["progress"]["completed"] == updated_job["progress"]["total"]:
        updated_job["status"] = "completed"
    else:
        updated_job["status"] = "running"
    return updated_job


def progress_summary(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(chunks)
    completed = sum(1 for chunk in chunks if chunk.get("status") in {"completed", "validated"})
    failed = sum(1 for chunk in chunks if chunk.get("status") == "failed")
    return {
        "total": total,
        "completed": completed,
        "failed": failed,
        "pct": round(completed / total, 6) if total else 1.0,
    }
