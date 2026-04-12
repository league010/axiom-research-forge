from __future__ import annotations

import pandas as pd


def test_statistical_payloads_are_stable_and_json_ready():
    from rdagent.crypto.analysis.statistical import (
        acf_payload,
        adf_payload,
        arch_effect_payload,
        confidence_interval_payload,
        kpss_payload,
        ljung_box_payload,
        pacf_payload,
        qq_plot_payload,
        statistical_diagnostics,
        ttest_payload,
    )

    series = pd.Series([-0.02, -0.01, 0.0, 0.01, 0.02, 0.03])
    qq = qq_plot_payload(series)
    assert qq["status"] == "ok"
    assert len(qq["points"]) == len(series)
    assert qq["points"][0]["sample"] <= qq["points"][-1]["sample"]

    acf = acf_payload(series, max_lag=3)
    assert acf["values"][0] == 1.0
    assert acf["lags"] == [0, 1, 2, 3]

    pacf = pacf_payload(series, max_lag=3)
    assert len(pacf["values"]) == 4

    ci = confidence_interval_payload(series)
    assert ci["lower"] <= ci["mean"] <= ci["upper"]

    ttest = ttest_payload(series)
    assert "p_value" in ttest
    assert isinstance(ttest["significant"], bool)

    ljung = ljung_box_payload(series, max_lag=3)
    assert ljung["lag"] == 3
    assert "p_value" in ljung

    adf = adf_payload(series)
    assert "stationary" in adf

    kpss = kpss_payload(series)
    assert "stationary" in kpss

    arch = arch_effect_payload(series, nlags=3)
    assert arch["nlags"] == 3

    payload = statistical_diagnostics(series, max_lag=3)
    assert payload["qq_plot"]["points"]
    assert payload["acf"]["lags"]
    assert payload["pacf"]["lags"]
    assert "ljung_box" in payload
    assert "adf" in payload
    assert "kpss" in payload
    assert "arch_effect" in payload


def test_statistical_analysis_api_for_backtest(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.store.ensure_sample_market_data(periods=24 * 8 * 4, symbols=4)
    strategy = service.register_strategy(
        {
            "name": "Stat Strategy",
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
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())
    payload = client.get(f"/api/crypto/analysis/statistical/backtest/{backtest['backtest_id']}").json()
    assert payload["status"] == "ok"
    assert payload["qq_plot"]["points"]
    assert payload["confidence_interval"]["count"] > 0


def test_statistical_analysis_api_insufficient_data(crypto_test_dirs):
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    service.repo.append_record("backtests", {"backtest_id": "empty", "strategy_id": "s", "frequency": "15m", "signal_spec": {}, "metrics": {}})
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())
    payload = client.get("/api/crypto/analysis/statistical/backtest/empty").json()
    assert payload["status"] == "insufficient_data"
