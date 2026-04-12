from __future__ import annotations

from typing import Any, Callable

from rdagent.crypto.contracts import utc_now_iso


class RunOrchestrator:
    def __init__(self, repo, task_state, event_log, artifact_registry) -> None:
        self.repo = repo
        self.task_state = task_state
        self.event_log = event_log
        self.artifact_registry = artifact_registry

    @staticmethod
    def _is_rate_limited(exc: Exception) -> bool:
        text = repr(exc).lower()
        return any(
            marker in text
            for marker in (
                "ratelimit",
                "rate limit",
                "quota exceeded",
                "hour allocated quota exceeded",
                "too many requests",
            )
        )

    def queue_task(
        self,
        *,
        task_type: str,
        payload: dict[str, Any],
        owner_type: str | None,
        owner_id: str | None,
        trace_id: str | None,
        fallback_execute: Callable[[str], dict[str, Any]],
    ) -> dict[str, Any]:
        task = self.task_state.create_task(
            task_type=task_type,
            payload=payload,
            owner_type=owner_type,
            owner_id=owner_id,
            trace_id=trace_id,
        )
        self.event_log.emit(
            entity_type="task",
            entity_id=task["task_id"],
            event_type="task.queued",
            payload={"task_type": task_type, "owner_type": owner_type, "owner_id": owner_id},
            trace_id=trace_id,
        )
        if owner_type and owner_id:
            self.event_log.emit(
                entity_type=owner_type,
                entity_id=owner_id,
                event_type="run.task_queued",
                payload={"task_id": task["task_id"], "task_type": task_type},
                trace_id=trace_id,
            )

        if self.task_state.enqueue_task(task["task_id"]):
            return task
        return fallback_execute(task["task_id"])

    def execute_task(
        self,
        task: dict[str, Any],
        *,
        execute_fn: Callable[[dict[str, Any]], dict[str, Any]],
        on_owner_status: Callable[[str, dict[str, Any], str, str | None], None],
        worker_id: str | None = None,
    ) -> dict[str, Any]:
        if task["status"] == "completed":
            return task
        task = self.task_state.mark_running(task["task_id"], worker_id=worker_id)
        self.event_log.emit(
            entity_type="task",
            entity_id=task["task_id"],
            event_type="task.running",
            payload={"worker_id": worker_id},
            trace_id=task.get("trace_id"),
        )
        owner_type = task.get("owner_type")
        owner_id = task.get("owner_id")
        if owner_type and owner_id:
            self.event_log.emit(
                entity_type=owner_type,
                entity_id=owner_id,
                event_type="run.running",
                payload={"task_id": task["task_id"]},
                trace_id=task.get("trace_id"),
            )

        try:
            result = execute_fn(task["payload"])
        except Exception as exc:
            failed_status = "rate_limited" if self._is_rate_limited(exc) else "failed"
            on_owner_status(task["task_type"], task["payload"], failed_status, repr(exc))
            failed_task = self.task_state.mark_failed(task["task_id"], error=repr(exc), status=failed_status)
            self.event_log.emit(
                entity_type="task",
                entity_id=task["task_id"],
                event_type="task.failed",
                payload={"status": failed_status, "error": repr(exc)},
                trace_id=task.get("trace_id"),
            )
            if owner_type and owner_id:
                self.event_log.emit(
                    entity_type=owner_type,
                    entity_id=owner_id,
                    event_type=f"run.{failed_status}",
                    payload={"task_id": task["task_id"], "error": repr(exc)},
                    trace_id=task.get("trace_id"),
                )
            return failed_task

        completed_task = self.task_state.mark_completed(task["task_id"], result=result)
        self.event_log.emit(
            entity_type="task",
            entity_id=task["task_id"],
            event_type="task.completed",
            payload={"result_status": result.get("status")},
            trace_id=task.get("trace_id"),
        )
        if owner_type and owner_id:
            self.event_log.emit(
                entity_type=owner_type,
                entity_id=owner_id,
                event_type="run.completed",
                payload={"task_id": task["task_id"], "result_status": result.get("status")},
                trace_id=task.get("trace_id"),
            )
            self.artifact_registry.register(
                artifact_type="run_result",
                owner_type=owner_type,
                owner_id=owner_id,
                uri=f"metadata://tasks/{task['task_id']}/result",
                payload=result,
                trace_id=task.get("trace_id"),
                meta={"task_id": task["task_id"], "generated_at": utc_now_iso()},
            )
        return completed_task
