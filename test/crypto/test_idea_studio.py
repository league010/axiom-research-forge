from __future__ import annotations


def test_idea_job_generates_candidates_and_shortlist(crypto_test_dirs):
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=4)
    job = service.create_idea_job(
        {
            "idea_text": "Use funding carry and momentum to rank overheated perpetual contracts.",
            "target_type": "factor",
            "objective": "rank_ic",
            "loop_n": 3,
        }
    )
    result = service.run_idea_job(job["idea_job_id"])
    assert result["job"]["status"] == "completed"
    assert len(result["candidates"]) == 3
    assert result["best_candidate"]["candidate_id"] == result["job"]["best_candidate_id"]
    assert service.list_idea_candidates(job["idea_job_id"])
    promoted = service.promote_idea_candidate(job["idea_job_id"], result["best_candidate"]["candidate_id"])
    assert promoted["status"] == "promoted"


def test_idea_studio_api_roundtrip(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())
    job = client.post(
        "/api/crypto/idea-jobs",
        json={"idea_text": "Mean reversion after liquidation spikes.", "target_type": "strategy", "objective": "sharpe", "loop_n": 2},
    ).json()
    assert job["idea_job_id"]
    assert client.get("/api/crypto/idea-jobs").json()
    result = client.post(f"/api/crypto/idea-jobs/{job['idea_job_id']}/run").json()
    assert result["best_candidate"]
    candidates = client.get(f"/api/crypto/idea-jobs/{job['idea_job_id']}/candidates").json()
    assert candidates
    refreshed = client.post(f"/api/crypto/idea-jobs/{job['idea_job_id']}/refresh").json()
    assert refreshed["job"]["idea_job_id"] == job["idea_job_id"]
    linked_runs = client.get(f"/api/crypto/idea-jobs/{job['idea_job_id']}/linked-runs").json()
    assert isinstance(linked_runs, list)
    promoted = client.post(f"/api/crypto/idea-jobs/{job['idea_job_id']}/candidates/{candidates[0]['candidate_id']}/promote").json()
    assert promoted["status"] == "promoted"


def test_idea_real_rdloop_factor_and_model_link_tasks(crypto_test_dirs):
    import pandas as pd

    from rdagent.crypto.data.availability import build_fallback_markets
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
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=2)
    bars = service.store.load_frame("market_data", "bars_15m")
    symbol = sorted(bars["symbol"].unique())[0]
    service.repo.save_records("markets", build_fallback_markets([symbol]))
    times = bars[bars["symbol"] == symbol]["datetime"].sort_values()
    dataset = service.create_dataset(
        {
            "name": "Idea RDLoop Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": [symbol],
            "data_types": ["bars"],
            "start": pd.Timestamp(times.iloc[0]).isoformat(),
            "end": pd.Timestamp(times.iloc[-1]).isoformat(),
        }
    )

    factor_job = service.create_idea_job(
        {
            "idea_text": "Funding carry with short-term momentum confirmation.",
            "target_type": "factor",
            "dataset_id": dataset["dataset_id"],
            "execution_mode": "real_rdloop",
            "loop_n": 1,
        }
    )
    factor_result = service.run_idea_job(factor_job["idea_job_id"])
    factor_candidate = factor_result["best_candidate"]
    assert factor_candidate["linked_object_type"] == "research_run"
    assert factor_candidate["linked_object_id"]
    assert factor_candidate["metrics"]["linked_task_status"] in {"queued", "completed"}

    model_job = service.create_idea_job(
        {
            "idea_text": "Predict next return using carry, momentum and liquidity state.",
            "target_type": "model",
            "dataset_id": dataset["dataset_id"],
            "execution_mode": "real_rdloop",
            "loop_n": 1,
        }
    )
    model_result = service.run_idea_job(model_job["idea_job_id"])
    model_candidate = model_result["best_candidate"]
    assert model_candidate["linked_object_type"] == "model_run"
    assert model_candidate["linked_object_id"]
    assert model_candidate["metrics"]["linked_task_status"] in {"queued", "completed"}


def test_idea_refresh_and_linked_run_payloads(crypto_test_dirs):
    import pandas as pd

    from rdagent.crypto.data.availability import build_fallback_markets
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
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=2)
    bars = service.store.load_frame("market_data", "bars_15m")
    symbol = sorted(bars["symbol"].unique())[0]
    service.repo.save_records("markets", build_fallback_markets([symbol]))
    times = bars[bars["symbol"] == symbol]["datetime"].sort_values()
    dataset = service.create_dataset(
        {
            "name": "Idea Refresh Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": [symbol],
            "data_types": ["bars"],
            "start": pd.Timestamp(times.iloc[0]).isoformat(),
            "end": pd.Timestamp(times.iloc[-1]).isoformat(),
        }
    )
    job = service.create_idea_job(
        {
            "idea_text": "Carry plus momentum residual blend.",
            "target_type": "factor",
            "dataset_id": dataset["dataset_id"],
            "execution_mode": "real_rdloop",
            "loop_n": 1,
        }
    )
    result = service.run_idea_job(job["idea_job_id"])
    candidate = result["best_candidate"]
    run_id = candidate["linked_object_id"]
    service.execute_task(service.list_tasks(task_type="research_run")[0]["task_id"])

    refreshed = service.refresh_idea_job(job["idea_job_id"])
    assert refreshed["job"]["best_candidate_id"] == candidate["candidate_id"]
    assert refreshed["candidates"][0]["metrics"]["linked_task_status"] == "completed"

    linked_runs = service.list_idea_linked_runs(job["idea_job_id"])
    assert linked_runs
    assert linked_runs[0]["linked_object_id"] == run_id
    assert linked_runs[0]["artifacts"]
    assert linked_runs[0]["target_workspace"] == "factor"
