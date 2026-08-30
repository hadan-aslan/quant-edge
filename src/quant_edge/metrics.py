"""Performance metrics: CAGR, annualized vol, Sharpe, Max Drawdown, Calmar, hit rate.

All functions take a pandas Series of *periodic simple returns* (default:
monthly) and annualize using `periods_per_year` (default 12). Formulas are
the standard textbook ones -- kept simple and auditable rather than clever.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def cumulative_growth(returns: pd.Series) -> pd.Series:
    """Growth of $1, i.e. the equity curve."""
    return (1.0 + returns.fillna(0.0)).cumprod()


def cagr(returns: pd.Series, periods_per_year: int = 12) -> float:
    """Compound annual growth rate from a return series."""
    r = returns.dropna()
    if len(r) == 0:
        return float("nan")
    total_growth = (1.0 + r).prod()
    n_years = len(r) / periods_per_year
    if n_years <= 0 or total_growth <= 0:
        return float("nan")
    return total_growth ** (1.0 / n_years) - 1.0


def annualized_vol(returns: pd.Series, periods_per_year: int = 12) -> float:
    r = returns.dropna()
    if len(r) < 2:
        return float("nan")
    return r.std(ddof=1) * np.sqrt(periods_per_year)


def sharpe_ratio(
    returns: pd.Series,
    risk_free: pd.Series | float = 0.0,
    periods_per_year: int = 12,
) -> float:
    """Annualized Sharpe ratio of periodic excess returns.

    `risk_free` can be a scalar periodic rate or a Series aligned to `returns`
    (e.g. the Fama-French RF column) for a proper excess-return Sharpe.

    Caller beware: with a Series `risk_free`, any period the series does not
    cover is dropped here, so this Sharpe can silently be computed over fewer
    periods than `cagr` or `max_drawdown` on the same input. That matters in
    practice because Ken French publishes RF with a lag of about two months.
    Aligning the sample is the caller's job -- run_backtest.py trims its
    evaluation window to the months RF covers so every metric it reports
    shares one index.
    """
    if isinstance(risk_free, pd.Series):
        excess = (returns - risk_free.reindex(returns.index)).dropna()
    else:
        excess = (returns - risk_free).dropna()
    if len(excess) < 2 or excess.std(ddof=1) == 0:
        return float("nan")
    return excess.mean() / excess.std(ddof=1) * np.sqrt(periods_per_year)


def max_drawdown(returns: pd.Series) -> float:
    """Maximum peak-to-trough drawdown, expressed as a negative fraction."""
    growth = cumulative_growth(returns)
    peak = growth.cummax()
    drawdown = growth / peak - 1.0
    if drawdown.empty:
        return float("nan")
    return float(drawdown.min())


def calmar_ratio(returns: pd.Series, periods_per_year: int = 12) -> float:
    mdd = max_drawdown(returns)
    if mdd == 0 or np.isnan(mdd):
        return float("nan")
    return cagr(returns, periods_per_year) / abs(mdd)


def hit_rate(returns: pd.Series) -> float:
    """Fraction of periods with a strictly positive return."""
    r = returns.dropna()
    if len(r) == 0:
        return float("nan")
    return float((r > 0).mean())


def annualized_turnover(turnover: pd.Series, periods_per_year: int = 12) -> float:
    """Average per-period one-way turnover, annualized (simple sum-scaling)."""
    t = turnover.dropna()
    if len(t) == 0:
        return float("nan")
    return float(t.mean() * periods_per_year)


def summarize(
    returns: pd.Series,
    risk_free: pd.Series | float = 0.0,
    periods_per_year: int = 12,
    turnover: pd.Series | None = None,
) -> dict[str, float]:
    """One-stop metrics dict for a report table row."""
    out = {
        "CAGR": cagr(returns, periods_per_year),
        "AnnVol": annualized_vol(returns, periods_per_year),
        "Sharpe": sharpe_ratio(returns, risk_free, periods_per_year),
        "MaxDrawdown": max_drawdown(returns),
        "Calmar": calmar_ratio(returns, periods_per_year),
        "HitRate": hit_rate(returns),
    }
    if turnover is not None:
        out["AnnTurnover"] = annualized_turnover(turnover, periods_per_year)
    return out
