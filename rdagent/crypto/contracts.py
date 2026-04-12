from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal


SignalFamily = Literal["cross_sectional", "time_series", "microstructure"]
SignalOutputType = Literal["score", "forecast", "event_signal"]
PortfolioMode = Literal["market_neutral", "long_only"]
ExecutionMode = Literal["paper", "testnet", "live", "spot_demo", "spot_testnet"]
MarketType = Literal["spot", "usdt_m_perp", "coin_m_perp"]
RunStatus = Literal[
    "draft",
    "validated",
    "queued",
    "running",
    "paused",
    "rate_limited",
    "waiting_approval",
    "failed",
    "succeeded",
    "canceled",
    "archived",
    "ready",
    "completed",
    "frozen",
]
TaskStatus = Literal[
    "created",
    "queued",
    "leased",
    "running",
    "checkpointed",
    "paused",
    "rate_limited",
    "retry_waiting",
    "failed",
    "succeeded",
    "canceled",
    "completed",
]
OrderStatus = Literal[
    "created",
    "validated",
    "submitted",
    "acknowledged",
    "partially_filled",
    "filled",
    "cancel_requested",
    "canceled",
    "rejected",
    "expired",
    "reconcile_pending",
]
ApprovalStatus = Literal["requested", "pending", "approved", "rejected", "expired", "canceled"]
KillSwitchStatus = Literal["inactive", "armed", "triggered", "manual_hold", "recovered"]
CryptoDataType = Literal[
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


@dataclass
class SignalSpec:
    family: SignalFamily
    frequency: str
    required_inputs: list[str]
    output_type: SignalOutputType
    portfolio_mode: PortfolioMode


@dataclass
class MarketInstrument:
    instrument_id: str
    venue: str
    market_type: MarketType
    symbol: str
    base_asset: str
    quote_asset: str
    contract_type: str | None
    status: str
    onboard_date: str | None = None
    data_capabilities: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataAvailabilityRecord:
    availability_id: str
    venue: str
    market_type: MarketType
    symbol: str
    data_type: CryptoDataType
    requested_start: str | None
    requested_end: str | None
    available_start: str | None
    available_end: str | None
    max_history_days: int | None
    source_limit_reason: str
    coverage_pct: float
    missing_ranges: list[dict[str, str]] = field(default_factory=list)
    last_probe_at: str | None = None
    supported: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataCoverageReport:
    coverage_id: str
    dataset_id: str | None
    requested_range: dict[str, str | None]
    actual_range: dict[str, str | None]
    coverage_pct: float
    rows: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)
    created_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DatasetSnapshot:
    dataset_id: str
    name: str
    venue: str
    market_types: list[MarketType]
    symbols: list[str]
    data_types: list[CryptoDataType]
    requested_range: dict[str, str | None]
    actual_range: dict[str, str | None]
    coverage_report: dict[str, Any]
    status: RunStatus = "ready"
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchRun:
    research_run_id: str
    dataset_id: str
    train_range: dict[str, str]
    valid_range: dict[str, str]
    test_range: dict[str, str]
    embargo_days: int
    market_types: list[MarketType]
    symbols: list[str]
    data_types: list[CryptoDataType]
    loop_n: int
    run_mode: Literal["offline_validation", "paper_smoke", "real_llm_run"] = "offline_validation"
    budget_mode: Literal["low", "balanced", "full"] = "low"
    max_llm_calls: int | None = None
    status: RunStatus = "ready"
    current_loop: int = 0
    current_step: str | None = None
    warnings: list[str] = field(default_factory=list)
    budget_summary: dict[str, Any] = field(default_factory=dict)
    failure_reason: str | None = None
    trace_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ModelRun:
    model_run_id: str
    dataset_id: str
    train_range: dict[str, str]
    valid_range: dict[str, str]
    test_range: dict[str, str]
    embargo_days: int
    market_types: list[MarketType]
    symbols: list[str]
    data_types: list[CryptoDataType]
    loop_n: int
    run_mode: Literal["offline_validation", "paper_smoke", "real_llm_run"] = "offline_validation"
    budget_mode: Literal["low", "balanced", "full"] = "low"
    max_llm_calls: int | None = None
    status: RunStatus = "ready"
    current_loop: int = 0
    current_step: str | None = None
    warnings: list[str] = field(default_factory=list)
    budget_summary: dict[str, Any] = field(default_factory=dict)
    failure_reason: str | None = None
    trace_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PaperResearchJob:
    paper_job_id: str
    target_type: Literal["factor", "model"]
    report_file_path: str | None = None
    report_url: str | None = None
    dataset_id: str | None = None
    train_range: dict[str, str] = field(default_factory=dict)
    valid_range: dict[str, str] = field(default_factory=dict)
    test_range: dict[str, str] = field(default_factory=dict)
    embargo_days: int = 1
    run_mode: Literal["offline_validation", "paper_smoke", "real_llm_run"] = "offline_validation"
    budget_mode: Literal["low", "balanced", "full"] = "low"
    max_llm_calls: int | None = None
    status: RunStatus = "ready"
    warnings: list[str] = field(default_factory=list)
    budget_summary: dict[str, Any] = field(default_factory=dict)
    failure_reason: str | None = None
    trace_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestReport:
    backtest_id: str
    strategy_id: str | None
    frequency: str
    signal_spec: SignalSpec
    metrics: dict[str, float]
    artifact_path: str | None = None
    windows: list[dict[str, Any]] = field(default_factory=list)
    created_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FeatureArtifact:
    artifact_id: str
    name: str
    created_at: str
    family: SignalFamily
    path: str
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TaskRecord:
    task_id: str
    task_type: str
    owner_type: str
    owner_id: str
    status: TaskStatus = "created"
    attempt: int = 0
    max_attempts: int = 1
    worker_id: str | None = None
    checkpoint: dict[str, Any] = field(default_factory=dict)
    last_heartbeat_at: str | None = None
    next_retry_at: str | None = None
    result_summary: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    trace_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ArtifactManifest:
    artifact_id: str
    artifact_type: str
    owner_type: str
    owner_id: str
    uri: str
    format: str
    checksum: str | None = None
    created_at: str | None = None
    trace_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EventRecord:
    event_id: str
    entity_type: str
    entity_id: str
    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    trace_id: str | None = None
    occurred_at: str | None = None
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataQualityReport:
    quality_id: str
    data_type: str
    maturity_tier: int
    source: str
    raw_rows: int
    cleaned_rows: int
    duplicate_rows: int = 0
    invalid_row_count: int = 0
    missing_segment_count: int = 0
    status: str = "validated"
    symbols: list[str] = field(default_factory=list)
    invalid_rows: list[dict[str, Any]] = field(default_factory=list)
    missing_segments: list[dict[str, Any]] = field(default_factory=list)
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BackfillJob:
    job_id: str
    status: str
    payload: dict[str, Any]
    chunks: list[dict[str, Any]] = field(default_factory=list)
    progress: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchMemo:
    memo_id: str
    owner_type: str
    owner_id: str
    title: str
    summary: str = ""
    body_markdown: str = ""
    author: str | None = None
    review_state: str = "draft"
    attachments: list[dict[str, Any]] = field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewRecord:
    review_id: str
    target_type: str
    target_id: str
    reviewer: str | None = None
    review_state: str = "pending"
    comment: str = ""
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ComparisonSet:
    comparison_id: str
    comparison_type: str
    members: list[dict[str, Any]]
    owner: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchSession:
    session_id: str
    title: str
    snapshot_ids: list[str] = field(default_factory=list)
    run_ids: list[str] = field(default_factory=list)
    model_ids: list[str] = field(default_factory=list)
    factor_ids: list[str] = field(default_factory=list)
    memo_ids: list[str] = field(default_factory=list)
    status: str = "active"
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IdeaResearchJob:
    idea_job_id: str
    idea_text: str
    target_type: Literal["factor", "strategy", "model"]
    dataset_id: str | None = None
    objective: str = "rank_ic"
    status: str = "draft"
    loop_n: int = 3
    execution_mode: Literal["offline", "real_rdloop"] = "offline"
    step_n: int | None = None
    all_duration: str | None = None
    base_features_path: str | None = None
    best_candidate_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IdeaCandidate:
    candidate_id: str
    idea_job_id: str
    candidate_type: Literal["factor", "strategy", "model"]
    name: str
    hypothesis: str
    implementation_hint: str
    score: float = 0.0
    metrics: dict[str, Any] = field(default_factory=dict)
    linked_object_type: str | None = None
    linked_object_id: str | None = None
    status: str = "generated"
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutionPlan:
    plan_id: str
    strategy_id: str
    mode: ExecutionMode
    rebalance_ts: str
    orders: list[dict[str, Any]]
    risk_checks: dict[str, Any]
    approved: bool = False
    created_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ApprovalBatch:
    approval_id: str
    plan_id: str
    strategy_id: str
    mode: ExecutionMode
    status: ApprovalStatus = "pending"
    created_at: str | None = None
    approved_at: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VenueOrder:
    order_id: str
    strategy_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    order_type: str
    status: OrderStatus | str
    price: float | None = None
    venue_order_id: str | None = None
    mode: ExecutionMode = "paper"
    created_at: str | None = None
    filled_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PositionSnapshot:
    snapshot_id: str
    strategy_id: str
    ts: str
    mode: ExecutionMode
    positions: list[dict[str, Any]]
    pnl: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StrategyRecord:
    strategy_id: str
    name: str
    version: str
    signal_spec: SignalSpec
    code_path: str
    status: Literal["draft", "registered", "archived"] = "registered"
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "signal_spec": asdict(self.signal_spec),
        }


def utc_now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"
