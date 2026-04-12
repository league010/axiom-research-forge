from __future__ import annotations

import pandas as pd

from rdagent.crypto.data.universe import build_top_universe


def test_build_top_universe_filters_and_ranks():
    datetimes = pd.date_range("2026-01-01", periods=40, freq="D", tz="UTC")
    records: list[dict] = []

    for ts in datetimes:
        records.extend(
            [
                {"datetime": ts, "symbol": "AAAUSDT", "quote_volume": 5_000_000},
                {"datetime": ts, "symbol": "BBBUSDT", "quote_volume": 3_000_000},
                {"datetime": ts, "symbol": "CCCUSDT", "quote_volume": 1_000_000 if ts.day % 5 else 0},
            ]
        )

    for ts in datetimes[-10:]:
        records.append({"datetime": ts, "symbol": "NEWUSDT", "quote_volume": 9_000_000})

    frame = pd.DataFrame.from_records(records)
    exchange_info = {
        "symbols": [
            {"symbol": "AAAUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
            {"symbol": "BBBUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
            {"symbol": "CCCUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
            {"symbol": "NEWUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
        ]
    }

    universe = build_top_universe(frame, exchange_info=exchange_info, top_n=2)
    assert universe == ["AAAUSDT", "BBBUSDT"]
