from __future__ import annotations

import pytest

from rdagent.crypto.data.backfill_jobs import create_backfill_job, mark_chunk
from rdagent.crypto.data.readiness import readiness_from_availability
from rdagent.crypto.data.snapshot_storage import assert_snapshot_mutable, derive_snapshot_version, freeze_snapshot, materialization_record
from rdagent.crypto.service.repositories.base import EXPLICIT_NAMESPACES


def test_readiness_backfill_snapshot_and_materialization_helpers():
    availability = {
        "availability_id": "usdt_m_perp:BTCUSDT:bars",
        "venue": "binance",
        "market_type": "usdt_m_perp",
        "symbol": "BTCUSDT",
        "data_type": "bars",
        "coverage_pct": 1.0,
        "supported": True,
    }
    readiness = readiness_from_availability(availability, downloaded=True, validated=True)
    assert readiness["state"] == "validated"
    assert readiness["maturity_tier"] == 1

    job = create_backfill_job({"symbols": ["BTCUSDT"], "data_types": ["bars"], "start": "2026-01-01", "end": "2026-01-03"})
    assert job["progress"]["total"] >= 1
    completed = mark_chunk(job, job["chunks"][0]["chunk_id"], "completed")
    assert completed["progress"]["completed"] == 1

    snapshot = {"dataset_id": "ds1", "status": "ready", "metadata": {}}
    frozen = freeze_snapshot(snapshot)
    with pytest.raises(ValueError):
        assert_snapshot_mutable(frozen)
    derived = derive_snapshot_version(frozen, {"name": "derived"})
    assert derived["metadata"]["parent_dataset_id"] == "ds1"

    materialized = materialization_record(snapshot_id="ds1", materialization_type="feature", uri="file://features.parquet", columns=["f1"])
    assert materialized["snapshot_id"] == "ds1"


def test_explicit_namespaces_cover_full_rpd_core_tables():
    for namespace in [
        "datasets",
        "research_runs",
        "model_runs",
        "paper_jobs",
        "backtests",
        "strategies",
        "tasks",
        "execution_plans",
        "approvals",
        "orders",
        "order_events",
        "positions",
        "risk_events",
        "artifact_manifests",
        "event_records",
    ]:
        assert namespace in EXPLICIT_NAMESPACES
