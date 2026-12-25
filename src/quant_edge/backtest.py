"""Backtest engine: applies target weights to realized returns with transaction costs.

No-look-ahead alignment (the one rule this whole module exists to enforce):

    target_weights.loc[m]  -- decided using information available at month m
    applied_weights.loc[m] = target_weights.loc[m-1]  -- what we actually hold during month m
    portfolio_return.loc[m] = sum(applied_weights.loc[m] * returns.loc[m])

i.e. weights are shifted forward by exactly one period before being multiplied
by realized returns. With the default skip of one month, `signals.py` builds `target_weights.loc[m]` using
only data through month m-1 (see its docstring), so combined with this one
extra shift, a decision made using data up to month m-2 is what earns the
return realized in month m. That's a full month of margin beyond the
minimum required to avoid look-ahead -- intentionally conservative. With
skip=0 the margin is gone: the signal ends at the close of month m-1, which is
also the price at which the position is assumed to be opened.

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


def _drift_weights(
    weights: pd.DataFrame, returns: pd.DataFrame, port_returns: pd.Series
) -> pd.DataFrame:
    """Weights after one period of price drift, before the next rebalance."""
    grown = weights * (1.0 + returns[weights.columns].fillna(0.0))
    return grown.div(1.0 + port_returns, axis=0)


def _hold_between_rebalances(
    applied: pd.DataFrame, returns: pd.DataFrame, rebalance_every: int
) -> pd.DataFrame:
    """Replace the scheduled weights with drifted ones in months without a trade."""
    held = applied.to_numpy(copy=True)
    r = returns[applied.columns].fillna(0.0).to_numpy()
    for i in range(1, len(held)):
        prev = held[i - 1]
        if applied.index[i - 1].month % rebalance_every == 0 or not prev.any():
            continue
        held[i] = prev * (1.0 + r[i - 1]) / (1.0 + prev @ r[i - 1])
    return pd.DataFrame(held, index=applied.index, columns=applied.columns)


def run_backtest(
    returns: pd.DataFrame,
    target_weights: pd.DataFrame,
    cost_bps: float = 10.0,
    rebalance_every: int = 1,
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
    rebalance_every : trade only on decision months whose calendar month is a
        multiple of this (1 = monthly, 3 = Mar/Jun/Sep/Dec, 6 = Jun/Dec). In
        between, positions are left alone and drift with prices, with no
        turnover. A portfolio that is still in cash enters at the first
        available target instead of waiting for the next calendar date.
    """
    if rebalance_every not in (1, 2, 3, 4, 6, 12):
        raise ValueError("rebalance_every must divide 12")

    applied_weights = target_weights.shift(1).reindex(returns.index).fillna(0.0)
    if rebalance_every > 1:
        applied_weights = _hold_between_rebalances(applied_weights, returns, rebalance_every)

    gross_returns = (applied_weights * returns.fillna(0.0)).sum(axis=1)

    # What last month's weights have drifted to; cash (zero weights) stays zero,
    # so the first position is a purchase from cash.
    drifted = _drift_weights(applied_weights, returns, gross_returns).shift(1).fillna(0.0)
    turnover = (applied_weights - drifted).abs().sum(axis=1) / 2.0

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
