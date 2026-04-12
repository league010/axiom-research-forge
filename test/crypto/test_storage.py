from __future__ import annotations

import json

import pytest

from rdagent.crypto.data.storage import LocalCryptoDataStore
from rdagent.crypto.service.storage import SqlMetadataStore


def test_sql_metadata_store_roundtrip(tmp_path):
    pytest.importorskip("sqlalchemy")
    store = SqlMetadataStore(f"sqlite:///{tmp_path / 'crypto_metadata.db'}")

    strategy = {
        "strategy_id": "strategy-1",
        "name": "SQL Strategy",
        "version": "v1",
        "signal_spec": {
            "family": "cross_sectional",
            "frequency": "15m",
            "required_inputs": ["bars"],
            "output_type": "score",
            "portfolio_mode": "market_neutral",
        },
        "code_path": "dummy.py",
        "status": "registered",
        "created_at": "2026-04-10T00:00:00Z",
        "metadata": {},
    }
    store.append_record("strategies", strategy)

    loaded = store.get_record("strategies", "strategy_id", "strategy-1")
    assert loaded["name"] == "SQL Strategy"

    updated = store.update_record("strategies", "strategy_id", "strategy-1", {"status": "archived"})
    assert updated["status"] == "archived"
    assert store.load_records("strategies")[0]["status"] == "archived"


def test_sql_metadata_store_uses_explicit_tables_and_legacy_backfill(tmp_path):
    pytest.importorskip("sqlalchemy")
    from sqlalchemy import insert

    from rdagent.crypto.service.repositories.sql import SqlMetadataRepository

    repo = SqlMetadataRepository(f"sqlite:///{tmp_path / 'crypto_metadata.db'}", dual_write=False)

    assert repo.has_explicit_namespace("datasets")
    assert "datasets" in repo.list_table_names()

    dataset = {
        "dataset_id": "dataset-1",
        "name": "Dataset One",
        "venue": "binance",
        "market_types": ["usdt_m_perp"],
        "symbols": ["BTCUSDT"],
        "data_types": ["bars"],
        "requested_range": {"start": "2026-01-01T00:00:00Z", "end": "2026-02-01T00:00:00Z"},
        "actual_range": {"start": "2026-01-01T00:00:00Z", "end": "2026-01-31T00:00:00Z"},
        "coverage_report": {},
        "status": "ready",
        "created_at": "2026-04-10T00:00:00Z",
        "metadata": {},
    }
    with repo.engine.begin() as connection:
        connection.execute(
            insert(repo.legacy_table).values(
                namespace="datasets",
                record_id="dataset-1",
                payload=json.dumps(dataset, ensure_ascii=False),
                created_at="2026-04-10T00:00:00Z",
                updated_at="2026-04-10T00:00:00Z",
            ),
        )

    loaded = repo.load_records("datasets")
    assert loaded[0]["dataset_id"] == "dataset-1"
    assert repo.count_rows("datasets", explicit=True) == 0
    assert repo.count_rows("datasets", explicit=False) == 1

    summary = repo.backfill_explicit_namespaces()
    assert summary["datasets"] == 1
    assert repo.count_rows("datasets", explicit=True) == 1
    assert repo.get_record("datasets", "dataset_id", "dataset-1")["name"] == "Dataset One"


def test_local_data_store_reuses_ready_implementation_snapshot():
    store = LocalCryptoDataStore()
    snapshot = store.refresh_implementation_source(debug=True, force=True)
    bars_path = snapshot / "bars_15m.parquet"
    before_mtime = bars_path.stat().st_mtime_ns

    with bars_path.open("rb") as _handle:
        reused = store.refresh_implementation_source(debug=True)

    assert reused == snapshot
    assert bars_path.stat().st_mtime_ns == before_mtime
