from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


class TaskStateManager:
    def __init__(self, repo, state_store, queue_name: str) -> None:
        self.repo = repo
        self.state_store = state_store
        self.queue_name = queue_name

    def create_task(
        self,
        *,
        task_type: str,
        payload: dict[str, Any],
        owner_type: str | None,
        owner_id: str | None,
        trace_id: str | None,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        task = {
            "task_id": uuid4().hex,
            "task_type": task_type,
            "owner_type": owner_type,
            "owner_id": owner_id,
            "status": "queued",
            "attempt": 0,
            "max_attempts": max(1, int(max_attempts)),
            "worker_id": None,
            "checkpoint": None,
            "last_heartbeat_at": None,
            "next_retry_at": None,
            "result_summary": None,
            "trace_id": trace_id,
            "payload": payload,
            "result": None,
            "error": None,
            "created_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        self.repo.append_record("tasks", task)
        return task

    def enqueue_task(self, task_id: str) -> bool:
        return bool(self.state_store.enqueue_task(self.queue_name, task_id))

    def mark_running(self, task_id: str, worker_id: str | None = None) -> dict[str, Any]:
        patch = {
            "status": "running",
            "worker_id": worker_id,
            "attempt": int(self.get_task(task_id).get("attempt", 0)) + 1,
            "last_heartbeat_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        return self.repo.update_record("tasks", "task_id", task_id, patch)

    def mark_checkpoint(self, task_id: str, checkpoint: dict[str, Any]) -> dict[str, Any]:
        return self.repo.update_record(
            "tasks",
            "task_id",
            task_id,
            {
                "status": "checkpointed",
                "checkpoint": checkpoint,
                "last_heartbeat_at": utc_now_iso(),
                "updated_at": utc_now_iso(),
            },
        )

    def mark_completed(self, task_id: str, result: dict[str, Any]) -> dict[str, Any]:
        return self.repo.update_record(
            "tasks",
            "task_id",
            task_id,
            {
                "status": "completed",
                "result": result,
                "result_summary": str(result.get("status") or "completed"),
                "updated_at": utc_now_iso(),
            },
        )

    def mark_failed(self, task_id: str, *, error: str, status: str = "failed") -> dict[str, Any]:
        return self.repo.update_record(
            "tasks",
            "task_id",
            task_id,
            {
                "status": status,
                "error": error,
                "updated_at": utc_now_iso(),
            },
        )

    def get_task(self, task_id: str) -> dict[str, Any]:
        return self.repo.get_record("tasks", "task_id", task_id)
