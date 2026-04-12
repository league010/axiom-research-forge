from __future__ import annotations


CRYPTO_BASE_FEATURES: dict[str, str] = {
    "RET_1": "1-bar close-to-close return",
    "RET_4": "4-bar close-to-close return",
    "RET_16": "16-bar close-to-close return",
    "MOM_1H": "1-hour momentum normalized by recent volatility",
    "MOM_4H": "4-hour momentum normalized by recent volatility",
    "REV_1H": "Short-horizon mean reversion score",
    "REV_4H": "Medium-horizon mean reversion score",
    "VOL_1H": "Rolling 1-hour realized volatility",
    "VOL_1D": "Rolling 1-day realized volatility",
    "RANGE_1H": "Rolling high-low range over 1 hour",
    "RANGE_4H": "Rolling high-low range over 4 hours",
    "VOLUME_Z_1D": "Quote volume z-score over 1 day",
    "TRADES_Z_1D": "Trade count z-score over 1 day",
    "VWAP_DEV_1H": "Deviation of close from rolling VWAP",
    "OI_DELTA_1D": "Open interest change over 1 day",
    "OI_Z_7D": "Open interest z-score over 7 days",
    "FUNDING_CARRY": "Funding-rate carry level",
    "FUNDING_CHANGE": "Funding-rate change over recent windows",
    "VOL_OI_MIX": "Volume and open-interest interaction score",
    "BREAKOUT_1D": "Breakout distance versus 1-day rolling range",
    "LIQUIDITY_STABILITY": "Liquidity stability score based on ADV persistence",
}


def default_feature_pool() -> dict[str, str]:
    return CRYPTO_BASE_FEATURES.copy()

