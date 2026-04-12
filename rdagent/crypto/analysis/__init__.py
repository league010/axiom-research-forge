from __future__ import annotations

from .core import (
    assemble_report,
    build_backtest_report,
    build_execution_report,
    build_factor_report,
    build_model_report,
    build_paper_report,
    build_strategy_candidate_report,
    factor_diagnostics,
    model_diagnostics,
    slice_market_regimes,
    strategy_analytics,
    trade_quality,
)
from .regime import regime_diagnostics
from .reporting import build_report
from .trade_quality import trade_quality_analytics

# Importing the ``trade_quality`` submodule can overwrite the package attribute
# with the module object. Rebind the public legacy function explicitly.
from .core import trade_quality as trade_quality
from .statistical import (
    acf_payload,
    adf_payload,
    arch_effect_payload,
    confidence_interval_payload,
    kpss_payload,
    ljung_box_payload,
    pacf_payload,
    qq_plot_payload,
    statistical_diagnostics,
    ttest_payload,
)

__all__ = [
    "assemble_report",
    "build_backtest_report",
    "build_execution_report",
    "build_factor_report",
    "build_model_report",
    "build_paper_report",
    "build_strategy_candidate_report",
    "factor_diagnostics",
    "model_diagnostics",
    "slice_market_regimes",
    "strategy_analytics",
    "trade_quality",
    "trade_quality_analytics",
    "regime_diagnostics",
    "build_report",
    "statistical_diagnostics",
    "qq_plot_payload",
    "acf_payload",
    "pacf_payload",
    "confidence_interval_payload",
    "ttest_payload",
    "ljung_box_payload",
    "adf_payload",
    "kpss_payload",
    "arch_effect_payload",
]
