from __future__ import annotations

import pandas as pd


def test_service_register_backtest_and_paper_approval(crypto_test_dirs):
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 10 * 4, symbols=10)

    strategy = service.register_strategy(
        {
            "name": "Test Momentum",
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

    report = service.run_backtest({"strategy_id": strategy["strategy_id"]})
    assert report["strategy_id"] == strategy["strategy_id"]
    assert "annualized_return_net" in report["metrics"]

    async_task = service.run_backtest({"strategy_id": strategy["strategy_id"], "async": True})
    if async_task["status"] == "queued":
        async_task = service.execute_task(async_task["task_id"])
    assert async_task["status"] == "completed"
    assert async_task["result"]["strategy_id"] == strategy["strategy_id"]

    run_payload = service.create_run({"strategy_id": strategy["strategy_id"]}, mode="paper")
    approval = run_payload["approval"]
    assert approval["status"] == "pending"

    approved = service.approve(approval["approval_id"])
    assert approved["status"] == "approved"
    assert service.list_orders()
    assert service.list_positions()


def test_service_dataset_and_research_run_validation(crypto_test_dirs):
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 90 * 4, symbols=4)

    dataset = service.create_dataset(
        {
            "name": "BTC ETH research set",
            "market_types": ["usdt_m_perp", "spot"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding"],
            "start": "2026-01-01T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
        }
    )
    assert dataset["dataset_id"]
    assert dataset["actual_range"]["start"]

    research_run = service.create_research_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": dataset["actual_range"]["start"], "end": "2026-02-01T00:00:00Z"},
            "valid_range": {"start": "2026-02-03T00:00:00Z", "end": "2026-03-01T00:00:00Z"},
            "test_range": {"start": "2026-03-03T00:00:00Z", "end": "2026-03-20T00:00:00Z"},
            "embargo_days": 1,
            "market_types": ["spot", "usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding"],
            "loop_n": 3,
        }
    )
    assert research_run["status"] == "ready"
    assert research_run["market_types"] == ["usdt_m_perp"]
    assert research_run["warnings"]

    try:
        service.create_research_run(
            {
                "dataset_id": dataset["dataset_id"],
                "train_range": {"start": "2026-01-01T00:00:00Z", "end": "2026-02-01T00:00:00Z"},
                "valid_range": {"start": "2026-02-01T00:00:00Z", "end": "2026-03-01T00:00:00Z"},
                "test_range": {"start": "2026-03-03T00:00:00Z", "end": "2026-03-20T00:00:00Z"},
                "embargo_days": 1,
                "market_types": ["usdt_m_perp"],
                "symbols": ["BTCUSDT"],
                "data_types": ["bars"],
                "loop_n": 3,
            }
        )
    except ValueError as exc:
        assert "overlaps" in str(exc)
    else:
        raise AssertionError("overlapping research ranges should be rejected")


