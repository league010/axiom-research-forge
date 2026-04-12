from __future__ import annotations


def test_research_setup_and_factor_lab_service_roundtrip(crypto_test_dirs):
    import pandas as pd

    from rdagent.crypto.data.availability import build_fallback_markets
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=3)
    bars = service.store.load_frame("market_data", "bars_15m")
    symbol = sorted(bars["symbol"].unique().tolist())[0]
    service.repo.save_records("markets", build_fallback_markets([symbol]))
    times = bars[bars["symbol"] == symbol]["datetime"].sort_values()
    dataset = service.create_dataset(
        {
            "name": "Research Setup Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": [symbol],
            "data_types": ["bars", "funding"],
            "start": pd.Timestamp(times.iloc[0]).isoformat(),
            "end": pd.Timestamp(times.iloc[-1]).isoformat(),
        }
    )
    materialization = service.materialize_feature_label(
        dataset["dataset_id"],
        materialization_type="feature",
        uri="file://features/example.parquet",
        columns=["ret_4", "vol_16"],
    )

    template = service.create_experiment_template(
        {
            "title": "Carry + Momentum",
            "template_type": "factor",
            "payload": {"loop_n": 6, "budget_mode": "balanced"},
        }
    )
    assert template["template_id"]
    assert service.list_experiment_templates("factor")[0]["template_id"] == template["template_id"]

    preview = service.research_preview(
        {
            "dataset_id": dataset["dataset_id"],
            "loop_n": 5,
            "budget_mode": "balanced",
            "max_llm_calls": 24,
        }
    )
    assert preview["dataset_id"] == dataset["dataset_id"]
    assert preview["estimated_llm_calls"] <= 24
    assert preview["dependencies"]["dataset_exists"] is True
    assert preview["dependencies"]["materializations"] is True
    assert materialization["materialization_id"]

    proposal = service.create_factor_proposal(
        {
            "idea_text": "Funding carry with short-term momentum confirmation",
            "source": "manual",
            "quality_score": 0.72,
        }
    )
    assert proposal["proposal_id"]
    listed = service.list_factor_proposals()
    assert listed[0]["proposal_id"] == proposal["proposal_id"]
    assert listed[0]["expression_tree"]["tokens"]

    orth = service.factor_orthogonalization(
        {
            "labels": ["carry", "momentum", "liquidity"],
            "vectors": [
                [0.11, 1.2, 0.23, 0.41],
                [0.09, 1.0, 0.35, 0.38],
                [0.04, 0.5, 0.12, 0.20],
            ],
        }
    )
    assert orth["status"] == "ok"
    assert len(orth["correlation_matrix"]) == 3
    assert len(orth["scree_points"]) == 3


def test_research_setup_and_factor_lab_api_roundtrip(crypto_test_dirs):
    import pandas as pd
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.data.availability import build_fallback_markets
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=2)
    bars = service.store.load_frame("market_data", "bars_15m")
    symbol = sorted(bars["symbol"].unique().tolist())[0]
    service.repo.save_records("markets", build_fallback_markets([symbol]))
    times = bars[bars["symbol"] == symbol]["datetime"].sort_values()
    dataset = service.create_dataset(
        {
            "name": "API Dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": [symbol],
            "data_types": ["bars"],
            "start": pd.Timestamp(times.iloc[0]).isoformat(),
            "end": pd.Timestamp(times.iloc[-1]).isoformat(),
        }
    )
    service.materialize_feature_label(
        dataset["dataset_id"],
        materialization_type="label",
        uri="file://labels/example.parquet",
        columns=["next_return"],
    )
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    template = client.post(
        "/api/crypto/experiment-templates",
        json={"title": "API Template", "template_type": "model", "payload": {"family": "factor_forecast"}},
    ).json()
    assert template["template_id"]
    listed = client.get("/api/crypto/experiment-templates", params={"template_type": "model"}).json()
    assert listed[0]["template_id"] == template["template_id"]

    preview = client.post(
        "/api/crypto/research-preview",
        json={"dataset_id": dataset["dataset_id"], "loop_n": 4, "budget_mode": "low", "max_llm_calls": 10},
    ).json()
    assert preview["dependencies"]["materializations"] is True

    proposal = client.post(
        "/api/crypto/factor-proposals",
        json={"symbolic_text": "zscore(funding_rate) * rank(ret_4 / vol_16)", "quality_score": 0.6},
    ).json()
    assert proposal["proposal_id"]
    proposals = client.get("/api/crypto/factor-proposals").json()
    assert proposals[0]["proposal_id"] == proposal["proposal_id"]

    orth = client.post(
        "/api/crypto/factor-orthogonalization",
        json={"vectors": [[0.1, 0.2, 0.3], [0.11, 0.22, 0.31]], "labels": ["f1", "f2"]},
    ).json()
    assert orth["status"] == "ok"
    assert len(orth["eigenvalues"]) == 2
