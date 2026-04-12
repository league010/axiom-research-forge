from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.data.quality import detect_missing_segments, quality_report


NUMERIC_COLUMNS = {
    "bars": ["open", "high", "low", "close", "volume", "quote_volume", "trades"],
    "funding": ["funding_rate"],
    "open_interest": ["open_interest", "oi_value"],
    "mark_price": ["open", "high", "low", "close"],
    "premium_index": ["open", "high", "low", "close"],
    "agg_trades": ["price", "quantity"],
    "long_short_ratio": ["long_short_ratio", "long_account", "short_account"],
    "taker_buy_sell": ["buy_volume", "sell_volume", "buy_sell_ratio"],
    "order_book_snapshot": ["bid_price", "bid_qty", "ask_price", "ask_qty"],
    "liquidation": ["price", "quantity"],
}


def clean_market_frame(frame: pd.DataFrame, *, data_type: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    raw_rows = len(frame)
    if frame.empty:
        cleaned = frame.copy()
        return cleaned, quality_report(data_type=data_type, raw_rows=raw_rows, cleaned=cleaned)
    cleaned = frame.copy()
    invalid_rows: list[dict[str, Any]] = []
    if "datetime" in cleaned.columns:
        cleaned["datetime"] = pd.to_datetime(cleaned["datetime"], utc=True, errors="coerce")
    if "symbol" in cleaned.columns:
        cleaned["symbol"] = cleaned["symbol"].astype(str).str.upper().str.strip()
    for column in NUMERIC_COLUMNS.get(data_type, []):
        if column in cleaned.columns:
            cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")
    key_cols = [col for col in ["venue", "market_type", "symbol", "datetime"] if col in cleaned.columns]
    duplicate_rows = int(cleaned.duplicated(subset=key_cols).sum()) if key_cols else 0
    if key_cols:
        cleaned = cleaned.drop_duplicates(subset=key_cols, keep="last")
    invalid_mask = pd.Series(False, index=cleaned.index)
    if "datetime" in cleaned.columns:
        invalid_mask |= cleaned["datetime"].isna()
    for column in NUMERIC_COLUMNS.get(data_type, []):
        if column in cleaned.columns:
            invalid_mask |= cleaned[column].isna()
    if data_type in {"bars", "mark_price", "premium_index"} and {"open", "high", "low", "close"}.issubset(cleaned.columns):
        invalid_mask |= cleaned["high"] < cleaned["low"]
        invalid_mask |= cleaned["open"] > cleaned["high"]
        invalid_mask |= cleaned["open"] < cleaned["low"]
        invalid_mask |= cleaned["close"] > cleaned["high"]
        invalid_mask |= cleaned["close"] < cleaned["low"]
    if "volume" in cleaned.columns:
        invalid_mask |= cleaned["volume"] < 0
    if "price" in cleaned.columns:
        invalid_mask |= cleaned["price"] <= 0
    if invalid_mask.any():
        invalid_rows = cleaned[invalid_mask].head(100).astype(str).to_dict("records")
        cleaned = cleaned[~invalid_mask].copy()
    sort_cols = [col for col in ["symbol", "datetime"] if col in cleaned.columns]
    if sort_cols:
        cleaned = cleaned.sort_values(sort_cols).reset_index(drop=True)
    missing_segments = detect_missing_segments(cleaned, data_type=data_type)
    report = quality_report(
        data_type=data_type,
        raw_rows=raw_rows,
        cleaned=cleaned,
        duplicate_rows=duplicate_rows,
        invalid_rows=invalid_rows,
        missing_segments=missing_segments,
        source="cleaning",
    )
    return cleaned, report