def test_service_model_runs_paper_jobs_and_resume_api(crypto_test_dirs):
    from fastapi.testclient import TestClient
    import pandas as pd

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.api import create_fastapi_app
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 90 * 4, symbols=4)

    dataset = service.create_dataset(
        {
            "name": "Model + Paper Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "start": "2026-01-01T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
        }
    )

    start = pd.Timestamp(dataset["actual_range"]["start"])
    train_start = start.isoformat()
    train_end = (start + pd.Timedelta(days=10)).isoformat()
    valid_start = (start + pd.Timedelta(days=12)).isoformat()
    valid_end = (start + pd.Timedelta(days=20)).isoformat()
    test_start = (start + pd.Timedelta(days=22)).isoformat()
    test_end = (start + pd.Timedelta(days=30)).isoformat()

    model_run = service.create_model_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "loop_n": 2,
        }
    )
    assert model_run["status"] == "ready"
    assert model_run["updated_at"]
    assert model_run["metadata"]["command"].startswith("python -m rdagent.app.cli crypto_quant")

    paper_file = crypto_test_dirs / "paper.pdf"
    paper_file.write_bytes(b"%PDF-1.4\n%test paper\n")
    paper_job = service.create_paper_job(
        {
            "target_type": "factor",
            "report_file_path": str(paper_file),
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
        }
    )
    assert paper_job["status"] == "ready"
    assert paper_job["updated_at"]
    assert paper_job["metadata"]["command"] == "rdagent crypto_factor"

    arxiv_job = service.create_paper_job(
        {
            "target_type": "model",
            "report_url": "https://arxiv.org/abs/2401.12345",
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
        }
    )
    assert arxiv_job["status"] == "ready"
    assert arxiv_job["metadata"]["command"] == "rdagent crypto_quant"

    research_run = service.create_research_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars", "funding"],
            "loop_n": 3,
        }
    )
    resumed = service.resume_research_run(research_run["research_run_id"])
    assert resumed["status"] == "queued"
    assert resumed["current_step"] == "resumed"
    assert resumed["metadata"]["resume_count"] == 1
    assert resumed["updated_at"]

    crypto_api.SERVICE = service
    client = TestClient(create_fastapi_app())

    api_model_runs = client.get(f"/api/crypto/model-runs?dataset_id={dataset['dataset_id']}").json()
    assert api_model_runs and api_model_runs[0]["model_run_id"] == model_run["model_run_id"]

    api_model_run = client.get(f"/api/crypto/model-runs/{model_run['model_run_id']}").json()
    assert api_model_run["model_run_id"] == model_run["model_run_id"]

    api_paper_jobs = client.get("/api/crypto/paper-jobs?target_type=factor").json()
    assert api_paper_jobs and api_paper_jobs[0]["paper_job_id"] == paper_job["paper_job_id"]

    api_paper_job = client.get(f"/api/crypto/paper-jobs/{paper_job['paper_job_id']}").json()
    assert api_paper_job["paper_job_id"] == paper_job["paper_job_id"]
    api_arxiv_job = client.get(f"/api/crypto/paper-jobs/{arxiv_job['paper_job_id']}").json()
    assert api_arxiv_job["paper_job_id"] == arxiv_job["paper_job_id"]
    assert api_arxiv_job["metadata"]["report_source"] == "https://arxiv.org/abs/2401.12345"

    api_resume = client.post(f"/api/crypto/research-runs/{research_run['research_run_id']}/resume").json()
    assert api_resume["status"] == "queued"
    assert api_resume["metadata"]["resume_count"] == 2
    research_events = client.get(f"/api/crypto/research-runs/{research_run['research_run_id']}/events").json()
    assert isinstance(research_events, list)
    assert any(event["event_type"] in {"run.created", "run.resumed"} for event in research_events)

    ui_model_response = client.post(
        "/api/crypto/model-runs",
        json={
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "name": "UI Model",
            "version": "v1",
            "family": "factor_forecast",
            "target": "next_return",
            "horizon": "1d",
            "feature_profile": "factor_plus_market",
            "budget_mode": "low",
            "note": "smoke",
        },
    )
    assert ui_model_response.status_code == 200
    assert ui_model_response.json()["metadata"]["family"] == "factor_forecast"

    ui_paper_response = client.post(
        "/api/crypto/paper-jobs",
        json={
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "target_type": "factor",
            "source_type": "url",
            "report_url": "https://arxiv.org/abs/2401.12345",
            "title": "UI Paper",
            "budget_mode": "low",
            "note": "smoke",
        },
    )
    assert ui_paper_response.status_code == 200
    assert ui_paper_response.json()["target_type"] == "factor"
    assert ui_paper_response.json()["metadata"]["source_type"] == "url"

    error_response = client.post(
        "/api/crypto/research-runs",
        json={
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": "2026-01-01T00:00:00Z", "end": "2026-02-01T00:00:00Z"},
            "valid_range": {"start": "2026-02-01T00:00:00Z", "end": "2026-03-01T00:00:00Z"},
            "test_range": {"start": "2026-03-03T00:00:00Z", "end": "2026-03-20T00:00:00Z"},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "loop_n": 3,
        },
    )
    assert error_response.status_code == 400
    error_body = error_response.json()
    assert "error" in error_body
    assert "errors" in error_body
    assert "suggestions" in error_body
    assert "error_code" in error_body
    assert "retryable" in error_body
    assert "trace_id" in error_body


