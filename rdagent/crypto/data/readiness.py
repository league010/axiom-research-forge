from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from rdagent.crypto.contracts import utc_now_iso


ReadinessState = Literal["discoverable", "downloadable", "downloaded", "validated"]


DATA_TYPE_TIERS: dict[str, int] = {
    "bars": 1,
    "funding": 1,
    "open_interest": 1,
    "mark_price": 2,
    "premium_index": 2,
    "agg_trades": 2,
    "long_short_ratio": 2,
    "taker_buy_sell": 2,
    "order_book_snapshot": 3,
    "liquidation": 3,
}


@dataclass
class DataReadinessRecord:
    readiness_id: str
    venue: str
    market_type: str
    symbol: str
    data_type: str
    state: ReadinessState
    maturity_tier: int
    availability_id: str | None = None
    dataset_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def maturity_tier(data_type: str) -> int:
    return DATA_TYPE_TIERS.get(str(data_type), 3)


def readiness_id(market_type: str, symbol: str, data_type: str) -> str:
    return f"{market_type}:{symbol}:{data_type}"


def derive_readiness_state(
    availability: dict[str, Any],
    *,
    downloaded: bool = False,
    validated: bool = False,
) -> ReadinessState:
    if validated:
        return "validated"
    if downloaded:
        return "downloaded"
    if availability.get("supported") and float(availability.get("coverage_pct") or 0) > 0:
        return "downloadable"
    return "discoverable"


def readiness_from_availability(
    availability: dict[str, Any],
    *,
    dataset_id: str | None = None,
    downloaded: bool = False,
    validated: bool = False,
) -> dict[str, Any]:
    data_type = str(availability.get("data_type") or "")
    record = DataReadinessRecord(
        readiness_id=readiness_id(str(availability.get("market_type")), str(availability.get("symbol")), data_type),
        venue=str(availability.get("venue") or "binance"),
        market_type=str(availability.get("market_type") or ""),
        symbol=str(availability.get("symbol") or ""),
        data_type=data_type,
        state=derive_readiness_state(availability, downloaded=downloaded, validated=validated),
        maturity_tier=maturity_tier(data_type),
        availability_id=availability.get("availability_id"),
        dataset_id=dataset_id,
        evidence={
            "coverage_pct": availability.get("coverage_pct"),
            "supported": availability.get("supported"),
            "missing_ranges": availability.get("missing_ranges") or [],
        },
        updated_at=utc_now_iso(),
    )
    return record.to_dict()


def readiness_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {"discoverable": 0, "downloadable": 0, "downloaded": 0, "validated": 0}
    tiers: dict[str, int] = {"tier_1": 0, "tier_2": 0, "tier_3": 0}
    for record in records:
        state = str(record.get("state") or "discoverable")
        counts[state] = counts.get(state, 0) + 1
        tier = int(record.get("maturity_tier") or 3)
        tiers[f"tier_{tier}"] = tiers.get(f"tier_{tier}", 0) + 1
    return {"counts": counts, "tiers": tiers, "total": len(records), "updated_at": utc_now_iso()}
