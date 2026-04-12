from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pandas as pd

from rdagent.crypto.contracts import (
    CryptoDataType,
    DataAvailabilityRecord,
    DataCoverageReport,
    MarketInstrument,
    MarketType,
    utc_now_iso,
)


DEFAULT_DATA_TYPES: list[CryptoDataType] = [
    "bars",
    "funding",
    "open_interest",
    "mark_price",
    "premium_index",
    "agg_trades",
    "order_book_snapshot",
    "long_short_ratio",
    "taker_buy_sell",
    "liquidation",
]

RESEARCH_SUPPORTED_MARKETS: set[str] = {"usdt_m_perp", "coin_m_perp"}


@dataclass(frozen=True)
class DataCapability:
    data_type: CryptoDataType
    market_types: tuple[MarketType, ...]
    max_history_days: int | None
    source_limit_reason: str


DATA_CAPABILITIES: dict[CryptoDataType, DataCapability] = {
    "bars": DataCapability(
        "bars",
        ("spot", "usdt_m_perp", "coin_m_perp"),
        None,
        "kline_start_end_paged_limit_1500_listing_bound",
    ),
    "funding": DataCapability(
        "funding",
        ("usdt_m_perp", "coin_m_perp"),
        None,
        "funding_rate_history_listing_bound",
    ),
    "open_interest": DataCapability(
        "open_interest",
        ("usdt_m_perp", "coin_m_perp"),
        30,
        "futures_open_interest_statistics_recent_30_days",
    ),
    "mark_price": DataCapability(
        "mark_price",
        ("usdt_m_perp", "coin_m_perp"),
        None,
        "mark_price_kline_start_end_paged_limit_1500_listing_bound",
    ),
    "premium_index": DataCapability(
        "premium_index",
        ("usdt_m_perp", "coin_m_perp"),
        None,
        "premium_index_kline_start_end_paged_limit_1500_listing_bound",
    ),
    "agg_trades": DataCapability(
        "agg_trades",
        ("spot", "usdt_m_perp", "coin_m_perp"),
        365,
        "aggregate_trades_recent_1_year_and_1_hour_query_window",
    ),
    "order_book_snapshot": DataCapability(
        "order_book_snapshot",
        ("spot", "usdt_m_perp", "coin_m_perp"),
        0,
        "rest_order_book_current_snapshot_only",
    ),
    "long_short_ratio": DataCapability(
        "long_short_ratio",
        ("usdt_m_perp", "coin_m_perp"),
        30,
        "futures_long_short_ratio_recent_30_days",
    ),
    "taker_buy_sell": DataCapability(
        "taker_buy_sell",
        ("usdt_m_perp", "coin_m_perp"),
        30,
        "futures_taker_buy_sell_volume_recent_30_days",
    ),
    "liquidation": DataCapability(
        "liquidation",
        ("usdt_m_perp", "coin_m_perp"),
        0,
        "public_liquidation_history_requires_websocket_collection",
    ),
}


class TimeSplitValidationError(ValueError):
    def __init__(self, errors: list[str], suggestions: list[str] | None = None) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors
        self.suggestions = suggestions or []


def parse_ts(value: str | None, *, default: pd.Timestamp | None = None) -> pd.Timestamp | None:
    if value in (None, ""):
        return default
    ts = pd.Timestamp(value)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def iso_or_none(value: pd.Timestamp | None) -> str | None:
    if value is None:
        return None
    ts = value.tz_localize("UTC") if value.tzinfo is None else value.tz_convert("UTC")
    return ts.isoformat()


def stable_availability_id(market_type: str, symbol: str, data_type: str) -> str:
    return f"{market_type}:{symbol}:{data_type}"


def data_capabilities_for_market(market_type: str) -> list[str]:
    return [
        data_type
        for data_type, capability in DATA_CAPABILITIES.items()
        if market_type in set(capability.market_types)
    ]