def test_crypto_health_and_filtered_endpoints(crypto_test_dirs):
    from fastapi.testclient import TestClient

    from rdagent.crypto.data.availability import build_fallback_markets
    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.api import create_fastapi_app
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 30 * 4, symbols=4)
    service.repo.save_records("markets", build_fallback_markets(["COIN1USDT"]))
    strategy = service.register_strategy(
        {
            "name": "Filter Test",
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
    dataset = service.create_dataset(
        {
            "name": "Filter Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["COIN1USDT"],
            "data_types": ["bars", "funding"],
            "start": "2026-03-15T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
        }
    )
    service.run_backtest({"strategy_id": strategy["strategy_id"], "dataset_id": dataset["dataset_id"]})
    crypto_api.SERVICE = service
    app = create_fastapi_app()
    client = TestClient(app)

    health = client.get("/api/crypto/health").json()
    assert health["quota_safe"] is True
    assert "env" in health

    filtered_backtests = client.get(
        f"/api/crypto/backtests?dataset_id={dataset['dataset_id']}&strategy_id={strategy['strategy_id']}"
    ).json()
    assert filtered_backtests

    filtered_tasks = client.get("/api/crypto/tasks?status=queued").json()
    assert isinstance(filtered_tasks, list)


def test_execution_risk_and_task_governance_endpoints(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    class DummyQueue:
        def enqueue_task(self, queue_name, task_id):
            return True

        def dequeue_task(self, queue_name, timeout=1):
            return None

        def publish_worker_status(self, worker_name, payload, ttl_seconds=30):
            return None

        def load_worker_statuses(self):
            return []

        def queue_length(self, queue_name):
            return 0

    service = CryptoPlatformService(state_store=DummyQueue())
    service.store.ensure_sample_market_data(periods=24 * 20 * 4, symbols=4)
    strategy = service.register_strategy(
        {
            "name": "Governance Strategy",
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
    run = service.create_run({"strategy_id": strategy["strategy_id"]}, mode="paper")
    task = service._create_task("backtest", {"strategy_id": strategy["strategy_id"]})

    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    plans = client.get("/api/crypto/execution-plans").json()
    assert plans and plans[0]["plan_id"] == run["plan"]["plan_id"]
    assert client.get(f"/api/crypto/execution-plans/{run['plan']['plan_id']}").json()["plan_id"] == run["plan"]["plan_id"]

    dataset = service.create_dataset(
        {
            "name": "Governance Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "start": "2026-03-01T00:00:00Z",
            "end": "2026-03-05T00:00:00Z",
        }
    )
    readiness = client.get(f"/api/crypto/data/readiness?dataset_id={dataset['dataset_id']}").json()
    assert "summary" in readiness
    derived = client.post(f"/api/crypto/datasets/{dataset['dataset_id']}/derive", json={"name": "derived"}).json()
    assert derived["metadata"]["parent_dataset_id"] == dataset["dataset_id"]
    materialized = client.post(
        f"/api/crypto/datasets/{dataset['dataset_id']}/materializations",
        json={"materialization_type": "feature", "uri": "file://features.parquet", "columns": ["alpha"]},
    ).json()
    assert materialized["snapshot_id"] == dataset["dataset_id"]
    assert client.get(f"/api/crypto/datasets/{dataset['dataset_id']}/materializations").json()

    rejected = client.post(f"/api/crypto/approvals/{run['approval']['approval_id']}/reject").json()
    assert rejected["status"] == "rejected"

    retried = client.post(f"/api/crypto/tasks/{task['task_id']}/retry").json()
    assert retried["status"] == "queued"
    resumed = client.post(f"/api/crypto/tasks/{task['task_id']}/resume").json()
    assert resumed["status"] == "queued"

    kill = client.post("/api/crypto/live/kill-switch", json={"status": "manual_hold", "reason": "test"}).json()
    assert kill["status"] == "manual_hold"
    assert client.get("/api/crypto/risk/events").json()

    live_run = service.create_run({"strategy_id": strategy["strategy_id"]}, mode="live")
    blocked = client.post(f"/api/crypto/approvals/{live_run['approval']['approval_id']}/approve")
    assert blocked.status_code == 403
    assert blocked.json()["error_code"] == "PERMISSION_DENIED"

    order = service.repo.append_record(
        "orders",
        {
            "order_id": "cancel-me",
            "strategy_id": strategy["strategy_id"],
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 1.0,
            "order_type": "MARKET",
            "status": "created",
        },
    )
    canceled = client.post(f"/api/crypto/orders/{order['order_id']}/cancel").json()
    assert canceled["status"] == "cancel_requested"


def test_analysis_workbench_payloads_and_comparison_resolution(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 20 * 4, symbols=4)
    strategy = service.register_strategy(
        {
            "name": "Analysis Strategy",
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
    backtest = service.run_backtest({"strategy_id": strategy["strategy_id"]})
    paper_run = service.create_run({"strategy_id": strategy["strategy_id"]}, mode="paper")
    service.approve(paper_run["approval"]["approval_id"])
    dataset = service.create_dataset(
        {
            "name": "Analysis Workbench Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "start": "2026-03-01T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
        }
    )
    dataset_start = pd.Timestamp(dataset["actual_range"]["start"])
    train_start = dataset_start.isoformat()
    train_end = (dataset_start + pd.Timedelta(days=8)).isoformat()
    valid_start = (dataset_start + pd.Timedelta(days=10)).isoformat()
    valid_end = (dataset_start + pd.Timedelta(days=16)).isoformat()
    test_start = (dataset_start + pd.Timedelta(days=18)).isoformat()
    test_end = (dataset_start + pd.Timedelta(days=24)).isoformat()
    research_run = service.create_research_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding"],
            "loop_n": 2,
        }
    )
    model_run = service.create_model_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": train_start, "end": train_end},
            "valid_range": {"start": valid_start, "end": valid_end},
            "test_range": {"start": test_start, "end": test_end},
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "loop_n": 2,
        }
    )

    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    factor_payload = client.get(f"/api/crypto/analysis/factor/{research_run['research_run_id']}").json()
    assert factor_payload["summary_cards"]
    assert factor_payload["assistant_summary"]["confidence"] in {"weak", "mixed", "strong"}
    assert factor_payload["default_table_key"] in {"window_metrics", "backtest_leaderboard"}
    assert "linked_contexts" in factor_payload

    model_payload = client.get(f"/api/crypto/analysis/model/{model_run['model_run_id']}").json()
    assert model_payload["summary_cards"]
    assert model_payload["tables"]["model_peer_table"]["rows"]
    assert model_payload["assistant_summary"]["confidence"] in {"weak", "mixed", "strong"}
    assert model_payload["default_table_key"] in {"calibration_proxy", "model_peer_table"}

    strategy_payload = client.get(f"/api/crypto/analysis/strategy/{strategy['strategy_id']}").json()
    assert strategy_payload["summary_cards"]
    assert strategy_payload["tables"]["contributors"]["title"] == "Top Contributors"
    assert strategy_payload["assistant_summary"]["next_step"]
    assert strategy_payload["default_table_key"] in {"drawdown_episodes", "contributors"}

    statistical_payload = client.get(f"/api/crypto/analysis/statistical/backtest/{backtest['backtest_id']}").json()
    assert statistical_payload["summary_cards"]
    assert statistical_payload["tables"]["diagnostics"]["rows"]
    assert statistical_payload["assistant_summary"]["confidence"] in {"weak", "mixed", "strong"}
    assert statistical_payload["default_table_key"] == "diagnostics"

    execution_payload = client.get(f"/api/crypto/analysis/execution/{paper_run['plan']['plan_id']}").json()
    assert execution_payload["summary_cards"]
    assert execution_payload["tables"]["timeline"]["rows"]
    assert execution_payload["tables"]["lifecycle_buckets"]["rows"]
    assert execution_payload["assistant_summary"]["risk"]

    comparison = client.post(
        "/api/crypto/comparisons",
        json={
            "comparison_type": "mixed",
            "members": [
                {"id": backtest["backtest_id"], "type": "backtest"},
                {"id": strategy["strategy_id"], "type": "strategy"},
            ],
        },
    ).json()
    assert comparison["resolved_members"]
    assert "aligned_metrics" in comparison
    assert "winner_by_metric" in comparison
    assert "differences" in comparison

    listed = client.get("/api/crypto/comparisons").json()
    assert listed and listed[0]["comparison_id"] == comparison["comparison_id"]


def test_spot_testnet_plan_approve_query_and_cancel(crypto_test_dirs, monkeypatch):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.execution.adapters import SpotTestnetExecutionAdapter
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()

    monkeypatch.setattr(service, "_spot_testnet_reference_price", lambda symbol: 50000.0)

    def fake_request(self, method, path, params=None):
        if method == "POST" and path == "/v3/order":
            return {"orderId": 789, "status": "NEW", "price": "25000.0"}
        if method == "GET" and path == "/v3/order":
            return {"orderId": 789, "status": "NEW"}
        if method == "DELETE" and path == "/v3/order":
            return {"orderId": 789, "status": "CANCELED"}
        if path == "/v3/account":
            return {"balances": [{"asset": "USDT", "free": "1000", "locked": "0"}]}
        raise AssertionError((method, path))

    monkeypatch.setattr(SpotTestnetExecutionAdapter, "_request", fake_request)
    monkeypatch.setenv("BINANCE_SPOT_TESTNET_API_KEY", "key")
    monkeypatch.setenv("BINANCE_SPOT_TESTNET_API_SECRET", "secret")
    monkeypatch.setenv("CRYPTO_BINANCE_SPOT_TESTNET_REST_BASE", "https://testnet.binance.vision/api")

    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    created = client.post(
        "/api/crypto/spot-testnet-runs",
        json={"symbol": "BTCUSDT", "side": "BUY", "notional_usdt": 15, "price_multiplier": 0.5},
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["plan"]["mode"] == "spot_testnet"

    approved = client.post(f"/api/crypto/approvals/{payload['approval']['approval_id']}/approve")
    assert approved.status_code == 200
    orders = client.get("/api/crypto/orders").json()
    assert any(order["mode"] == "spot_testnet" for order in orders)
    target_order = next(order for order in orders if order["mode"] == "spot_testnet")
    assert target_order["status"] == "acknowledged"

    canceled = client.post(f"/api/crypto/orders/{target_order['order_id']}/cancel")
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"


def test_futures_testnet_plan_approve_query_and_cancel(crypto_test_dirs, monkeypatch):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.execution.adapters import TestnetExecutionAdapter
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()

    monkeypatch.setattr(service, "_futures_testnet_reference_price", lambda symbol: 70000.0)

    def fake_request(self, method, path, params=None):
        if method == "POST" and path == "/fapi/v1/order":
            return {"orderId": 987, "status": "NEW", "avgPrice": "69000.0"}
        if method == "GET" and path == "/fapi/v1/order":
            return {"orderId": 987, "status": "NEW"}
        if method == "DELETE" and path == "/fapi/v1/order":
            return {"orderId": 987, "status": "CANCELED"}
        if path == "/fapi/v2/positionRisk":
            return []
        raise AssertionError((method, path))

    monkeypatch.setattr(TestnetExecutionAdapter, "_request", fake_request)
    monkeypatch.setenv("BINANCE_TESTNET_API_KEY", "key")
    monkeypatch.setenv("BINANCE_TESTNET_API_SECRET", "secret")
    monkeypatch.setenv("CRYPTO_BINANCE_TESTNET_REST_BASE", "https://demo-fapi.binance.com")

    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    created = client.post(
        "/api/crypto/testnet-runs",
        json={"symbol": "BTCUSDT", "side": "BUY", "notional_usdt": 120, "price_multiplier": 0.98},
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["plan"]["mode"] == "testnet"
    assert payload["plan"]["strategy_id"] == "futures_testnet_minimal"

    approved = client.post(f"/api/crypto/approvals/{payload['approval']['approval_id']}/approve")
    assert approved.status_code == 200
    orders = client.get("/api/crypto/orders").json()
    assert any(order["mode"] == "testnet" and order["strategy_id"] == "futures_testnet_minimal" for order in orders)
    target_order = next(order for order in orders if order["mode"] == "testnet" and order["strategy_id"] == "futures_testnet_minimal")
    assert target_order["status"] == "acknowledged"

    canceled = client.post(f"/api/crypto/orders/{target_order['order_id']}/cancel")
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"


def test_async_model_and_paper_tasks_and_rate_limited_transition(crypto_test_dirs):
    import rdagent.crypto.service.api as crypto_api
    from fastapi.testclient import TestClient

    from rdagent.crypto.service.platform import CryptoPlatformService

    class DummyQueue:
        def enqueue_task(self, queue_name, task_id):
            return True

        def dequeue_task(self, queue_name, timeout=1):
            return None

        def publish_worker_status(self, worker_name, payload, ttl_seconds=30):
            return None

        def load_worker_statuses(self):
            return []

        def queue_length(self, queue_name):
            return 0

    service = CryptoPlatformService(state_store=DummyQueue())
    service.store.ensure_sample_market_data(periods=24 * 60 * 4, symbols=4)
    dataset = service.create_dataset(
        {
            "name": "Async dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "data_types": ["bars", "funding"],
            "start": "2026-02-01T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
        }
    )
    train_range = {"start": dataset["actual_range"]["start"], "end": "2026-02-20T00:00:00Z"}
    valid_range = {"start": "2026-02-22T00:00:00Z", "end": "2026-03-05T00:00:00Z"}
    test_range = {"start": "2026-03-07T00:00:00Z", "end": "2026-03-20T00:00:00Z"}

    queued_model = service.create_model_run(
        {
            "async": True,
            "dataset_id": dataset["dataset_id"],
            "train_range": train_range,
            "valid_range": valid_range,
            "test_range": test_range,
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "loop_n": 2,
        }
    )
    assert queued_model["status"] in {"queued", "completed"}
    assert len(service.list_model_runs()) == 1

    processed_model = (
        service.execute_task(queued_model["task_id"])
        if queued_model["status"] == "queued"
        else queued_model
    )
    assert processed_model["status"] == "completed"
    assert processed_model["result"]["status"] == "completed"
    assert len(service.list_model_runs()) == 1

    paper_file = crypto_test_dirs / "paper_async.pdf"
    paper_file.write_bytes(b"%PDF-1.4\n%async test\n")
    queued_paper = service.create_paper_job(
        {
            "async": True,
            "target_type": "model",
            "report_file_path": str(paper_file),
            "dataset_id": dataset["dataset_id"],
            "train_range": train_range,
            "valid_range": valid_range,
            "test_range": test_range,
            "embargo_days": 1,
        }
    )
    assert queued_paper["status"] in {"queued", "completed"}
    assert len(service.list_paper_jobs()) == 1
    processed_paper = (
        service.execute_task(queued_paper["task_id"])
        if queued_paper["status"] == "queued"
        else queued_paper
    )
    assert processed_paper["status"] == "completed"
    assert processed_paper["result"]["status"] == "completed"
    assert len(service.list_paper_jobs()) == 1

    original_research_run = service.create_research_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": train_range,
            "valid_range": valid_range,
            "test_range": test_range,
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "loop_n": 2,
        }
    )
    original_sync = service._sync_research_run

    def raise_rate_limit(_payload):
        raise RuntimeError("RateLimitError: hour allocated quota exceeded.")

    service._sync_research_run = raise_rate_limit
    queued_research = service._create_task(
        "research_run",
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": train_range,
            "valid_range": valid_range,
            "test_range": test_range,
            "embargo_days": 1,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "loop_n": 2,
            "research_run_id": original_research_run["research_run_id"],
            "_precreated": True,
        },
    )
    assert len(service.list_research_runs()) >= 1
    processed_research = (
        service.execute_task(queued_research["task_id"])
        if queued_research["status"] == "queued"
        else queued_research
    )
    assert processed_research["status"] == "rate_limited"
    assert service.get_research_run(original_research_run["research_run_id"])["status"] == "rate_limited"
    service._sync_research_run = original_sync

    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())
    assert client.get("/api/crypto/tasks?status=rate_limited").status_code == 200

    model_run_id = queued_model["payload"]["model_run_id"]
    paper_job_id = queued_paper["payload"]["paper_job_id"]
    model_events = client.get(f"/api/crypto/model-runs/{model_run_id}/events").json()
    paper_events = client.get(f"/api/crypto/paper-jobs/{paper_job_id}/events").json()
    assert isinstance(model_events, list) and model_events
    assert isinstance(paper_events, list) and paper_events

    model_artifacts = client.get(f"/api/crypto/artifacts/model_run/{model_run_id}").json()
    model_reports = client.get(f"/api/crypto/reports/model_run/{model_run_id}").json()
    paper_artifacts = client.get(f"/api/crypto/artifacts/paper_job/{paper_job_id}").json()
    paper_reports = client.get(f"/api/crypto/reports/paper_job/{paper_job_id}").json()
    assert any("run_result" == row.get("artifact_type") for row in model_artifacts)
    assert any("run_report" == row.get("artifact_type") for row in model_reports)
    assert any(row.get("artifact_type") in {"run_result", "paper_provenance"} for row in paper_artifacts)
    assert any("run_report" == row.get("artifact_type") for row in paper_reports)
