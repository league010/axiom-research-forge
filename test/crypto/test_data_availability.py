from __future__ import annotations

import pandas as pd
import pytest

from rdagent.crypto.data.availability import (
    build_coverage_report,
    build_fallback_markets,
    compute_availability,
    validate_research_market_support,
    validate_time_splits,
)


def _instrument(market_type: str = "usdt_m_perp") -> dict:
    return next(item for item in build_fallback_markets(["BTCUSDT"]) if item["market_type"] == market_type)


def test_availability_respects_30_day_open_interest_limit():
    now = pd.Timestamp("2026-04-11T00:00:00Z")
    record = compute_availability(
        _instrument(),
        "open_interest",
        "2025-04-11T00:00:00Z",
        "2026-04-11T00:00:00Z",
        now=now,
    )

    assert record["max_history_days"] == 30
    assert record["source_limit_reason"] == "futures_open_interest_statistics_recent_30_days"
    assert record["available_start"].startswith("2026-03-12")
    assert record["coverage_pct"] < 0.09
    assert record["missing_ranges"]


def test_availability_marks_spot_funding_unsupported():
    record = compute_availability(
        _instrument("spot"),
        "funding",
        "2026-01-01T00:00:00Z",
        "2026-02-01T00:00:00Z",
    )

    assert record["supported"] is False
    assert record["coverage_pct"] == 0.0
    assert record["source_limit_reason"] == "unsupported_for_spot"


def test_order_book_snapshot_has_empty_historical_window():
    now = pd.Timestamp("2026-04-11T00:00:00Z")
    record = compute_availability(
        _instrument(),
        "order_book_snapshot",
        "2026-04-01T00:00:00Z",
        "2026-04-11T00:00:00Z",
        now=now,
    )

    assert record["max_history_days"] == 0
    assert record["available_start"] == record["available_end"]
    assert record["source_limit_reason"] == "rest_order_book_current_snapshot_only"


def test_coverage_report_uses_common_available_intersection():
    now = pd.Timestamp("2026-04-11T00:00:00Z")
    rows = [
        compute_availability(_instrument(), "bars", "2025-04-11T00:00:00Z", "2026-04-11T00:00:00Z", now=now),
        compute_availability(
            _instrument(),
            "open_interest",
            "2025-04-11T00:00:00Z",
            "2026-04-11T00:00:00Z",
            now=now,
        ),
    ]
    report = build_coverage_report(rows, "2025-04-11T00:00:00Z", "2026-04-11T00:00:00Z")

    assert report["actual_range"]["start"].startswith("2026-03-12")
    assert report["actual_range"]["end"].startswith("2026-04-11")
    assert report["warnings"]


def test_time_split_rejects_overlap_and_embargo_violation():
    with pytest.raises(ValueError) as exc:
        validate_time_splits(
            {"start": "2026-01-01", "end": "2026-02-01"},
            {"start": "2026-02-01", "end": "2026-03-01"},
            {"start": "2026-03-02", "end": "2026-04-01"},
            embargo_days=1,
        )

    assert "train_range overlaps validation_range" in str(exc.value)


def test_time_split_accepts_non_overlapping_ranges():
    validate_time_splits(
        {"start": "2026-01-01", "end": "2026-02-01"},
        {"start": "2026-02-03", "end": "2026-03-01"},
        {"start": "2026-03-03", "end": "2026-04-01"},
        embargo_days=1,
    )


def test_research_market_support_excludes_spot_but_requires_perpetual():
    supported, warnings = validate_research_market_support(["spot", "usdt_m_perp"])
    assert supported == ["usdt_m_perp"]
    assert warnings

    with pytest.raises(ValueError):
        validate_research_market_support(["spot"])
