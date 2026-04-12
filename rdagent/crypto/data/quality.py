from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.contracts import utc_now_iso
from rdagent.crypto.data.readiness import maturity_tier


EXPECTED_FREQUENCIES = {
    "bars": "15min",
    "mark_price": "15min",
    "premium_index": "15min",
    "funding": "8h",
    "open_interest": "15min",
    "long_short_ratio": "5min",
    "taker_buy_sell": "5min",
    "agg_trades": None,
    "order_book_snapshot": None,
    "liquidation": None,
}


def quality_report(
    *,
    data_type: str,
    raw_rows: int,
    cleaned: pd.DataFrame,
    duplicate_rows: int = 0,
    invalid_rows: list[dict[str, Any]] | None = None,
    missing_segments: list[dict[str, Any]] | None = None,
    source: str = "local",
) -> dict[str, Any]:
    invalid_rows = invalid_rows or []
    missing_segments = missing_segments or []
    symbols = sorted(cleaned["symbol"].dropna().astype(str).unique().tolist()) if "symbol" in cleaned.columns and not cleaned.empty else []
    return {
        "quality_id": f"{data_type}:{pd.Timestamp.utcnow().value}",
        "data_type": data_type,
        "maturity_tier": maturity_tier(data_type),
        "source": source,
        "raw_rows": int(raw_rows),
        "cleaned_rows": int(len(cleaned)),
        "duplicate_rows": int(duplicate_rows),
        "invalid_rows": invalid_rows[:100],
        "invalid_row_count": len(invalid_rows),
        "missing_segments": missing_segments[:200],
        "missing_segment_count": len(missing_segments),
        "symbols": symbols,
        "status": "validated" if not invalid_rows else "warning",
        "created_at": utc_now_iso(),
    }


def detect_missing_segments(frame: pd.DataFrame, *, data_type: str) -> list[dict[str, Any]]:
    freq = EXPECTED_FREQUENCIES.get(data_type)
    if not freq or frame.empty or not {"datetime", "symbol"}.issubset(frame.columns):
        return []
    missing: list[dict[str, Any]] = []
    data = frame.copy()
    data["datetime"] = pd.to_datetime(data["datetime"], utc=True)
    expected_delta = pd.Timedelta(freq)
    for symbol, part in data.groupby("symbol"):
        times = part["datetime"].drop_duplicates().sort_values()
        gaps = times.diff()
        for idx, gap in gaps.items():
            if pd.notna(gap) and gap > expected_delta * 1.5:
                end = times.loc[idx]
                missing.append(
                    {
                        "symbol": symbol,
                        "start": (end - gap + expected_delta).isoformat(),
                        "end": (end - expected_delta).isoformat(),
                        "gap": str(gap),
                    }
                )
    return missing
