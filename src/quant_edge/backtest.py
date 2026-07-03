"""Backtest engine: applies target weights to realized returns with transaction costs.

No-look-ahead alignment (the one rule this whole module exists to enforce):

    target_weights.loc[m]  -- decided using information available at month m
    applied_weights.loc[m] = target_weights.loc[m-1]  -- what we actually hold during month m
    portfolio_return.loc[m] = sum(applied_weights.loc[m] * returns.loc[m])

i.e. weights are shifted forward by exactly one period before being multiplied
by realized returns. `signals.py` already builds `target_weights.loc[m]` using
only data through month m-1 (see its docstring), so combined with this one
extra shift, a decision made using data up to month m-2 is what earns the
return realized in month m. That's a full month of margin beyond the
minimum required to avoid look-ahead -- intentionally conservative.

Turnover is computed properly (not just a diff of target weights): the
previous period's weights are first "drifted" forward by that period's
realized per-asset returns (since positions move with prices between
rebalances), and turnover is the L1 distance between the *drifted* prior
weights and the newly *applied* weights, halved (buys and sells are mirror
images of the same trade).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class BacktestResult:
    gross_returns: pd.Series
    net_returns: pd.Series
    turnover: pd.Series
    applied_weights: pd.DataFrame
    cost_bps: float


def _drift_weights(weights: pd.Series, asset_returns: pd.Series, port_return: float) -> pd.Series:
    """Weights after one period of price drift, before the next rebalance."""
    denom = 1.0 + port_return
    if denom == 0:
        return weights
    return weights * (1.0 + asset_returns.reindex(weights.index).fillna(0.0)) / denom


def run_backtest(
    returns: pd.DataFrame,
    target_weights: pd.DataFrame,
    cost_bps: float = 10.0,
) -> BacktestResult:
    """Run the engine: shift weights, compute gross/net returns and turnover.

    Parameters
    ----------
    returns : monthly simple returns, one column per asset (asset universe only,
        must NOT include the benchmark).
    target_weights : as produced by `signals.build_target_weights`, same columns
        as `returns`, indexed by the *decision* month.
    cost_bps : one-way transaction cost in basis points of turnover (e.g. 10 =
        0.10% per unit of one-way turnover). Charged against the return of the
        period in which the new weights start being held.
    """
    applied_weights = target_weights.shift(1).reindex(returns.index).fillna(0.0)

    gross_returns = (applied_weights * returns.fillna(0.0)).sum(axis=1)

    turnover = pd.Series(0.0, index=applied_weights.index)
    prev_weights = None
    prev_dt = None
    for dt in applied_weights.index:
        w = applied_weights.loc[dt]
        if prev_weights is None:
            turnover.loc[dt] = w.abs().sum() / 2.0  # initial construction from cash
        else:
            drifted = _drift_weights(prev_weights, returns.loc[prev_dt], gross_returns.loc[prev_dt])
            turnover.loc[dt] = (w - drifted).abs().sum() / 2.0
        prev_weights = w
        prev_dt = dt

    cost_frac = cost_bps / 10_000.0
    net_returns = gross_returns - turnover * cost_frac

    return BacktestResult(
        gross_returns=gross_returns,
        net_returns=net_returns,
        turnover=turnover,
        applied_weights=applied_weights,
        cost_bps=cost_bps,
    )


def equal_weight_benchmark(returns: pd.DataFrame) -> pd.Series:
    """Simple monthly-rebalanced equal-weight benchmark across the universe.

    No transaction costs applied (an intentionally disclosed asymmetry vs. the
    strategy's net-of-cost returns -- see README LIMITATIONS). This isolates
    "does momentum ranking add value over naive equal-weight", separate from
    "is the momentum strategy's own turnover cost worth it".
    """
    return returns.mean(axis=1, skipna=True)
