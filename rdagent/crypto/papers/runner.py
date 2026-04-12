from __future__ import annotations

from pathlib import Path
from typing import Any

from rdagent.crypto.contracts import utc_now_iso
from rdagent.crypto.service.run_context import RunContext, build_run_context


class PaperJobRunner:
    runner_name = "paper_extraction"

    @staticmethod
    def _source_excerpt(job: dict[str, Any]) -> tuple[str | None, str, str]:
        source = job.get("report_url") or job.get("report_file_path")
        if not source:
            return None, "unknown", ""
        if job.get("report_file_path"):
            path = Path(str(job["report_file_path"]))
            raw = path.read_bytes()[:4096] if path.exists() else b""
            text = raw.decode("utf-8", errors="ignore")
            return str(path), "file", " ".join(text.split())[:1000]
        return str(source), "url", str(source)

    def execute(self, job: dict[str, Any], context: RunContext | dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(context, RunContext):
            run_context = context
        else:
            context_kwargs = context or {}
            run_context = build_run_context(
                job,
                kind="paper_job",
                dataset_snapshot=context_kwargs.get("dataset_snapshot"),
                artifact_root=context_kwargs.get("artifact_root"),
                trace_id=context_kwargs.get("trace_id"),
                checkpoint=context_kwargs.get("checkpoint"),
                checkpoint_path=context_kwargs.get("checkpoint_path"),
                offline_safe=True,
                budget_mode=context_kwargs.get("budget_mode"),
            )
        source, source_type, excerpt = self._source_excerpt(job)
        target = str(job.get("target_type") or "factor")
        sections = [{"section_id": "source", "title": "Source", "text": excerpt or str(source), "source_type": source_type}]
        claims = [{"claim_id": "claim_0", "section_id": "source", "text": f"Source can seed a crypto {target} proposal."}]
        proposal = {
            "proposal_id": f"{run_context.run_id}:proposal",
            "type": f"{target}_proposal",
            "title": (job.get("metadata") or {}).get("title") or "paper-proposal",
            "source": source,
            "created_at": utc_now_iso(),
        }
        steps = [
            run_context.step_result(name="load_source", status="completed", summary="Paper source loaded.", details={"source_type": source_type}),
            run_context.step_result(name="extract_claims", status="completed", summary="Claims extracted.", details={"claim_count": len(claims)}),
            run_context.step_result(name="map_proposal", status="completed", summary="Proposal mapped.", details={"proposal_type": proposal["type"]}),
        ]
        result = {
            "status": "completed",
            "runner": self.runner_name,
            "run_type": "paper_job",
            "paper_job_id": job.get("paper_job_id"),
            "trace_id": run_context.trace_id,
            "target_type": target,
            "source": source,
            "summary": f"Paper source ingested for {target} proposal.",
            "sections": sections,
            "claims": claims,
            "proposal": proposal,
            "provenance": {
                "source": source,
                "source_type": source_type,
                "sections": [section["section_id"] for section in sections],
                "claims": [claim["claim_id"] for claim in claims],
            },
            "steps": steps,
            "stdout": "paper extraction completed in offline-safe mode",
            "stderr": "",
        }
        checkpoint = run_context.checkpoint_result(
            last_completed_step="map_proposal",
            stdout=result["stdout"],
            stderr=result["stderr"],
            result=result,
            artifact_refs=[],
        )
        result["checkpoint"] = checkpoint
        result["checkpoint_path"] = str(run_context.checkpoint_file)
        result["report"] = {
            "type": "paper_provenance_report",
            "title": proposal["title"],
            "summary": result["summary"],
            "sections": sections,
            "claims": claims,
            "proposal": proposal,
        }
        result["artifacts"] = [
            {
                "artifact_type": "paper_provenance_report",
                "uri": run_context.artifact_uri("paper_provenance_report"),
                "format": "json",
            }
        ]
        return result
