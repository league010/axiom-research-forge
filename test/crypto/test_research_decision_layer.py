from __future__ import annotations


def test_collaboration_contracts_and_service_roundtrip(crypto_test_dirs):
    from rdagent.crypto.contracts import ComparisonSet, ResearchMemo, ResearchSession, ReviewRecord, utc_now_iso
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    memo = service.create_memo({"owner_type": "research_run", "owner_id": "run1", "title": "Memo", "body_markdown": "Finding"})
    assert memo["memo_id"]
    assert ResearchMemo(**memo).to_dict()["title"] == "Memo"

    review = service.create_review({"target_type": "research_run", "target_id": "run1", "review_state": "approved", "comment": "ok"})
    assert ReviewRecord(**review).review_state == "approved"
    assert service.list_reviews(target_type="research_run", target_id="run1")

    comparison = service.create_comparison({"comparison_type": "run", "members": [{"id": "run1"}, {"id": "run2"}]})
    assert ComparisonSet(**comparison).metrics["member_count"] == 2

    shortlist = service.create_shortlist({"target_type": "research_run", "target_id": "run1", "reason": "good"})
    assert shortlist["status"] == "shortlisted"

    session = service.create_research_session({"title": "Session", "run_ids": ["run1"], "memo_ids": [memo["memo_id"]]})
    assert ResearchSession(**session).title == "Session"
    assert service.get_research_session(session["session_id"])["run_ids"] == ["run1"]
    assert utc_now_iso().endswith("Z")


def test_decision_and_analysis_api_endpoints(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 10 * 4, symbols=4)
    dataset = service.create_dataset(
        {
            "name": "Decision Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "start": "2026-03-01T00:00:00Z",
            "end": "2026-03-05T00:00:00Z",
        }
    )
    research = service.create_research_run(
        {
            "dataset_id": dataset["dataset_id"],
            "train_range": {"start": dataset["actual_range"]["start"], "end": "2026-03-02T00:00:00Z"},
            "valid_range": {"start": "2026-03-03T00:00:00Z", "end": "2026-03-04T00:00:00Z"},
            "test_range": {"start": "2026-03-04T12:00:00Z", "end": "2026-03-05T00:00:00Z"},
            "embargo_days": 0,
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars"],
            "loop_n": 1,
        }
    )
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    assert client.get(f"/api/crypto/analysis/factor/{research['research_run_id']}").status_code == 200
    assert client.get(f"/api/crypto/data/snapshot-lineage/{dataset['dataset_id']}").json()["nodes"]
    memo = client.post("/api/crypto/memos", json={"owner_type": "research_run", "owner_id": research["research_run_id"], "title": "Decision"}).json()
    assert client.get(f"/api/crypto/memos/{memo['memo_id']}").json()["title"] == "Decision"
    assert client.get("/api/crypto/memos?owner_type=research_run").json()
    review = client.post("/api/crypto/reviews", json={"target_type": "research_run", "target_id": research["research_run_id"], "review_state": "reviewed"}).json()
    assert review["review_state"] == "reviewed"
    assert client.get("/api/crypto/reviews?target_type=research_run").json()
    comparison = client.post("/api/crypto/comparisons", json={"comparison_type": "run", "members": [{"id": research["research_run_id"]}]}).json()
    assert client.get(f"/api/crypto/comparisons/{comparison['comparison_id']}").json()["comparison_type"] == "run"
    assert client.post("/api/crypto/shortlists", json={"target_type": "research_run", "target_id": research["research_run_id"]}).json()["status"] == "shortlisted"
    session = client.post("/api/crypto/research-sessions", json={"title": "Decision Session", "run_ids": [research["research_run_id"]]}).json()
    assert client.get(f"/api/crypto/research-sessions/{session['session_id']}").json()["title"] == "Decision Session"
