from __future__ import annotations

from typing import Any
from uuid import uuid4

import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import utc_now_iso
from rdagent.crypto.data.backfill_jobs import split_backfill_chunks
from rdagent.crypto.data.cleaning import clean_market_frame
from rdagent.crypto.data.storage import LocalCryptoDataStore


TIER_DATA_TYPES = {
    1: ["bars", "funding", "open_interest"],
    2: ["mark_price", "premium_index", "agg_trades", "long_short_ratio", "taker_buy_sell"],
    3: ["order_book_snapshot", "liquidation"],
}


def build_backfill_plan(payload: dict[str, Any]) -> dict[str, Any]:
    data_types = payload.get("data_types") or TIER_DATA_TYPES[1]
    symbols = payload.get("symbols") or []
    chunks = split_backfill_chunks(
        symbols=symbols,
        data_types=data_types,
        start=payload.get("start"),
        end=payload.get("end"),
        chunk_days=int(payload.get("chunk_days", 7)),
    )
    return {
        "plan_id": uuid4().hex,
        "venue": payload.get("venue") or "binance",
        "market_type": payload.get("market_type") or (payload.get("market_types") or ["usdt_m_perp"])[0],
        "symbols": symbols,
        "data_types": data_types,
        "tiers": sorted({tier_for_data_type(data_type) for data_type in data_types}),
        "chunks": chunks,
        "created_at": utc_now_iso(),
        "warnings": tier_warnings(data_types),
    }


def tier_for_data_type(data_type: str) -> int:
    for tier, values in TIER_DATA_TYPES.items():
        if data_type in values:
            return tier
    return 3


def tier_warnings(data_types: list[str]) -> list[str]:
    warnings = []
    tier3 = [data_type for data_type in data_types if tier_for_data_type(data_type) == 3]
    if tier3:
        warnings.append(f"Tier 3 data types require websocket/current snapshot collectors and may not have historical REST backfill: {', '.join(tier3)}")
    return warnings


def download_tier_data(payload: dict[str, Any], *, adapter=None, store: LocalCryptoDataStore | None = None) -> dict[str, Any]:
    store = store or LocalCryptoDataStore()
    adapter = adapter
    if adapter is None:
        from rdagent.crypto.data.binance import BinanceMarketDataAdapter

        adapter = BinanceMarketDataAdapter()
    symbols = payload.get("symbols") or []
    data_types = payload.get("data_types") or TIER_DATA_TYPES[1]
    start = pd.Timestamp(payload["start"]) if payload.get("start") else None
    end = pd.Timestamp(payload["end"]) if payload.get("end") else None
    raw_artifacts = []
    warnings = tier_warnings(data_types)
    for data_type in data_types:
        frames = []
        for symbol in symbols:
            try:
                if data_type == "bars":
                    frames.append(adapter.get_klines(symbol=symbol, interval=CRYPTO_SETTINGS.default_frequency, start_time=start, end_time=end))
                elif data_type == "funding":
                    frames.append(adapter.get_funding_rates(symbol=symbol, start_time=start, end_time=end))
                elif data_type == "open_interest":
                    frames.append(adapter.get_open_interest_history(symbol=symbol, period=CRYPTO_SETTINGS.default_frequency))
                else:
                    warnings.append(f"{data_type} downloader is not productionized yet; created empty raw artifact.")
            except Exception as exc:
                warnings.append(f"{data_type}:{symbol} download failed: {exc}")
        frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["datetime", "symbol"])
        name = f"raw_{data_type}"
        path = store.save_frame("raw_data", name, frame)
        raw_artifacts.append({"data_type": data_type, "uri": str(path), "rows": len(frame), "tier": tier_for_data_type(data_type)})
    return {"status": "completed", "artifacts": raw_artifacts, "warnings": warnings, "created_at": utc_now_iso()}


def clean_downloaded_data(payload: dict[str, Any], *, store: LocalCryptoDataStore | None = None) -> dict[str, Any]:
    store = store or LocalCryptoDataStore()
    data_types = payload.get("data_types") or TIER_DATA_TYPES[1]
    cleaned_artifacts = []
    reports = []
    for data_type in data_types:
        frame = store.try_load_frame("raw_data", f"raw_{data_type}")
        if frame is None:
            frame = pd.DataFrame(columns=["datetime", "symbol"])
        cleaned, report = clean_market_frame(frame, data_type=data_type)
        path = store.save_frame("cleaned_data", f"cleaned_{data_type}", cleaned)
        cleaned_artifacts.append({"data_type": data_type, "uri": str(path), "rows": len(cleaned), "tier": tier_for_data_type(data_type)})
        reports.append(report)
    return {"status": "completed", "artifacts": cleaned_artifacts, "quality_reports": reports, "created_at": utc_now_iso()}
