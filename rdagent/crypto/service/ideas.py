from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import IdeaCandidate, IdeaResearchJob, SignalSpec, utc_now_iso


class IdeaResearchService:
    def __init__(self, platform) -> None:
        self.platform = platform
        self.repo = platform.repo

    def create_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        job = IdeaResearchJob(
            idea_job_id=payload.get("idea_job_id") or uuid4().hex,
            idea_text=payload["idea_text"],
            target_type=payload.get("target_type", "factor"),
            dataset_id=payload.get("dataset_id"),
            objective=payload.get("objective", "rank_ic"),
            loop_n=int(payload.get("loop_n", 3)),
            execution_mode=payload.get("execution_mode", "offline"),
            step_n=payload.get("step_n"),
            all_duration=payload.get("all_duration"),
            base_features_path=payload.get("base_features_path"),
            status="draft",
            created_at=payload.get("created_at") or now,
            updated_at=now,
            metadata=payload.get("metadata") or {},
        ).to_dict()
        return self.repo.append_record("idea_jobs", job)

    def list_jobs(self, status: str | None = None) -> list[dict[str, Any]]:
        jobs = self.repo.load_records("idea_jobs")
        if status:
            jobs = [job for job in jobs if str(job.get("status")) == str(status)]
        return sorted(jobs, key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)

    def get_job(self, idea_job_id: str) -> dict[str, Any]:
        return self.repo.get_record("idea_jobs", "idea_job_id", idea_job_id)

    def list_candidates(self, idea_job_id: str) -> list[dict[str, Any]]:
        candidates = [row for row in self.repo.load_records("idea_candidates") if str(row.get("idea_job_id")) == str(idea_job_id)]
        return sorted(candidates, key=lambda item: item.get("score", 0), reverse=True)

    def run_job(self, idea_job_id: str) -> dict[str, Any]:
        job = self.get_job(idea_job_id)
        candidates = []
        for idx in range(max(1, int(job.get("loop_n") or 1))):
            candidates.append(self._generate_candidate(job, idx))
        best = max(candidates, key=lambda item: float(item.get("score") or 0))
        updated = self.repo.update_record(
            "idea_jobs",
            "idea_job_id",
            idea_job_id,
            {"status": "completed", "best_candidate_id": best["candidate_id"], "updated_at": utc_now_iso()},
        )
        self.platform.event_log.emit(
            entity_type="idea_job",
            entity_id=idea_job_id,
            event_type="idea.completed",
            payload={"best_candidate_id": best["candidate_id"], "candidate_count": len(candidates)},
            trace_id=job.get("trace_id"),
        )
        self.platform.create_memo(
            {
                "owner_type": "idea_job",
                "owner_id": idea_job_id,
                "title": f"Idea result: {self._title(job['idea_text'])}",
                "summary": best["hypothesis"],
                "body_markdown": f"Best candidate `{best['name']}` scored {best['score']:.4f} on objective `{job['objective']}`.",
                "review_state": "draft",
            }
        )
        self.platform.create_shortlist(
            {
                "target_type": "idea_candidate",
                "target_id": best["candidate_id"],
                "reason": f"Best candidate for {job['objective']}",
            }
        )
        return {"job": updated, "candidates": candidates, "best_candidate": best}

    def refresh_job(self, idea_job_id: str) -> dict[str, Any]:
        job = self.get_job(idea_job_id)
        candidates = [self._refresh_candidate(candidate, objective=job.get("objective", "rank_ic")) for candidate in self.list_candidates(idea_job_id)]
        if not candidates:
            return {"job": job, "candidates": [], "linked_runs": []}
        best = max(candidates, key=lambda item: float(item.get("score") or 0))
        running_statuses = {"queued", "running", "paused", "rate_limited", "waiting_approval", "created"}
        linked_states = {str((candidate.get("metrics") or {}).get("linked_task_status") or candidate.get("status") or "").lower() for candidate in candidates}
        job_status = "running" if linked_states & running_statuses else "completed"
        updated = self.repo.update_record(
            "idea_jobs",
            "idea_job_id",
            idea_job_id,
            {
                "status": job_status,
                "best_candidate_id": best["candidate_id"],
                "updated_at": utc_now_iso(),
                "metadata": {
                    **(job.get("metadata") or {}),
                    "linked_refresh_at": utc_now_iso(),
                },
            },
        )
        return {
            "job": updated,
            "candidates": candidates,
            "best_candidate": best,
            "linked_runs": self._linked_run_entries(candidates),
        }

    def linked_runs(self, idea_job_id: str) -> list[dict[str, Any]]:
        self.get_job(idea_job_id)
        return self._linked_run_entries(self.list_candidates(idea_job_id))

    def promote_candidate(self, idea_job_id: str, candidate_id: str) -> dict[str, Any]:
        self.get_job(idea_job_id)
        candidate = self.repo.get_record("idea_candidates", "candidate_id", candidate_id)
        return self.repo.update_record(
            "idea_candidates",
            "candidate_id",
            candidate_id,
            {"status": "promoted", "metadata": {**(candidate.get("metadata") or {}), "promoted_at": utc_now_iso()}},
        )

    def _generate_candidate(self, job: dict[str, Any], iteration: int) -> dict[str, Any]:
        target = job.get("target_type", "factor")
        name = f"{self._title(job['idea_text'])}_{iteration + 1}"
        hypothesis = self._hypothesis(job["idea_text"], target, iteration)
        implementation_hint = self._implementation_hint(job["idea_text"], target, iteration)
        linked_type = None
        linked_id = None
        metrics: dict[str, Any] = {}

        if job.get("execution_mode") == "real_rdloop" and target == "factor" and job.get("dataset_id"):
            linked = self.platform.create_research_run(
                {
                    **self._run_payload(job),
                    "async": True,
                    "loop_n": int(job.get("loop_n") or 1),
                    "metadata": {
                        "idea_job_id": job["idea_job_id"],
                        "hypothesis": hypothesis,
                        "implementation_hint": implementation_hint,
                        "rdloop": "crypto_factor",
                        "step_n": job.get("step_n"),
                        "all_duration": job.get("all_duration"),
                        "base_features_path": job.get("base_features_path"),
                    },
                }
            )
            linked_type = "research_run"
            linked_id = linked.get("research_run_id") or linked.get("owner_id") or linked.get("task_id")
            metrics = {"rank_ic": self._score_seed(job, iteration, 0.01, 0.12), "linked_task_status": linked.get("status")}
        elif job.get("execution_mode") == "real_rdloop" and target == "model" and job.get("dataset_id"):
            linked = self.platform.create_model_run(
                {
                    **self._run_payload(job),
                    "async": True,
                    "name": name,
                    "family": "factor_forecast",
                    "feature_profile": "factor_plus_market",
                    "target": "next_return",
                    "horizon": "1d",
                    "loop_n": int(job.get("loop_n") or 1),
                    "metadata": {
                        "idea_job_id": job["idea_job_id"],
                        "hypothesis": hypothesis,
                        "implementation_hint": implementation_hint,
                        "rdloop": "crypto_quant",
                        "step_n": job.get("step_n"),
                        "all_duration": job.get("all_duration"),
                        "base_features_path": job.get("base_features_path"),
                    },
                }
            )
            linked_type = "model_run"
            linked_id = linked.get("model_run_id") or linked.get("owner_id") or linked.get("task_id")
            metrics = {"validation_metric": self._score_seed(job, iteration, 0.3, 0.75), "linked_task_status": linked.get("status")}
        elif target == "strategy":
            strategy = self.platform.register_strategy(
                {
                    "name": name,
                    "version": f"idea-{iteration + 1}",
                    "signal_spec": SignalSpec(
                        family="cross_sectional",
                        frequency="15m",
                        required_inputs=["bars", "funding", "open_interest"],
                        output_type="score",
                        portfolio_mode="market_neutral",
                    ).__dict__,
                    "metadata": {"idea_job_id": job["idea_job_id"], "hypothesis": hypothesis},
                }
            )
            linked_type = "strategy"
            linked_id = strategy["strategy_id"]
            try:
                backtest = self.platform.run_backtest({"strategy_id": strategy["strategy_id"], "dataset_id": job.get("dataset_id")})
                metrics = backtest.get("metrics") or {}
            except Exception as exc:
                metrics = {"error": repr(exc)}
        elif target == "model" and job.get("dataset_id"):
            linked_type = "model_run"
            metrics = {"validation_metric": self._score_seed(job, iteration, 0.3, 0.75)}
        else:
            linked_type = "factor_proposal"
            metrics = {"rank_ic": self._score_seed(job, iteration, 0.01, 0.12), "turnover": self._score_seed(job, iteration, 0.05, 0.35)}

        score = self._score_from_metrics(metrics, job.get("objective", "rank_ic"))
        candidate = IdeaCandidate(
            candidate_id=uuid4().hex,
            idea_job_id=job["idea_job_id"],
            candidate_type=target,
            name=name,
            hypothesis=hypothesis,
            implementation_hint=implementation_hint,
            score=score,
            metrics=metrics,
            linked_object_type=linked_type,
            linked_object_id=linked_id,
            status="generated",
            created_at=utc_now_iso(),
            metadata={"iteration": iteration + 1, "execution_mode": job.get("execution_mode", "offline")},
        ).to_dict()
        return self.repo.append_record("idea_candidates", candidate)

    def _refresh_candidate(self, candidate: dict[str, Any], *, objective: str) -> dict[str, Any]:
        linked_entry = self._build_linked_entry(candidate)
        if not linked_entry:
            return candidate
        current_metrics = dict(candidate.get("metrics") or {})
        current_metrics.update(linked_entry.get("metrics") or {})
        score = self._score_from_metrics(current_metrics, objective)
        current_status = str(candidate.get("status") or "generated").lower()
        if current_status == "promoted":
            status = "promoted"
        else:
            linked_status = str(current_metrics.get("linked_task_status") or "").lower()
            if linked_status in {"completed", "succeeded", "approved", "filled"}:
                status = "completed"
            elif linked_status in {"failed", "canceled", "rejected", "expired"}:
                status = "failed"
            elif linked_status in {"queued", "running", "paused", "rate_limited", "waiting_approval", "created"}:
                status = "running"
            else:
                status = current_status
        return self.repo.update_record(
            "idea_candidates",
            "candidate_id",
            candidate["candidate_id"],
            {
                "metrics": current_metrics,
                "score": score,
                "status": status,
                "metadata": {
                    **(candidate.get("metadata") or {}),
                    "linked_workspace": linked_entry.get("target_workspace"),
                    "linked_refresh_at": utc_now_iso(),
                    "linked_summary": linked_entry.get("summary"),
                },
            },
        )

    def _linked_run_entries(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for candidate in candidates:
            entry = self._build_linked_entry(candidate)
            if entry:
                entries.append(entry)
        return sorted(entries, key=lambda item: float(item.get("score") or 0), reverse=True)

    def _build_linked_entry(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        linked_type = candidate.get("linked_object_type")
        linked_id = candidate.get("linked_object_id")
        if not linked_type or not linked_id:
            return None
        try:
            if linked_type == "research_run":
                run = self.platform.get_research_run(linked_id)
                return self._linked_entry_payload(
                    candidate,
                    linked_object=run,
                    linked_type=linked_type,
                    linked_id=linked_id,
                    events=self.platform.get_research_run_events(linked_id),
                    artifacts=self.platform.list_artifacts("research_run", linked_id),
                    reports=self.platform.list_reports("research_run", linked_id),
                    target_workspace="factor",
                )
            if linked_type == "model_run":
                run = self.platform.get_model_run(linked_id)
                return self._linked_entry_payload(
                    candidate,
                    linked_object=run,
                    linked_type=linked_type,
                    linked_id=linked_id,
                    events=self.platform.get_model_run_events(linked_id),
                    artifacts=self.platform.list_artifacts("model_run", linked_id),
                    reports=self.platform.list_reports("model_run", linked_id),
                    target_workspace="model",
                )
            if linked_type == "paper_job":
                job = self.platform.get_paper_job(linked_id)
                return self._linked_entry_payload(
                    candidate,
                    linked_object=job,
                    linked_type=linked_type,
                    linked_id=linked_id,
                    events=self.platform.get_paper_job_events(linked_id),
                    artifacts=self.platform.list_artifacts("paper_job", linked_id),
                    reports=self.platform.list_reports("paper_job", linked_id),
                    target_workspace="paper",
                )
            if linked_type == "strategy":
                strategy = self.platform.get_strategy(linked_id)
                backtests = self.platform.list_backtests(strategy_id=linked_id)
                latest_backtest = backtests[0] if backtests else {}
                return {
                    "candidate_id": candidate["candidate_id"],
                    "candidate_name": candidate.get("name"),
                    "candidate_type": candidate.get("candidate_type"),
                    "score": candidate.get("score"),
                    "linked_object_type": linked_type,
                    "linked_object_id": linked_id,
                    "status": latest_backtest.get("status") or strategy.get("status"),
                    "summary": latest_backtest.get("artifact_path") or strategy.get("name"),
                    "metrics": {
                        **(candidate.get("metrics") or {}),
                        **(latest_backtest.get("metrics") or {}),
                        "linked_task_status": latest_backtest.get("status") or strategy.get("status"),
                    },
                    "linked_object": strategy,
                    "backtests": backtests[:5],
                    "events": [],
                    "artifacts": [],
                    "reports": [],
                    "target_workspace": "analysis",
                    "analysis_owner_type": "backtest" if latest_backtest.get("backtest_id") else None,
                    "analysis_owner_id": latest_backtest.get("backtest_id"),
                }
        except KeyError:
            return {
                "candidate_id": candidate["candidate_id"],
                "candidate_name": candidate.get("name"),
                "candidate_type": candidate.get("candidate_type"),
                "score": candidate.get("score"),
                "linked_object_type": linked_type,
                "linked_object_id": linked_id,
                "status": "missing",
                "summary": f"{linked_type} {linked_id} not found",
                "metrics": {
                    **(candidate.get("metrics") or {}),
                    "linked_task_status": "missing",
                },
                "linked_object": {},
                "events": [],
                "artifacts": [],
                "reports": [],
                "target_workspace": "analysis",
            }
        return None

    def _linked_entry_payload(
        self,
        candidate: dict[str, Any],
        *,
        linked_object: dict[str, Any],
        linked_type: str,
        linked_id: str,
        events: list[dict[str, Any]],
        artifacts: list[dict[str, Any]],
        reports: list[dict[str, Any]],
        target_workspace: str,
    ) -> dict[str, Any]:
        metrics = self._metrics_from_linked_object(linked_object)
        return {
            "candidate_id": candidate["candidate_id"],
            "candidate_name": candidate.get("name"),
            "candidate_type": candidate.get("candidate_type"),
            "score": self._score_from_metrics({**(candidate.get("metrics") or {}), **metrics}, candidate.get("candidate_type") == "model" and "validation_metric" or "rank_ic"),
            "linked_object_type": linked_type,
            "linked_object_id": linked_id,
            "status": linked_object.get("status"),
            "summary": metrics.get("result_summary") or linked_object.get("failure_reason") or linked_object.get("current_step") or linked_type,
            "metrics": {**(candidate.get("metrics") or {}), **metrics},
            "linked_object": linked_object,
            "events": events,
            "artifacts": artifacts,
            "reports": reports,
            "target_workspace": target_workspace,
            "analysis_owner_type": "backtest" if linked_type == "strategy" else linked_type,
            "analysis_owner_id": linked_id,
        }

    @staticmethod
    def _metrics_from_linked_object(record: dict[str, Any]) -> dict[str, Any]:
        metadata = record.get("metadata") or {}
        runner_result = metadata.get("runner_result") or {}
        metrics: dict[str, Any] = {}
        if isinstance(record.get("metrics"), dict):
            metrics.update(record["metrics"])
        if isinstance(runner_result.get("metrics"), dict):
            metrics.update(runner_result["metrics"])
        if metadata.get("result_summary"):
            metrics["result_summary"] = metadata.get("result_summary")
        if record.get("current_step"):
            metrics["linked_current_step"] = record.get("current_step")
        metrics["linked_task_status"] = record.get("status")
        return metrics

    def _run_payload(self, job: dict[str, Any]) -> dict[str, Any]:
        dataset = self.platform.get_dataset(job["dataset_id"])
        actual = dataset.get("actual_range") or {}
        start = actual.get("start")
        end = actual.get("end")
        if not start or not end:
            raise ValueError("Idea real_rdloop mode requires a dataset with non-empty actual_range.")
        import pandas as pd

        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        span = end_ts - start_ts
        train_end = start_ts + span * 0.5
        valid_start = train_end + pd.Timedelta(minutes=15)
        valid_end = start_ts + span * 0.75
        test_start = valid_end + pd.Timedelta(minutes=15)
        return {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": start_ts.isoformat(), "end": train_end.isoformat()},
            "valid_range": {"start": valid_start.isoformat(), "end": valid_end.isoformat()},
            "test_range": {"start": test_start.isoformat(), "end": end_ts.isoformat()},
            "embargo_days": 0,
            "market_types": dataset.get("market_types") or ["usdt_m_perp"],
            "symbols": dataset.get("symbols") or [],
            "data_types": dataset.get("data_types") or ["bars"],
            "run_mode": "real_llm_run",
            "budget_mode": "low",
            "max_llm_calls": job.get("metadata", {}).get("max_llm_calls"),
        }

    @staticmethod
    def _title(text: str) -> str:
        words = re.findall(r"[A-Za-z0-9]+", text)[:5]
        return "_".join(words or ["idea"]).lower()

    @staticmethod
    def _hypothesis(text: str, target: str, iteration: int) -> str:
        return f"{target} hypothesis v{iteration + 1}: {text.strip()}"

    @staticmethod
    def _implementation_hint(text: str, target: str, iteration: int) -> str:
        variants = ["momentum/carry blend", "regime-aware zscore", "turnover-controlled rank signal"]
        return f"Implement {target} using {variants[iteration % len(variants)]}. Source idea: {text.strip()}"

    @staticmethod
    def _score_seed(job: dict[str, Any], iteration: int, low: float, high: float) -> float:
        seed = abs(hash((job["idea_text"], job.get("target_type"), iteration))) % 10000 / 10000
        return round(low + (high - low) * seed, 6)

    @staticmethod
    def _score_from_metrics(metrics: dict[str, Any], objective: str) -> float:
        if metrics.get("error"):
            return -1.0
        if objective in metrics:
            try:
                return float(metrics[objective])
            except Exception:
                pass
        for key in ("sharpe", "rank_ic", "validation_metric", "annualized_return_net"):
            if key in metrics:
                try:
                    return float(metrics[key])
                except Exception:
                    continue
        return 0.0