def build_fallback_markets(symbols: list[str] | None = None) -> list[dict[str, Any]]:
    base_symbols = symbols or ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
    records: list[dict[str, Any]] = []
    for symbol in base_symbols:
        base_asset = symbol[:-4] if symbol.endswith("USDT") else symbol
        records.append(
            MarketInstrument(
                instrument_id=f"binance:usdt_m_perp:{symbol}",
                venue="binance",
                market_type="usdt_m_perp",
                symbol=symbol,
                base_asset=base_asset,
                quote_asset="USDT",
                contract_type="PERPETUAL",
                status="TRADING",
                onboard_date=None,
                data_capabilities=data_capabilities_for_market("usdt_m_perp"),
                meta={"source": "local-fallback"},
            ).to_dict()
        )
    for symbol in ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]:
        records.append(
            MarketInstrument(
                instrument_id=f"binance:spot:{symbol}",
                venue="binance",
                market_type="spot",
                symbol=symbol,
                base_asset=symbol[:-4],
                quote_asset="USDT",
                contract_type=None,
                status="TRADING",
                onboard_date=None,
                data_capabilities=data_capabilities_for_market("spot"),
                meta={"source": "local-fallback"},
            ).to_dict()
        )
    for symbol in ["BTCUSD_PERP", "ETHUSD_PERP"]:
        records.append(
            MarketInstrument(
                instrument_id=f"binance:coin_m_perp:{symbol}",
                venue="binance",
                market_type="coin_m_perp",
                symbol=symbol,
                base_asset=symbol.split("USD")[0],
                quote_asset="USD",
                contract_type="PERPETUAL",
                status="TRADING",
                onboard_date=None,
                data_capabilities=data_capabilities_for_market("coin_m_perp"),
                meta={"source": "local-fallback"},
            ).to_dict()
        )
    return records


def compute_availability(
    instrument: dict[str, Any],
    data_type: CryptoDataType,
    requested_start: str | None,
    requested_end: str | None,
    *,
    now: pd.Timestamp | None = None,
) -> dict[str, Any]:
    market_type = instrument["market_type"]
    capability = DATA_CAPABILITIES[data_type]
    now_ts = parse_ts(None, default=now or pd.Timestamp.utcnow().floor("15min"))
    assert now_ts is not None
    requested_end_ts = parse_ts(requested_end, default=now_ts)
    requested_start_ts = parse_ts(requested_start, default=requested_end_ts - pd.Timedelta(days=365))
    assert requested_start_ts is not None and requested_end_ts is not None

    if market_type not in set(capability.market_types):
        return DataAvailabilityRecord(
            availability_id=stable_availability_id(market_type, instrument["symbol"], data_type),
            venue=instrument.get("venue", "binance"),
            market_type=market_type,
            symbol=instrument["symbol"],
            data_type=data_type,
            requested_start=iso_or_none(requested_start_ts),
            requested_end=iso_or_none(requested_end_ts),
            available_start=None,
            available_end=None,
            max_history_days=capability.max_history_days,
            source_limit_reason=f"unsupported_for_{market_type}",
            coverage_pct=0.0,
            missing_ranges=[{"start": iso_or_none(requested_start_ts) or "", "end": iso_or_none(requested_end_ts) or ""}],
            last_probe_at=utc_now_iso(),
            supported=False,
        ).to_dict()

    available_end = min(requested_end_ts, now_ts)
    if capability.max_history_days == 0:
        available_start = available_end
    elif capability.max_history_days is None:
        onboard = parse_ts(instrument.get("onboard_date"))
        lower_bound = onboard if onboard is not None else requested_start_ts
        available_start = max(requested_start_ts, lower_bound)
    else:
        lower_bound = available_end - pd.Timedelta(days=capability.max_history_days)
        onboard = parse_ts(instrument.get("onboard_date"))
        if onboard is not None:
            lower_bound = max(lower_bound, onboard)
        available_start = max(requested_start_ts, lower_bound)

    coverage_pct = 0.0
    missing_ranges: list[dict[str, str]] = []
    requested_seconds = max((requested_end_ts - requested_start_ts).total_seconds(), 0.0)
    available_seconds = max((available_end - available_start).total_seconds(), 0.0)
    if requested_seconds > 0:
        coverage_pct = min(1.0, available_seconds / requested_seconds)
    elif available_start == available_end:
        coverage_pct = 1.0

    if available_start > requested_start_ts:
        missing_ranges.append({"start": iso_or_none(requested_start_ts) or "", "end": iso_or_none(available_start) or ""})
    if available_end < requested_end_ts:
        missing_ranges.append({"start": iso_or_none(available_end) or "", "end": iso_or_none(requested_end_ts) or ""})

    return DataAvailabilityRecord(
        availability_id=stable_availability_id(market_type, instrument["symbol"], data_type),
        venue=instrument.get("venue", "binance"),
        market_type=market_type,
        symbol=instrument["symbol"],
        data_type=data_type,
        requested_start=iso_or_none(requested_start_ts),
        requested_end=iso_or_none(requested_end_ts),
        available_start=iso_or_none(available_start),
        available_end=iso_or_none(available_end),
        max_history_days=capability.max_history_days,
        source_limit_reason=capability.source_limit_reason,
        coverage_pct=round(float(coverage_pct), 6),
        missing_ranges=missing_ranges,
        last_probe_at=utc_now_iso(),
        supported=True,
    ).to_dict()


