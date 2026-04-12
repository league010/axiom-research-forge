from __future__ import annotations

import pandas as pd


def test_tier_1_to_3_download_clean_quality_helpers(crypto_test_dirs):
    from rdagent.crypto.data.cleaning import clean_market_frame
    from rdagent.crypto.data.download import build_backfill_plan, clean_downloaded_data, download_tier_data
    from rdagent.crypto.data.storage import LocalCryptoDataStore

    class DummyAdapter:
        def get_klines(self, symbol, interval="15m", start_time=None, end_time=None):
            return pd.DataFrame(
                [
                    {"datetime": "2026-01-01T00:00:00Z", "symbol": symbol, "open": 1, "high": 2, "low": 1, "close": 1.5, "volume": 10, "quote_volume": 15, "trades": 1},
                    {"datetime": "2026-01-01T00:00:00Z", "symbol": symbol, "open": 1, "high": 2, "low": 1, "close": 1.5, "volume": 10, "quote_volume": 15, "trades": 1},
                ]
            )

        def get_funding_rates(self, symbol, start_time=None, end_time=None):
            return pd.DataFrame([{"datetime": "2026-01-01T00:00:00Z", "symbol": symbol, "funding_rate": 0.001}])

        def get_open_interest_history(self, symbol, period="15m"):
            return pd.DataFrame([{"datetime": "2026-01-01T00:00:00Z", "symbol": symbol, "open_interest": 100, "oi_value": 150}])

    payload = {
        "symbols": ["BTCUSDT"],
        "data_types": ["bars", "funding", "open_interest", "mark_price", "order_book_snapshot"],
        "start": "2026-01-01",
        "end": "2026-01-02",
    }
    plan = build_backfill_plan(payload)
    assert plan["tiers"] == [1, 2, 3]
    assert plan["warnings"]

    store = LocalCryptoDataStore()
    downloaded = download_tier_data(payload, adapter=DummyAdapter(), store=store)
    assert downloaded["status"] == "completed"
    assert any(item["data_type"] == "bars" and item["rows"] == 2 for item in downloaded["artifacts"])

    cleaned = clean_downloaded_data(payload, store=store)
    assert cleaned["status"] == "completed"
    bars_report = next(report for report in cleaned["quality_reports"] if report["data_type"] == "bars")
    assert bars_report["duplicate_rows"] == 1
    assert bars_report["cleaned_rows"] == 1

    dirty = pd.DataFrame([{"datetime": "bad", "symbol": "btcusdt", "open": 2, "high": 1, "low": 3, "close": 2, "volume": -1}])
    cleaned_frame, report = clean_market_frame(dirty, data_type="bars")
    assert cleaned_frame.empty
    assert report["invalid_row_count"] == 1


def test_data_lifecycle_service_and_api(crypto_test_dirs):
    import pandas as pd
    from fastapi.testclient import TestClient

    import rdagent.crypto.service.api as crypto_api
    from rdagent.crypto.service.platform import CryptoPlatformService

    service = CryptoPlatformService()
    crypto_api.SERVICE = service
    client = TestClient(crypto_api.create_fastapi_app())

    payload = {"symbols": ["BTCUSDT"], "data_types": ["order_book_snapshot"], "start": "2026-01-01", "end": "2026-01-02"}
    plan = client.post("/api/crypto/data/backfill-plan", json=payload).json()
    assert plan["warnings"]
    downloaded = client.post("/api/crypto/data/download", json={**payload, "plan_id": plan["plan_id"]}).json()
    assert downloaded["status"] == "completed"
    cleaned = client.post("/api/crypto/data/clean", json={**payload, "plan_id": plan["plan_id"]}).json()
    assert cleaned["quality_reports"]
    assert client.get("/api/crypto/data/quality").json()
    assert client.get("/api/crypto/data/artifacts").json()

    backtest_payload = {
        "symbols": ["BTCUSDT"],
        "data_types": ["bars", "funding", "open_interest"],
        "start": "2026-01-01",
        "end": "2026-01-02",
    }
    backtest_plan = client.post("/api/crypto/data/backfill-plan", json=backtest_payload).json()
    client.post("/api/crypto/data/download", json={**backtest_payload, "plan_id": backtest_plan["plan_id"]}).json()
    client.post("/api/crypto/data/clean", json={**backtest_payload, "plan_id": backtest_plan["plan_id"]}).json()

    bars = service.store.load_frame("cleaned_data", "cleaned_bars")
    start = pd.to_datetime(bars["datetime"], utc=True).min().isoformat()
    end = pd.to_datetime(bars["datetime"], utc=True).max().isoformat()
    dataset = service.create_dataset(
        {
            "name": "Lifecycle dataset",
            "market_types": ["usdt_m_perp"],
            "symbols": ["BTCUSDT"],
            "data_types": ["bars", "funding", "open_interest"],
            "start": start,
            "end": end,
        }
    )
    strategy = service.register_strategy(
        {
            "name": "Lifecycle Strategy",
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
    assert backtest["dataset_id"] == dataset["dataset_id"]
    assert "annualized_return_net" in backtest["metrics"]
