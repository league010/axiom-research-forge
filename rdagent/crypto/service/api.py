from __future__ import annotations

from typing import Any

import requests
from flask import Blueprint, jsonify, request

from rdagent.crypto.service.configuration import config_schema, read_config, validate_config_values, write_config
from rdagent.crypto.service.environment import latest_environment_status, verify_environment
from rdagent.crypto.service.platform import SERVICE


def _error_payload(
    message: str,
    *,
    errors: list[str] | None = None,
    suggestions: list[str] | None = None,
    error_code: str | None = None,
    retryable: bool | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    return {
        "error": message,
        "errors": errors or [],
        "suggestions": suggestions or [],
        "error_code": error_code or "UNKNOWN_ERROR",
        "retryable": bool(retryable) if retryable is not None else False,
        "trace_id": trace_id,
    }


def _retryable_from_exc(exc: Exception) -> bool:
    message = repr(exc).lower()
    markers = ("timeout", "temporarily", "too many requests", "rate limit", "quota")
    return any(marker in message for marker in markers)


def _permission_suggestions(message: str) -> list[str]:
    lowered = message.lower()
    suggestions: list[str] = []
    if "kill switch" in lowered:
        suggestions.append("Set the kill switch back to inactive after review if you want to allow gated live approval.")
    if "risk checks" in lowered:
        suggestions.append("Inspect execution plan risk_checks and reduce notional or fix pretrade constraints before retrying.")
    return suggestions


def _http_error_suggestions(message: str) -> list[str]:
    lowered = message.lower()
    suggestions: list[str] = []
    if "invalid api-key" in lowered or "permissions" in lowered or "-2015" in lowered:
        suggestions.append("Verify the API key/secret match the target venue. Binance spot testnet keys are not accepted by futures testnet endpoints.")
        suggestions.append("Register dedicated Binance futures testnet credentials and retry the approval.")
    return suggestions


def create_fastapi_app():
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from rdagent.crypto.data.availability import TimeSplitValidationError

    app = FastAPI(title="RD-Agent Crypto Platform", version="0.1.0")

    @app.exception_handler(ValueError)
    def handle_value_error(_, exc: ValueError):
        if isinstance(exc, TimeSplitValidationError):
            return JSONResponse(
                content=_error_payload(
                    str(exc),
                    errors=exc.errors,
                    suggestions=exc.suggestions,
                    error_code="VALIDATION_ERROR",
                    retryable=False,
                ),
                status_code=400,
            )
        return JSONResponse(
            content=_error_payload(str(exc), error_code="VALIDATION_ERROR", retryable=_retryable_from_exc(exc)),
            status_code=400,
        )

    @app.exception_handler(KeyError)
    def handle_key_error(_, exc: KeyError):
        message = str(exc).strip("'")
        return JSONResponse(content=_error_payload(message, error_code="NOT_FOUND", retryable=False), status_code=404)

    @app.exception_handler(PermissionError)
    def handle_permission_error(_, exc: PermissionError):
        message = str(exc)
        return JSONResponse(
            content=_error_payload(
                message,
                suggestions=_permission_suggestions(message),
                error_code="PERMISSION_DENIED",
                retryable=False,
            ),
            status_code=403,
        )

    @app.exception_handler(requests.HTTPError)
    def handle_http_error(_, exc: requests.HTTPError):
        message = str(exc)
        return JSONResponse(
            content=_error_payload(
                message,
                suggestions=_http_error_suggestions(message),
                error_code="UPSTREAM_HTTP_ERROR",
                retryable=_retryable_from_exc(exc),
            ),
            status_code=400,
        )

    @app.exception_handler(TimeSplitValidationError)
    def handle_time_split_error(_, exc: TimeSplitValidationError):
        return JSONResponse(
            content=_error_payload(
                str(exc),
                errors=exc.errors,
                suggestions=exc.suggestions,
                error_code="TIME_SPLIT_VALIDATION_ERROR",
                retryable=False,
            ),
            status_code=400,
        )

    def bad_request_response(exc: Exception):
        if isinstance(exc, TimeSplitValidationError):
            return JSONResponse(
                content=_error_payload(
                    str(exc),
                    errors=exc.errors,
                    suggestions=exc.suggestions,
                    error_code="TIME_SPLIT_VALIDATION_ERROR",
                    retryable=False,
                ),
                status_code=400,
            )
        return JSONResponse(
            content=_error_payload(str(exc), error_code="BAD_REQUEST", retryable=_retryable_from_exc(exc)),
            status_code=400,
        )

    def not_found_response(message: str):
        return JSONResponse(content=_error_payload(message, error_code="NOT_FOUND", retryable=False), status_code=404)

    @app.get("/api/crypto/universe")
    def get_universe():
        return SERVICE.universe()

    @app.get("/api/crypto/health")
    def get_health(live_llm: bool = False):
        return SERVICE.health(live_llm=live_llm)

    @app.get("/api/crypto/config/schema")
    def get_config_schema():
        return config_schema()

    @app.get("/api/crypto/config")
    def get_config():
        return read_config()

    @app.put("/api/crypto/config")
    def update_config(payload: dict):
        result = write_config(payload.get("values", payload))
        if not result.get("valid", False):
            return JSONResponse(content=_error_payload("configuration validation failed", errors=result.get("errors"), suggestions=result.get("suggestions"), error_code="CONFIG_INVALID"), status_code=400)
        return result

    @app.post("/api/crypto/config/validate")
    def validate_config(payload: dict):
        return validate_config_values(payload.get("values", payload))

    @app.post("/api/crypto/environment/verify")
    def run_environment_verify(payload: dict | None = None):
        return verify_environment(payload or {})

    @app.get("/api/crypto/environment/status")
    def get_environment_status():
        return latest_environment_status()

    @app.get("/api/crypto/markets")
    def list_markets():
        return SERVICE.markets()

    @app.post("/api/crypto/data/availability/probe")
    def probe_availability(payload: dict):
        try:
            return SERVICE.probe_availability(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/data/availability")
    def list_availability():
        return SERVICE.list_availability()

    @app.get("/api/crypto/data/readiness")
    def list_readiness(dataset_id: str | None = None):
        return SERVICE.list_readiness(dataset_id=dataset_id)

    @app.post("/api/crypto/data/backfills")
    def create_data_backfill(payload: dict):
        try:
            return SERVICE.data_backfill(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.post("/api/crypto/data/backfill-plan")
    def create_data_backfill_plan(payload: dict):
        return SERVICE.data_backfill_plan(payload)

    @app.post("/api/crypto/data/download")
    def download_data(payload: dict):
        return SERVICE.data_download(payload)

    @app.post("/api/crypto/data/clean")
    def clean_data(payload: dict):
        return SERVICE.data_clean(payload)

    @app.get("/api/crypto/data/quality")
    def list_data_quality(data_type: str | None = None):
        return SERVICE.list_data_quality(data_type=data_type)

    @app.get("/api/crypto/data/artifacts")
    def list_data_artifacts(stage: str | None = None):
        return SERVICE.list_data_artifacts(stage=stage)

    @app.get("/api/crypto/data/quality/visuals")
    def data_quality_visuals():
        return SERVICE.data_quality_visuals()

    @app.get("/api/crypto/data/coverage")
    def get_coverage(dataset_id: str | None = None):
        return SERVICE.coverage(dataset_id)

    @app.get("/api/crypto/datasets")
    def list_datasets():
        return SERVICE.list_datasets()

    @app.post("/api/crypto/datasets")
    def create_dataset(payload: dict):
        try:
            return SERVICE.create_dataset(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/datasets/{dataset_id}")
    def get_dataset(dataset_id: str):
        try:
            return SERVICE.get_dataset(dataset_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/datasets/{dataset_id}/derive")
    def derive_dataset(dataset_id: str, payload: dict):
        try:
            return SERVICE.derive_dataset(dataset_id, payload)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/datasets/{dataset_id}/materializations")
    def list_materializations(dataset_id: str):
        try:
            return SERVICE.list_materializations(dataset_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/datasets/{dataset_id}/materializations")
    def materialize_feature_label(dataset_id: str, payload: dict):
        try:
            return SERVICE.materialize_feature_label(
                dataset_id,
                materialization_type=payload["materialization_type"],
                uri=payload["uri"],
                columns=payload.get("columns") or [],
                artifact_id=payload.get("artifact_id"),
                metadata=payload.get("metadata"),
            )
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))
        except ValueError as exc:
            return bad_request_response(exc)

    @app.post("/api/crypto/datasets/{dataset_id}/promote-cleaned")
    def promote_cleaned_dataset(dataset_id: str, payload: dict):
        try:
            return SERVICE.promote_cleaned_dataset(dataset_id, payload)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/data/snapshot-lineage/{dataset_id}")
    def snapshot_lineage(dataset_id: str):
        try:
            return SERVICE.snapshot_lineage(dataset_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/research-runs")
    def list_research_runs(dataset_id: str | None = None, status: str | None = None):
        return SERVICE.list_research_runs(dataset_id=dataset_id, status=status)

    @app.get("/api/crypto/research-runs/{research_run_id}")
    def get_research_run(research_run_id: str):
        try:
            return SERVICE.get_research_run(research_run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/research-runs/{research_run_id}/events")
    def get_research_run_events(research_run_id: str):
        try:
            return SERVICE.get_research_run_events(research_run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/research-runs")
    def create_research_run(payload: dict):
        try:
            return SERVICE.create_research_run(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.post("/api/crypto/research-runs/{research_run_id}/resume")
    def resume_research_run(research_run_id: str):
        try:
            return SERVICE.resume_research_run(research_run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/strategies")
    def list_strategies():
        return SERVICE.list_strategies()

    @app.post("/api/crypto/strategies")
    def create_strategy(payload: dict):
        return SERVICE.register_strategy(payload)

    @app.get("/api/crypto/model-runs")
    def list_model_runs(dataset_id: str | None = None, status: str | None = None):
        return SERVICE.list_model_runs(dataset_id=dataset_id, status=status)

    @app.post("/api/crypto/model-runs")
    def create_model_run(payload: dict):
        try:
            return SERVICE.create_model_run(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/model-runs/{model_run_id}")
    def get_model_run(model_run_id: str):
        try:
            return SERVICE.get_model_run(model_run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/model-runs/{model_run_id}/events")
    def get_model_run_events(model_run_id: str):
        try:
            return SERVICE.get_model_run_events(model_run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/paper-jobs")
    def list_paper_jobs(target_type: str | None = None, status: str | None = None):
        return SERVICE.list_paper_jobs(target_type=target_type, status=status)

    @app.post("/api/crypto/paper-jobs")
    def create_paper_job(payload: dict):
        try:
            return SERVICE.create_paper_job(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/paper-jobs/{paper_job_id}")
    def get_paper_job(paper_job_id: str):
        try:
            return SERVICE.get_paper_job(paper_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/paper-jobs/{paper_job_id}/events")
    def get_paper_job_events(paper_job_id: str):
        try:
            return SERVICE.get_paper_job_events(paper_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/artifacts/{owner_type}/{owner_id}")
    def get_artifacts(owner_type: str, owner_id: str):
        return SERVICE.list_artifacts(owner_type=owner_type, owner_id=owner_id)

    @app.get("/api/crypto/reports/{owner_type}/{owner_id}")
    def get_reports(owner_type: str, owner_id: str):
        return SERVICE.list_reports(owner_type=owner_type, owner_id=owner_id)

    @app.get("/api/crypto/analysis/factor/{run_id}")
    def analysis_factor(run_id: str):
        try:
            return SERVICE.analysis_factor(run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/analysis/model/{run_id}")
    def analysis_model(run_id: str):
        try:
            return SERVICE.analysis_model(run_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/analysis/strategy/{strategy_id}")
    def analysis_strategy(strategy_id: str):
        try:
            return SERVICE.analysis_strategy(strategy_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/analysis/execution/{plan_id}")
    def analysis_execution(plan_id: str):
        try:
            return SERVICE.analysis_execution(plan_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/analysis/statistical/{owner_type}/{owner_id}")
    def analysis_statistical(owner_type: str, owner_id: str):
        try:
            return SERVICE.analysis_statistical(owner_type, owner_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/factor-verifications/import")
    def import_factor_verification(payload: dict | None = None):
        try:
            return SERVICE.import_factor_verification(payload or {})
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/factor-verifications")
    def list_factor_verifications():
        return SERVICE.list_factor_verifications()

    @app.get("/api/crypto/factor-verifications/{verification_id}")
    def get_factor_verification(verification_id: str):
        try:
            return SERVICE.get_factor_verification(verification_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/analysis/factor-verification/{verification_id}")
    def analysis_factor_verification(verification_id: str):
        try:
            return SERVICE.analysis_factor_verification(verification_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/comparisons")
    def create_comparison(payload: dict):
        return SERVICE.create_comparison(payload)

    @app.get("/api/crypto/comparisons")
    def list_comparisons(comparison_type: str | None = None):
        return SERVICE.list_comparisons(comparison_type=comparison_type)

    @app.get("/api/crypto/comparisons/{comparison_id}")
    def get_comparison(comparison_id: str):
        try:
            return SERVICE.get_comparison(comparison_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/memos")
    def create_memo(payload: dict):
        return SERVICE.create_memo(payload)

    @app.get("/api/crypto/memos")
    def list_memos(owner_type: str | None = None, owner_id: str | None = None):
        return SERVICE.list_memos(owner_type=owner_type, owner_id=owner_id)

    @app.get("/api/crypto/memos/{memo_id}")
    def get_memo(memo_id: str):
        try:
            return SERVICE.get_memo(memo_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/reviews")
    def create_review(payload: dict):
        return SERVICE.create_review(payload)

    @app.get("/api/crypto/reviews")
    def list_reviews(target_type: str | None = None, target_id: str | None = None):
        return SERVICE.list_reviews(target_type=target_type, target_id=target_id)

    @app.post("/api/crypto/shortlists")
    def create_shortlist(payload: dict):
        return SERVICE.create_shortlist(payload)

    @app.post("/api/crypto/research-sessions")
    def create_research_session(payload: dict):
        return SERVICE.create_research_session(payload)

    @app.get("/api/crypto/research-sessions/{session_id}")
    def get_research_session(session_id: str):
        try:
            return SERVICE.get_research_session(session_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/experiment-templates")
    def create_experiment_template(payload: dict):
        return SERVICE.create_experiment_template(payload)

    @app.get("/api/crypto/experiment-templates")
    def list_experiment_templates(template_type: str | None = None):
        return SERVICE.list_experiment_templates(template_type=template_type)

    @app.post("/api/crypto/research-preview")
    def create_research_preview(payload: dict):
        return SERVICE.research_preview(payload)

    @app.post("/api/crypto/factor-proposals")
    def create_factor_proposal(payload: dict):
        return SERVICE.create_factor_proposal(payload)

    @app.get("/api/crypto/factor-proposals")
    def list_factor_proposals():
        return SERVICE.list_factor_proposals()

    @app.post("/api/crypto/factor-orthogonalization")
    def factor_orthogonalization(payload: dict):
        return SERVICE.factor_orthogonalization(payload)

    @app.post("/api/crypto/idea-jobs")
    def create_idea_job(payload: dict):
        return SERVICE.create_idea_job(payload)

    @app.get("/api/crypto/idea-jobs")
    def list_idea_jobs(status: str | None = None):
        return SERVICE.list_idea_jobs(status=status)

    @app.get("/api/crypto/idea-jobs/{idea_job_id}")
    def get_idea_job(idea_job_id: str):
        try:
            return SERVICE.get_idea_job(idea_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/idea-jobs/{idea_job_id}/run")
    def run_idea_job(idea_job_id: str):
        try:
            return SERVICE.run_idea_job(idea_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/idea-jobs/{idea_job_id}/candidates")
    def list_idea_candidates(idea_job_id: str):
        try:
            return SERVICE.list_idea_candidates(idea_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/idea-jobs/{idea_job_id}/refresh")
    def refresh_idea_job(idea_job_id: str):
        try:
            return SERVICE.refresh_idea_job(idea_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/idea-jobs/{idea_job_id}/linked-runs")
    def list_idea_linked_runs(idea_job_id: str):
        try:
            return SERVICE.list_idea_linked_runs(idea_job_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/idea-jobs/{idea_job_id}/candidates/{candidate_id}/promote")
    def promote_idea_candidate(idea_job_id: str, candidate_id: str):
        try:
            return SERVICE.promote_idea_candidate(idea_job_id, candidate_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/backtests")
    def list_backtests(dataset_id: str | None = None, strategy_id: str | None = None):
        return SERVICE.list_backtests(dataset_id=dataset_id, strategy_id=strategy_id)

    @app.post("/api/crypto/backfills")
    def create_backfill(payload: dict):
        return SERVICE.backfill(payload)

    @app.post("/api/crypto/backtests")
    def create_backtest(payload: dict):
        return SERVICE.run_backtest(payload)

    @app.get("/api/crypto/backtests/{backtest_id}")
    def get_backtest(backtest_id: str):
        try:
            return SERVICE.get_backtest(backtest_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/execution-plans")
    def list_execution_plans():
        return SERVICE.list_execution_plans()

    @app.get("/api/crypto/execution-plans/{plan_id}")
    def get_execution_plan(plan_id: str):
        try:
            return SERVICE.get_execution_plan(plan_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/paper-runs")
    def create_paper_run(payload: dict):
        return SERVICE.create_run(payload, mode="paper")

    @app.post("/api/crypto/testnet-runs")
    def create_testnet_run(payload: dict):
        return SERVICE.create_run(payload, mode="testnet")

    @app.post("/api/crypto/spot-demo-runs")
    def create_spot_demo_run(payload: dict):
        return SERVICE.create_run(payload, mode="spot_demo")

    @app.post("/api/crypto/spot-testnet-runs")
    def create_spot_testnet_run(payload: dict):
        return SERVICE.create_run(payload, mode="spot_testnet")

    @app.post("/api/crypto/live-runs")
    def create_live_run(payload: dict):
        return SERVICE.create_run(payload, mode="live")

    @app.get("/api/crypto/approvals")
    def list_approvals():
        return SERVICE.list_approvals()

    @app.post("/api/crypto/approvals/{approval_id}/approve")
    def approve(approval_id: str):
        try:
            return SERVICE.approve(approval_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/approvals/{approval_id}/reject")
    def reject_approval(approval_id: str):
        try:
            return SERVICE.reject_approval(approval_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/orders")
    def list_orders():
        return SERVICE.list_orders()

    @app.post("/api/crypto/orders/{order_id}/cancel")
    def cancel_order(order_id: str):
        try:
            return SERVICE.cancel_order(order_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/positions")
    def list_positions():
        return SERVICE.list_positions()

    @app.get("/api/crypto/tasks")
    def list_tasks(task_type: str | None = None, status: str | None = None):
        return SERVICE.list_tasks(task_type=task_type, status=status)

    @app.get("/api/crypto/tasks/{task_id}")
    def get_task(task_id: str):
        try:
            return SERVICE.get_task(task_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/tasks/{task_id}/retry")
    def retry_task(task_id: str):
        try:
            return SERVICE.retry_task(task_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.post("/api/crypto/tasks/{task_id}/resume")
    def resume_task(task_id: str):
        try:
            return SERVICE.resume_task(task_id)
        except KeyError as exc:
            return not_found_response(str(exc).strip("'"))

    @app.get("/api/crypto/risk/events")
    def list_risk_events():
        return SERVICE.list_risk_events()

    @app.post("/api/crypto/live/kill-switch")
    def set_kill_switch(payload: dict):
        try:
            return SERVICE.set_kill_switch(payload)
        except ValueError as exc:
            return bad_request_response(exc)

    @app.get("/api/crypto/workers")
    def list_workers():
        return SERVICE.list_workers()

    return app


def create_flask_blueprint() -> Blueprint:
    bp = Blueprint("crypto_api", __name__)

    from rdagent.crypto.data.availability import TimeSplitValidationError

    def json_error(exc: Exception, status: int = 400):
        if isinstance(exc, PermissionError):
            return (
                jsonify(
                    _error_payload(
                        str(exc),
                        suggestions=_permission_suggestions(str(exc)),
                        error_code="PERMISSION_DENIED",
                        retryable=False,
                    )
                ),
                403,
            )
        if isinstance(exc, requests.HTTPError):
            return (
                jsonify(
                    _error_payload(
                        str(exc),
                        suggestions=_http_error_suggestions(str(exc)),
                        error_code="UPSTREAM_HTTP_ERROR",
                        retryable=_retryable_from_exc(exc),
                    )
                ),
                400,
            )
        if isinstance(exc, TimeSplitValidationError):
            return (
                jsonify(
                    _error_payload(
                        str(exc),
                        errors=exc.errors,
                        suggestions=exc.suggestions,
                        error_code="TIME_SPLIT_VALIDATION_ERROR",
                        retryable=False,
                    )
                ),
                status,
            )
        return jsonify(_error_payload(str(exc), error_code="BAD_REQUEST", retryable=_retryable_from_exc(exc))), status

    @bp.get("/api/crypto/universe")
    def get_universe():
        return jsonify(SERVICE.universe())

    @bp.get("/api/crypto/health")
    def get_health():
        live_llm = str(request.args.get("live_llm", "")).lower() in {"1", "true", "yes"}
        return jsonify(SERVICE.health(live_llm=live_llm))

    @bp.get("/api/crypto/config/schema")
    def get_config_schema():
        return jsonify(config_schema())

    @bp.get("/api/crypto/config")
    def get_config():
        return jsonify(read_config())

    @bp.put("/api/crypto/config")
    def update_config():
        payload = request.get_json(force=True)
        result = write_config(payload.get("values", payload))
        if not result.get("valid", False):
            return jsonify(_error_payload("configuration validation failed", errors=result.get("errors"), suggestions=result.get("suggestions"), error_code="CONFIG_INVALID")), 400
        return jsonify(result)

    @bp.post("/api/crypto/config/validate")
    def validate_config():
        payload = request.get_json(force=True)
        return jsonify(validate_config_values(payload.get("values", payload)))

    @bp.post("/api/crypto/environment/verify")
    def run_environment_verify():
        return jsonify(verify_environment(request.get_json(force=True)))

    @bp.get("/api/crypto/environment/status")
    def get_environment_status():
        return jsonify(latest_environment_status())

    @bp.get("/api/crypto/markets")
    def list_markets():
        return jsonify(SERVICE.markets())

    @bp.post("/api/crypto/data/availability/probe")
    def probe_availability():
        try:
            return jsonify(SERVICE.probe_availability(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/data/availability")
    def list_availability():
        return jsonify(SERVICE.list_availability())

    @bp.get("/api/crypto/data/readiness")
    def list_readiness():
        return jsonify(SERVICE.list_readiness(dataset_id=request.args.get("dataset_id")))

    @bp.post("/api/crypto/data/backfills")
    def create_data_backfill():
        try:
            return jsonify(SERVICE.data_backfill(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.post("/api/crypto/data/backfill-plan")
    def create_data_backfill_plan():
        return jsonify(SERVICE.data_backfill_plan(request.get_json(force=True)))

    @bp.post("/api/crypto/data/download")
    def download_data():
        return jsonify(SERVICE.data_download(request.get_json(force=True)))

    @bp.post("/api/crypto/data/clean")
    def clean_data():
        return jsonify(SERVICE.data_clean(request.get_json(force=True)))

    @bp.get("/api/crypto/data/quality")
    def list_data_quality():
        return jsonify(SERVICE.list_data_quality(data_type=request.args.get("data_type")))

    @bp.get("/api/crypto/data/artifacts")
    def list_data_artifacts():
        return jsonify(SERVICE.list_data_artifacts(stage=request.args.get("stage")))

    @bp.get("/api/crypto/data/quality/visuals")
    def data_quality_visuals():
        return jsonify(SERVICE.data_quality_visuals())

    @bp.get("/api/crypto/data/coverage")
    def get_coverage():
        return jsonify(SERVICE.coverage(request.args.get("dataset_id")))

    @bp.get("/api/crypto/datasets")
    def list_datasets():
        return jsonify(SERVICE.list_datasets())

    @bp.post("/api/crypto/datasets")
    def create_dataset():
        try:
            return jsonify(SERVICE.create_dataset(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/datasets/<dataset_id>")
    def get_dataset(dataset_id: str):
        try:
            return jsonify(SERVICE.get_dataset(dataset_id))
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/datasets/<dataset_id>/derive")
    def derive_dataset(dataset_id: str):
        try:
            return jsonify(SERVICE.derive_dataset(dataset_id, request.get_json(force=True)))
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/datasets/<dataset_id>/materializations")
    def list_materializations(dataset_id: str):
        try:
            return jsonify(SERVICE.list_materializations(dataset_id))
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/datasets/<dataset_id>/materializations")
    def materialize_feature_label(dataset_id: str):
        payload = request.get_json(force=True)
        try:
            return jsonify(
                SERVICE.materialize_feature_label(
                    dataset_id,
                    materialization_type=payload["materialization_type"],
                    uri=payload["uri"],
                    columns=payload.get("columns") or [],
                    artifact_id=payload.get("artifact_id"),
                    metadata=payload.get("metadata"),
                )
            )
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/datasets/<dataset_id>/promote-cleaned")
    def promote_cleaned_dataset(dataset_id: str):
        try:
            return jsonify(SERVICE.promote_cleaned_dataset(dataset_id, request.get_json(force=True)))
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/data/snapshot-lineage/<dataset_id>")
    def snapshot_lineage(dataset_id: str):
        try:
            return jsonify(SERVICE.snapshot_lineage(dataset_id))
        except KeyError:
            return jsonify(_error_payload("Dataset not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/research-runs")
    def list_research_runs():
        return jsonify(SERVICE.list_research_runs(dataset_id=request.args.get("dataset_id"), status=request.args.get("status")))

    @bp.get("/api/crypto/research-runs/<research_run_id>")
    def get_research_run(research_run_id: str):
        try:
            return jsonify(SERVICE.get_research_run(research_run_id))
        except KeyError:
            return jsonify(_error_payload("Research run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/research-runs/<research_run_id>/events")
    def get_research_run_events(research_run_id: str):
        try:
            return jsonify(SERVICE.get_research_run_events(research_run_id))
        except KeyError:
            return jsonify(_error_payload("Research run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/research-runs")
    def create_research_run():
        try:
            return jsonify(SERVICE.create_research_run(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.post("/api/crypto/research-runs/<research_run_id>/resume")
    def resume_research_run(research_run_id: str):
        try:
            return jsonify(SERVICE.resume_research_run(research_run_id))
        except KeyError:
            return jsonify(_error_payload("Research run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/strategies")
    def list_strategies():
        return jsonify(SERVICE.list_strategies())

    @bp.post("/api/crypto/strategies")
    def create_strategy():
        return jsonify(SERVICE.register_strategy(request.get_json(force=True)))

    @bp.get("/api/crypto/model-runs")
    def list_model_runs():
        return jsonify(SERVICE.list_model_runs(dataset_id=request.args.get("dataset_id"), status=request.args.get("status")))

    @bp.post("/api/crypto/model-runs")
    def create_model_run():
        try:
            return jsonify(SERVICE.create_model_run(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/model-runs/<model_run_id>")
    def get_model_run(model_run_id: str):
        try:
            return jsonify(SERVICE.get_model_run(model_run_id))
        except KeyError:
            return jsonify(_error_payload("Model run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/model-runs/<model_run_id>/events")
    def get_model_run_events(model_run_id: str):
        try:
            return jsonify(SERVICE.get_model_run_events(model_run_id))
        except KeyError:
            return jsonify(_error_payload("Model run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/paper-jobs")
    def list_paper_jobs():
        return jsonify(SERVICE.list_paper_jobs(target_type=request.args.get("target_type"), status=request.args.get("status")))

    @bp.post("/api/crypto/paper-jobs")
    def create_paper_job():
        try:
            return jsonify(SERVICE.create_paper_job(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/paper-jobs/<paper_job_id>")
    def get_paper_job(paper_job_id: str):
        try:
            return jsonify(SERVICE.get_paper_job(paper_job_id))
        except KeyError:
            return jsonify(_error_payload("Paper job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/paper-jobs/<paper_job_id>/events")
    def get_paper_job_events(paper_job_id: str):
        try:
            return jsonify(SERVICE.get_paper_job_events(paper_job_id))
        except KeyError:
            return jsonify(_error_payload("Paper job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/artifacts/<owner_type>/<owner_id>")
    def get_artifacts(owner_type: str, owner_id: str):
        return jsonify(SERVICE.list_artifacts(owner_type=owner_type, owner_id=owner_id))

    @bp.get("/api/crypto/reports/<owner_type>/<owner_id>")
    def get_reports(owner_type: str, owner_id: str):
        return jsonify(SERVICE.list_reports(owner_type=owner_type, owner_id=owner_id))

    @bp.get("/api/crypto/analysis/factor/<run_id>")
    def analysis_factor(run_id: str):
        try:
            return jsonify(SERVICE.analysis_factor(run_id))
        except KeyError:
            return jsonify(_error_payload("Research run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/analysis/model/<run_id>")
    def analysis_model(run_id: str):
        try:
            return jsonify(SERVICE.analysis_model(run_id))
        except KeyError:
            return jsonify(_error_payload("Model run not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/analysis/strategy/<strategy_id>")
    def analysis_strategy(strategy_id: str):
        try:
            return jsonify(SERVICE.analysis_strategy(strategy_id))
        except KeyError:
            return jsonify(_error_payload("Strategy not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/analysis/execution/<plan_id>")
    def analysis_execution(plan_id: str):
        try:
            return jsonify(SERVICE.analysis_execution(plan_id))
        except KeyError:
            return jsonify(_error_payload("Execution plan not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/analysis/statistical/<owner_type>/<owner_id>")
    def analysis_statistical(owner_type: str, owner_id: str):
        try:
            return jsonify(SERVICE.analysis_statistical(owner_type, owner_id))
        except KeyError:
            return jsonify(_error_payload("Analysis object not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/factor-verifications/import")
    def import_factor_verification():
        try:
            return jsonify(SERVICE.import_factor_verification(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/factor-verifications")
    def list_factor_verifications():
        return jsonify(SERVICE.list_factor_verifications())

    @bp.get("/api/crypto/factor-verifications/<verification_id>")
    def get_factor_verification(verification_id: str):
        try:
            return jsonify(SERVICE.get_factor_verification(verification_id))
        except KeyError:
            return jsonify(_error_payload("Factor verification not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/analysis/factor-verification/<verification_id>")
    def analysis_factor_verification(verification_id: str):
        try:
            return jsonify(SERVICE.analysis_factor_verification(verification_id))
        except KeyError:
            return jsonify(_error_payload("Factor verification not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/comparisons")
    def create_comparison():
        return jsonify(SERVICE.create_comparison(request.get_json(force=True)))

    @bp.get("/api/crypto/comparisons")
    def list_comparisons():
        return jsonify(SERVICE.list_comparisons(comparison_type=request.args.get("comparison_type")))

    @bp.get("/api/crypto/comparisons/<comparison_id>")
    def get_comparison(comparison_id: str):
        try:
            return jsonify(SERVICE.get_comparison(comparison_id))
        except KeyError:
            return jsonify(_error_payload("Comparison not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/memos")
    def create_memo():
        return jsonify(SERVICE.create_memo(request.get_json(force=True)))

    @bp.get("/api/crypto/memos")
    def list_memos():
        return jsonify(SERVICE.list_memos(owner_type=request.args.get("owner_type"), owner_id=request.args.get("owner_id")))

    @bp.get("/api/crypto/memos/<memo_id>")
    def get_memo(memo_id: str):
        try:
            return jsonify(SERVICE.get_memo(memo_id))
        except KeyError:
            return jsonify(_error_payload("Memo not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/reviews")
    def create_review():
        return jsonify(SERVICE.create_review(request.get_json(force=True)))

    @bp.get("/api/crypto/reviews")
    def list_reviews():
        return jsonify(SERVICE.list_reviews(target_type=request.args.get("target_type"), target_id=request.args.get("target_id")))

    @bp.post("/api/crypto/shortlists")
    def create_shortlist():
        return jsonify(SERVICE.create_shortlist(request.get_json(force=True)))

    @bp.post("/api/crypto/research-sessions")
    def create_research_session():
        return jsonify(SERVICE.create_research_session(request.get_json(force=True)))

    @bp.get("/api/crypto/research-sessions/<session_id>")
    def get_research_session(session_id: str):
        try:
            return jsonify(SERVICE.get_research_session(session_id))
        except KeyError:
            return jsonify(_error_payload("Research session not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/experiment-templates")
    def create_experiment_template():
        return jsonify(SERVICE.create_experiment_template(request.get_json(force=True)))

    @bp.get("/api/crypto/experiment-templates")
    def list_experiment_templates():
        return jsonify(SERVICE.list_experiment_templates(template_type=request.args.get("template_type")))

    @bp.post("/api/crypto/research-preview")
    def create_research_preview():
        return jsonify(SERVICE.research_preview(request.get_json(force=True)))

    @bp.post("/api/crypto/factor-proposals")
    def create_factor_proposal():
        return jsonify(SERVICE.create_factor_proposal(request.get_json(force=True)))

    @bp.get("/api/crypto/factor-proposals")
    def list_factor_proposals():
        return jsonify(SERVICE.list_factor_proposals())

    @bp.post("/api/crypto/factor-orthogonalization")
    def factor_orthogonalization():
        return jsonify(SERVICE.factor_orthogonalization(request.get_json(force=True)))

    @bp.get("/api/crypto/backtests")
    def list_backtests():
        return jsonify(SERVICE.list_backtests(dataset_id=request.args.get("dataset_id"), strategy_id=request.args.get("strategy_id")))

    @bp.post("/api/crypto/backfills")
    def create_backfill():
        return jsonify(SERVICE.backfill(request.get_json(force=True)))

    @bp.post("/api/crypto/backtests")
    def create_backtest():
        return jsonify(SERVICE.run_backtest(request.get_json(force=True)))

    @bp.get("/api/crypto/backtests/<backtest_id>")
    def get_backtest(backtest_id: str):
        try:
            return jsonify(SERVICE.get_backtest(backtest_id))
        except KeyError:
            return jsonify(_error_payload("Backtest not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/execution-plans")
    def list_execution_plans():
        return jsonify(SERVICE.list_execution_plans())

    @bp.get("/api/crypto/execution-plans/<plan_id>")
    def get_execution_plan(plan_id: str):
        try:
            return jsonify(SERVICE.get_execution_plan(plan_id))
        except KeyError:
            return jsonify(_error_payload("Execution plan not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/paper-runs")
    def create_paper_run():
        return jsonify(SERVICE.create_run(request.get_json(force=True), mode="paper"))

    @bp.post("/api/crypto/testnet-runs")
    def create_testnet_run():
        return jsonify(SERVICE.create_run(request.get_json(force=True), mode="testnet"))

    @bp.post("/api/crypto/spot-demo-runs")
    def create_spot_demo_run():
        return jsonify(SERVICE.create_run(request.get_json(force=True), mode="spot_demo"))

    @bp.post("/api/crypto/spot-testnet-runs")
    def create_spot_testnet_run():
        return jsonify(SERVICE.create_run(request.get_json(force=True), mode="spot_testnet"))

    @bp.post("/api/crypto/live-runs")
    def create_live_run():
        return jsonify(SERVICE.create_run(request.get_json(force=True), mode="live"))

    @bp.get("/api/crypto/approvals")
    def list_approvals():
        return jsonify(SERVICE.list_approvals())

    @bp.post("/api/crypto/approvals/<approval_id>/approve")
    def approve(approval_id: str):
        try:
            return jsonify(SERVICE.approve(approval_id))
        except KeyError:
            return jsonify(_error_payload("Approval not found", error_code="NOT_FOUND", retryable=False)), 404
        except PermissionError as exc:
            return json_error(exc, status=403)

    @bp.post("/api/crypto/approvals/<approval_id>/reject")
    def reject_approval(approval_id: str):
        try:
            return jsonify(SERVICE.reject_approval(approval_id))
        except KeyError:
            return jsonify(_error_payload("Approval not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/orders")
    def list_orders():
        return jsonify(SERVICE.list_orders())

    @bp.post("/api/crypto/orders/<order_id>/cancel")
    def cancel_order(order_id: str):
        try:
            return jsonify(SERVICE.cancel_order(order_id))
        except KeyError:
            return jsonify(_error_payload("Order not found", error_code="NOT_FOUND", retryable=False)), 404
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/positions")
    def list_positions():
        return jsonify(SERVICE.list_positions())

    @bp.get("/api/crypto/tasks")
    def list_tasks():
        return jsonify(SERVICE.list_tasks(task_type=request.args.get("task_type"), status=request.args.get("status")))

    @bp.get("/api/crypto/tasks/<task_id>")
    def get_task(task_id: str):
        try:
            return jsonify(SERVICE.get_task(task_id))
        except KeyError:
            return jsonify(_error_payload("Task not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/tasks/<task_id>/retry")
    def retry_task(task_id: str):
        try:
            return jsonify(SERVICE.retry_task(task_id))
        except KeyError:
            return jsonify(_error_payload("Task not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/tasks/<task_id>/resume")
    def resume_task(task_id: str):
        try:
            return jsonify(SERVICE.resume_task(task_id))
        except KeyError:
            return jsonify(_error_payload("Task not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/risk/events")
    def list_risk_events():
        return jsonify(SERVICE.list_risk_events())

    @bp.post("/api/crypto/live/kill-switch")
    def set_kill_switch():
        try:
            return jsonify(SERVICE.set_kill_switch(request.get_json(force=True)))
        except ValueError as exc:
            return json_error(exc)

    @bp.get("/api/crypto/workers")
    def list_workers():
        return jsonify(SERVICE.list_workers())

    @bp.post("/api/crypto/idea-jobs")
    def create_idea_job():
        return jsonify(SERVICE.create_idea_job(request.get_json(force=True)))

    @bp.get("/api/crypto/idea-jobs")
    def list_idea_jobs():
        return jsonify(SERVICE.list_idea_jobs(status=request.args.get("status")))

    @bp.get("/api/crypto/idea-jobs/<idea_job_id>")
    def get_idea_job(idea_job_id: str):
        try:
            return jsonify(SERVICE.get_idea_job(idea_job_id))
        except KeyError:
            return jsonify(_error_payload("Idea job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/idea-jobs/<idea_job_id>/run")
    def run_idea_job(idea_job_id: str):
        try:
            return jsonify(SERVICE.run_idea_job(idea_job_id))
        except KeyError:
            return jsonify(_error_payload("Idea job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/idea-jobs/<idea_job_id>/candidates")
    def list_idea_candidates(idea_job_id: str):
        try:
            return jsonify(SERVICE.list_idea_candidates(idea_job_id))
        except KeyError:
            return jsonify(_error_payload("Idea job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/idea-jobs/<idea_job_id>/refresh")
    def refresh_idea_job(idea_job_id: str):
        try:
            return jsonify(SERVICE.refresh_idea_job(idea_job_id))
        except KeyError:
            return jsonify(_error_payload("Idea job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.get("/api/crypto/idea-jobs/<idea_job_id>/linked-runs")
    def list_idea_linked_runs(idea_job_id: str):
        try:
            return jsonify(SERVICE.list_idea_linked_runs(idea_job_id))
        except KeyError:
            return jsonify(_error_payload("Idea job not found", error_code="NOT_FOUND", retryable=False)), 404

    @bp.post("/api/crypto/idea-jobs/<idea_job_id>/candidates/<candidate_id>/promote")
    def promote_idea_candidate(idea_job_id: str, candidate_id: str):
        try:
            return jsonify(SERVICE.promote_idea_candidate(idea_job_id, candidate_id))
        except KeyError:
            return jsonify(_error_payload("Idea job or candidate not found", error_code="NOT_FOUND", retryable=False)), 404

    return bp