def build_coverage_report(
    rows: list[dict[str, Any]],
    requested_start: str | None,
    requested_end: str | None,
    *,
    dataset_id: str | None = None,
) -> dict[str, Any]:
    supported = [row for row in rows if row.get("supported") and row.get("coverage_pct", 0) > 0]
    warnings: list[str] = []
    if not supported:
        actual_start = None
        actual_end = None
        coverage_pct = 0.0
        warnings.append("No selected data type has a usable availability window.")
    else:
        starts = [parse_ts(row.get("available_start")) for row in supported if row.get("available_start")]
        ends = [parse_ts(row.get("available_end")) for row in supported if row.get("available_end")]
        actual_start_ts = max(ts for ts in starts if ts is not None) if starts else None
        actual_end_ts = min(ts for ts in ends if ts is not None) if ends else None
        actual_start = iso_or_none(actual_start_ts)
        actual_end = iso_or_none(actual_end_ts)
        coverage_pct = min(float(row.get("coverage_pct", 0.0)) for row in supported)
        if actual_start_ts is None or actual_end_ts is None or actual_start_ts >= actual_end_ts:
            warnings.append("Selected data types do not share a non-empty continuous availability window.")
    unsupported = [row for row in rows if not row.get("supported")]
    if unsupported:
        warnings.append(f"{len(unsupported)} selected market/data combinations are unsupported and excluded from coverage intersection.")
    limited = [row for row in rows if row.get("missing_ranges")]
    if limited:
        warnings.append(f"{len(limited)} selected market/data combinations are clipped by source history limits or listing dates.")

    return DataCoverageReport(
        coverage_id=uuid4().hex,
        dataset_id=dataset_id,
        requested_range={"start": requested_start, "end": requested_end},
        actual_range={"start": actual_start, "end": actual_end},
        coverage_pct=round(float(coverage_pct), 6),
        rows=rows,
        warnings=warnings,
        created_at=utc_now_iso(),
    ).to_dict()


def validate_time_splits(
    train_range: dict[str, str],
    valid_range: dict[str, str],
    test_range: dict[str, str],
    *,
    embargo_days: int = 1,
) -> None:
    train_start = parse_ts(train_range.get("start"))
    train_end = parse_ts(train_range.get("end"))
    valid_start = parse_ts(valid_range.get("start"))
    valid_end = parse_ts(valid_range.get("end"))
    test_start = parse_ts(test_range.get("start"))
    test_end = parse_ts(test_range.get("end"))
    ranges = [
        ("train", train_start, train_end),
        ("valid", valid_start, valid_end),
        ("test", test_start, test_end),
    ]
    errors: list[str] = []
    suggestions: list[str] = []
    for name, start, end in ranges:
        if start is None or end is None:
            errors.append(f"{name}_range requires start and end.")
        elif start >= end:
            errors.append(f"{name}_range start must be before end.")
    if errors:
        raise TimeSplitValidationError(errors)

    gap = pd.Timedelta(days=max(int(embargo_days), 0))
    assert train_end is not None and valid_start is not None and valid_end is not None and test_start is not None
    if train_end + gap >= valid_start:
        errors.append("train_range overlaps validation_range or violates embargo.")
        suggestions.append(f"Set valid_range.start after {iso_or_none(train_end + gap)}.")
    if valid_end + gap >= test_start:
        errors.append("validation_range overlaps test_range or violates embargo.")
        suggestions.append(f"Set test_range.start after {iso_or_none(valid_end + gap)}.")
    if errors:
        raise TimeSplitValidationError(errors, suggestions)


def validate_dataset_coverage(dataset: dict[str, Any], ranges: list[dict[str, str]]) -> None:
    actual_start = parse_ts(dataset.get("actual_range", {}).get("start"))
    actual_end = parse_ts(dataset.get("actual_range", {}).get("end"))
    if actual_start is None or actual_end is None or actual_start >= actual_end:
        raise ValueError("Dataset has no non-empty common availability range.")
    for item in ranges:
        start = parse_ts(item.get("start"))
        end = parse_ts(item.get("end"))
        if start is None or end is None or start < actual_start or end > actual_end:
            raise ValueError(
                f"Time range {item} is outside dataset actual range "
                f"{dataset.get('actual_range', {})}."
            )


def validate_research_market_support(market_types: list[str]) -> tuple[list[str], list[str]]:
    supported = [market for market in market_types if market in RESEARCH_SUPPORTED_MARKETS]
    excluded = sorted(set(market_types) - RESEARCH_SUPPORTED_MARKETS)
    if not supported:
        raise ValueError("Research/Qlib runs require at least one perpetual market: usdt_m_perp or coin_m_perp.")
    return supported, [f"Spot/non-perpetual markets excluded from research run: {', '.join(excluded)}"] if excluded else []
