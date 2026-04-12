from __future__ import annotations

from pathlib import Path


def test_crypto_research_os_end_to_end_smoke(crypto_test_dirs: Path):
    from rdagent.crypto.data.availability import build_fallback_markets
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 20 * 4, symbols=4)
    sample_bars = service.store.load_frame("market_data", "bars_15m")
    symbol = sorted(sample_bars["symbol"].unique().tolist())[0]
    service.repo.save_records("markets", build_fallback_markets([symbol]))
    sample_times = sample_bars[sample_bars["symbol"] == symbol]["datetime"].sort_values()
    start_ts = sample_times.iloc[0]
    end_ts = sample_times.iloc[-1]
    train_end = sample_times.iloc[len(sample_times) // 3]
    valid_start = sample_times.iloc[len(sample_times) // 3 + 4]
    valid_end = sample_times.iloc[(len(sample_times) * 2) // 3]
    test_start = sample_times.iloc[(len(sample_times) * 2) // 3 + 4]

    data_payload = {
        "market_types": ["usdt_m_perp"],
        "symbols": [symbol],
        "data_types": ["bars", "funding", "open_interest"],
        "start": start_ts.isoformat(),
        "end": end_ts.isoformat(),
        "async": False,
    }
    plan = service.data_backfill_plan(data_payload)
    assert plan["chunks"]
    service.data_download({**data_payload, "plan_id": plan["plan_id"]})
    cleaned = service.data_clean({"data_types": data_payload["data_types"], "plan_id": plan["plan_id"]})
    assert cleaned["quality_reports"]

    dataset = service.create_dataset({**data_payload, "name": "E2E Dataset"})
    promoted = service.promote_cleaned_dataset(dataset["dataset_id"], {"name": "E2E Cleaned Dataset"})
    assert promoted["metadata"]["parent_dataset_id"] == dataset["dataset_id"]
    template = service.create_experiment_template(
        {
            "title": "E2E Research Template",
            "template_type": "research",
            "payload": {"loop_n": 4, "budget_mode": "balanced", "max_llm_calls": 18},
        }
    )
    assert template["template_id"]
    preview = service.research_preview(
        {
            "dataset_id": dataset["dataset_id"],
            "loop_n": 4,
            "budget_mode": "balanced",
            "max_llm_calls": 18,
        }
    )
    assert preview["dependencies"]["dataset_exists"] is True

    train = {"start": dataset["actual_range"]["start"], "end": train_end.isoformat()}
    valid = {"start": valid_start.isoformat(), "end": valid_end.isoformat()}
    test = {"start": test_start.isoformat(), "end": dataset["actual_range"]["end"]}
    run_payload = {
        "dataset_id": dataset["dataset_id"],
        "train_range": train,
        "valid_range": valid,
        "test_range": test,
        "embargo_days": 0,
        "market_types": ["usdt_m_perp"],
        "symbols": [symbol],
        "data_types": ["bars"],
        "loop_n": 1,
    }
    research = service.create_research_run(run_payload)
    model = service.create_model_run({**run_payload, "name": "E2E Model", "family": "factor_forecast"})
    paper_file = crypto_test_dirs / "e2e_paper.pdf"
    paper_file.write_bytes(b"%PDF-1.4\n%e2e paper\n")
    paper = service.create_paper_job(
        {
            "target_type": "factor",
            "report_file_path": str(paper_file),
            "dataset_id": dataset["dataset_id"],
            "train_range": train,
            "valid_range": valid,
            "test_range": test,
            "embargo_days": 0,
        }
    )
    assert research["research_run_id"]
    assert model["model_run_id"]
    assert paper["paper_job_id"]
    proposal = service.create_factor_proposal(
        {
            "idea_text": "Funding carry plus momentum confirmation.",
            "quality_score": 0.7,
        }
    )
    orth = service.factor_orthogonalization(
        {
            "labels": ["carry", "momentum"],
            "vectors": [[0.1, 1.2, 0.3], [0.08, 0.9, 0.25]],
        }
    )
    assert proposal["proposal_id"]
    assert orth["status"] == "ok"

    strategy = service.register_strategy(
        {
            "name": "E2E Momentum Carry",
            "version": "v1",
            "signal_spec": {
                "family": "cross_sectional",
                "frequency": "15m",
                "required_inputs": ["bars", "funding", "open_interest"],
                "output_type": "score",
                "portfolio_mode": "market_neutral",
            },
        }
    )
    backtest = service.run_backtest({"strategy_id": strategy["strategy_id"], "dataset_id": dataset["dataset_id"]})
    stats = service.analysis_statistical("backtest", backtest["backtest_id"])
    assert stats["status"] == "ok"
    assert stats["ljung_box"]["status"] == "ok"
    assert stats["adf"]["status"] == "ok"

    execution = service.create_run({"strategy_id": strategy["strategy_id"], "dataset_id": dataset["dataset_id"]}, mode="paper")
    approval = service.approve(execution["approval"]["approval_id"])
    assert approval["status"] == "approved"
    assert service.list_orders()
    assert service.list_reports("execution_plan", execution["plan"]["plan_id"])

    comparison = service.create_comparison(
        {
            "comparison_type": "e2e",
            "members": [
                {"id": research["research_run_id"], "type": "research_run"},
                {"id": model["model_run_id"], "type": "model_run"},
                {"id": backtest["backtest_id"], "type": "backtest"},
            ],
        }
    )
    memo = service.create_memo(
        {
            "owner_type": "comparison",
            "owner_id": comparison["comparison_id"],
            "title": "E2E decision memo",
            "body_markdown": "End-to-end smoke completed.",
        }
    )
    assert memo["memo_id"]
    idea_job = service.create_idea_job(
        {
            "idea_text": "Carry and momentum residual blend for perpetuals.",
            "target_type": "factor",
            "dataset_id": dataset["dataset_id"],
            "execution_mode": "real_rdloop",
            "loop_n": 1,
        }
    )
    idea_result = service.run_idea_job(idea_job["idea_job_id"])
    assert idea_result["best_candidate"]["linked_object_id"]
    idea_task = service.list_tasks(task_type="research_run")[0]
    service.execute_task(idea_task["task_id"])
    idea_refresh = service.refresh_idea_job(idea_job["idea_job_id"])
    assert idea_refresh["linked_runs"]
    assert idea_refresh["candidates"][0]["metrics"]["linked_task_status"] == "completed"
    session = service.create_research_session(
        {
            "title": "E2E Research Session",
            "snapshot_ids": [dataset["dataset_id"], promoted["dataset_id"]],
            "run_ids": [research["research_run_id"]],
            "model_ids": [model["model_run_id"]],
            "memo_ids": [memo["memo_id"]],
        }
    )
    assert session["status"] == "active"
