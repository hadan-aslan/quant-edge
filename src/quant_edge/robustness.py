"""Robustness grid: does the null result depend on the parameters I fixed?

The baseline (12-month formation, 1 skipped month, top 3, monthly, 10 bps) was
set in advance and stays the result of this project. This module re-runs the
same strategy over every combination in the grid below and asks one question of
the whole set: is there more positive alpha in it than chance would produce?

It returns distributions, a test for the largest t-stat among all cells and the
same test for the smallest. It does not rank the cells, because picking the best
one afterwards is the data-snooping the rest of the project tries to avoid.

Alpha is the intercept of the regression used for the headline claim,

    (r_strategy - rf) = alpha + beta * (r_equal_weight - rf) + e

with Newey-West errors (3 lags). `alpha_and_tstat` is the same estimator as
`attribution.run_spanning_regression`, written for many strategies at once,
because the bootstrap needs it several thousand times. The tests hold the two
against each other.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from itertools import product

import numpy as np
import pandas as pd

from .backtest import equal_weight_benchmark, run_backtest
from .signals import build_target_weights, momentum_signal

# --- The grid -------------------------------------------------------------------
# Formation: Jegadeesh & Titman's 3/6/9/12 months, plus 11, the length of
# Ken French's "prior 2-12" window (see the README on why mine is 12).
FORMATION_MONTHS = (3, 6, 9, 11, 12)
SKIP_MONTHS = (0, 1)
N_LONG = (1, 2, 3, 4, 5)
REBALANCE_EVERY = (1, 3, 6)
# Same unit as the baseline: basis points per unit of one-way turnover. Swapping
# the whole portfolio is a sale and a purchase but one unit of turnover, so
# 10 here means 5 bps on each side.
COST_BPS = (0, 10, 20, 30, 40, 50)

PARAMS = ["formation", "skip", "n_long", "rebalance_every", "cost_bps"]
BASELINE = {"formation": 12, "skip": 1, "n_long": 3, "rebalance_every": 1, "cost_bps": 10}

# Three stretches of about nine years, cut at calendar years by length and not
# at market events.
FULL_SAMPLE = "Full sample"
SUB_PERIODS = {
    "2000-2008": ("2000-01-01", "2008-12-31"),
    "2009-2017": ("2009-01-01", "2017-12-31"),
    "2018-2026": ("2018-01-01", "2026-12-31"),
}
MIN_MONTHS = 36
HAC_LAGS = 3


@dataclass
class GridReturns:
    """Net monthly returns of every cell on one common sample."""

    cells: pd.DataFrame  # one row per cell, the PARAMS columns
    net: np.ndarray  # months x cells
    turnover: np.ndarray  # months x cells
    benchmark: pd.Series  # equal-weight universe
    index: pd.DatetimeIndex


def run_grid(returns: pd.DataFrame, sample: pd.DatetimeIndex) -> GridReturns:
    """Run every cell over `sample`, all entering from cash in its first month.

    Shorter formation windows could start earlier. They are not allowed to:
    every cell gets the months the baseline has, so differences between cells
    come from the parameters and not from the sample.
    """
    first = returns.index.get_loc(sample[0])
    if first < 1:
        raise ValueError("sample must start at least one month after the first return")
    window = returns.iloc[first - 1 : returns.index.get_loc(sample[-1]) + 1]

    cells, net, turnover = [], [], []
    for formation, skip in product(FORMATION_MONTHS, SKIP_MONTHS):
        signal = momentum_signal(returns, lookback=formation, skip=skip).reindex(window.index)
        if signal.iloc[0].isna().any():
            raise ValueError(f"no signal for formation={formation}, skip={skip} at {sample[0].date()}")
        for n_long in N_LONG:
            weights = build_target_weights(signal, n_long=n_long)
            for every in REBALANCE_EVERY:
                result = run_backtest(window, weights, cost_bps=0.0, rebalance_every=every)
                gross = result.gross_returns.reindex(sample).to_numpy()
                turn = result.turnover.reindex(sample).to_numpy()
                for bps in COST_BPS:
                    # Costs are linear in turnover, so they need no extra run.
                    cells.append((formation, skip, n_long, every, bps))
                    net.append(gross - turn * bps / 10_000.0)
                    turnover.append(turn)

    return GridReturns(
        cells=pd.DataFrame(cells, columns=PARAMS),
        net=np.column_stack(net),
        turnover=np.column_stack(turnover),
        benchmark=equal_weight_benchmark(returns).reindex(sample),
        index=sample,
    )


def alpha_and_tstat(
    y: np.ndarray, x: np.ndarray, hac_lags: int = HAC_LAGS
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Intercept, its Newey-West t-stat and the residuals for each column of `y`.

    `x` holds the regressors without the constant. Bartlett weights and no
    small-sample correction, which is what statsmodels does for the regressions
    in attribution.py.
    """
    design = np.column_stack([np.ones(len(x)), x])
    bread = np.linalg.inv(design.T @ design)
    moments = design.T @ y
    resid = y - design @ (bread @ moments)
    scores = (design @ bread[0])[:, None] * resid
    var = np.einsum("ts,ts->s", scores, scores)
    for lag in range(1, hac_lags + 1):
        weight = 1.0 - lag / (hac_lags + 1.0)
        var += 2.0 * weight * np.einsum("ts,ts->s", scores[lag:], scores[:-lag])
    alpha = bread[0] @ moments
    return alpha, alpha / np.sqrt(var), resid


def stationary_bootstrap_indices(n: int, mean_block: float, rng: np.random.Generator) -> np.ndarray:
    """Row numbers for one Politis-Romano resample: blocks of random length, wrapped."""
    new_block = rng.random(n) < 1.0 / mean_block
    new_block[0] = True
    starts = rng.integers(0, n, size=n)
    block_begin = np.maximum.accumulate(np.where(new_block, np.arange(n), 0))
    return (starts[block_begin] + np.arange(n) - block_begin) % n


@dataclass
class MaxTResult:
    """What a grid in which no cell has any alpha looks like."""

    max_t: np.ndarray  # largest t-stat per resample
    min_t: np.ndarray  # smallest t-stat per resample
    share_positive: np.ndarray  # share of cells with alpha > 0 per resample

    @property
    def critical_value(self) -> float:
        """t-stat the best cell must exceed for a 5% error rate over the whole grid."""
        return float(np.quantile(self.max_t, 0.95))

    @property
    def critical_value_low(self) -> float:
        """The same hurdle for the worst cell."""
        return float(np.quantile(self.min_t, 0.05))

    def p_value(self, observed_max_t: float) -> float:
        return float((1 + (self.max_t >= observed_max_t).sum()) / (len(self.max_t) + 1))

    def p_value_low(self, observed_min_t: float) -> float:
        return float((1 + (self.min_t <= observed_min_t).sum()) / (len(self.min_t) + 1))

    def p_share(self, observed_share: float) -> float:
        n = len(self.share_positive)
        return float((1 + (self.share_positive >= observed_share).sum()) / (n + 1))


def _extreme_t(resid: np.ndarray, x: np.ndarray, draws: np.ndarray) -> np.ndarray:
    """Largest t, smallest t and share of positive t for each resample in `draws`."""
    # Slices of 150 cells stay in the CPU cache, which is about three times faster.
    slices = [resid[:, i : i + 150] for i in range(0, resid.shape[1], 150)]
    out = np.empty((3, len(draws)))
    for b, rows in enumerate(draws):
        t = np.concatenate([alpha_and_tstat(part[rows], x[rows])[1] for part in slices])
        out[:, b] = t.max(), t.min(), (t > 0).mean()
    return out


def max_t_bootstrap(
    resid: np.ndarray, x: np.ndarray, n_boot: int, mean_block: float, seed: int, pool_map=map
) -> MaxTResult:
    """Joint null distribution of the largest t-stat across all cells.

    Whole months are resampled, for every cell and the regressors together, so
    the resamples keep the very high correlation between neighbouring cells.
    Working on residuals sets every true alpha to zero. This is the single-step
    max-t correction of Westfall and Young (1993), in the form used by White's
    (2000) reality check with t-stats in place of mean returns.

    All months are drawn here, in one random stream. `pool_map` only spreads the
    regressions over processes, so it changes the time and not the result.
    """
    rng = np.random.default_rng(seed)
    draws = np.empty((n_boot, len(resid)), dtype=int)
    for b in range(n_boot):
        draws[b] = stationary_bootstrap_indices(len(resid), mean_block, rng)
    parts = pool_map(partial(_extreme_t, resid, x), np.array_split(draws, 16))
    return MaxTResult(*np.concatenate(list(parts), axis=1))


def windows(index: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Boolean month masks: the full sample, then each sub-period it covers."""
    out = {FULL_SAMPLE: np.ones(len(index), dtype=bool)}
    for name, (start, end) in SUB_PERIODS.items():
        mask = np.asarray((index >= start) & (index <= end))
        if mask.sum() >= MIN_MONTHS:
            out[name] = mask
    return out


def evaluate(
    grid: GridReturns,
    factors: pd.DataFrame,
    n_boot: int = 5000,
    mean_block: float = 6.0,
    seed: int = 20260701,
    pool_map=map,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Alpha per cell and window, and one summary row per window and test.

    Tests: the spanning regression against equal weight in every window, and on
    the full sample also the Carhart four-factor alpha as a second yardstick.
    """
    f = factors.reindex(grid.index)
    rf = f["RF"].to_numpy()
    excess = grid.net - rf[:, None]
    regressors = {
        "vs. equal weight": (grid.benchmark.to_numpy() - rf)[:, None],
        "Carhart 4-factor": f[["Mkt-RF", "SMB", "HML", "Mom"]].to_numpy(),
    }
    is_base = (grid.cells[PARAMS] == pd.Series(BASELINE)).all(axis=1).to_numpy()

    cell_frames, summary = [], []
    for window, mask in windows(grid.index).items():
        frame = grid.cells.copy()
        frame.insert(0, "window", window)
        for test, x in regressors.items():
            alpha, t, resid = alpha_and_tstat(excess[mask], x[mask])
            annual = (1.0 + alpha) ** 12 - 1.0
            prefix = "" if test == "vs. equal weight" else "carhart_"
            frame[f"{prefix}alpha_annualized"] = annual
            frame[f"{prefix}t_stat"] = t
            if prefix and window != FULL_SAMPLE:
                continue
            null = max_t_bootstrap(resid, x[mask], n_boot, mean_block, seed, pool_map)
            share = float((alpha > 0).mean())
            summary.append(
                {
                    "window": window,
                    "test": test,
                    "start": grid.index[mask][0],
                    "end": grid.index[mask][-1],
                    "n_months": int(mask.sum()),
                    "n_cells": len(t),
                    "share_positive": share,
                    "null_share_p05": float(np.quantile(null.share_positive, 0.05)),
                    "null_share_p95": float(np.quantile(null.share_positive, 0.95)),
                    "p_share": null.p_share(share),
                    "median_alpha": float(np.median(annual)),
                    "alpha_p05": float(np.quantile(annual, 0.05)),
                    "alpha_p95": float(np.quantile(annual, 0.95)),
                    "median_t": float(np.median(t)),
                    "n_t_above_1.96": int((t > 1.96).sum()),
                    "n_t_below_-1.96": int((t < -1.96).sum()),
                    "max_t": float(t.max()),
                    "critical_t": null.critical_value,
                    "p_max_t": null.p_value(float(t.max())),
                    "n_above_critical": int((t > null.critical_value).sum()),
                    "min_t": float(t.min()),
                    "critical_t_low": null.critical_value_low,
                    "p_min_t": null.p_value_low(float(t.min())),
                    "n_below_critical": int((t < null.critical_value_low).sum()),
                    "baseline_alpha": float(annual[is_base][0]),
                    "baseline_t": float(t[is_base][0]),
                    "baseline_se": float(12 * (alpha / t)[is_base][0]),
                    "share_below_baseline": float((t < t[is_base][0]).mean()),
                }
            )
        ann_excess = excess[mask].mean(axis=0) * 12
        frame["sharpe_net"] = ann_excess / (excess[mask].std(axis=0, ddof=1) * np.sqrt(12))
        frame["annual_turnover"] = grid.turnover[mask].mean(axis=0) * 12
        cell_frames.append(frame)

    return pd.concat(cell_frames, ignore_index=True), pd.DataFrame(summary)


def block_length_check(
    grid: GridReturns, factors: pd.DataFrame, blocks: tuple[float, ...], n_boot: int, seed: int, pool_map=map
) -> dict[float, float]:
    """Full-sample max-t p-value against equal weight for other block lengths."""
    rf = factors["RF"].reindex(grid.index).to_numpy()
    x = (grid.benchmark.to_numpy() - rf)[:, None]
    _, t, resid = alpha_and_tstat(grid.net - rf[:, None], x)
    return {b: max_t_bootstrap(resid, x, n_boot, b, seed, pool_map).p_value(float(t.max())) for b in blocks}


def by_parameter(cells: pd.DataFrame) -> pd.DataFrame:
    """Full-sample share of positive alphas and median t for each parameter value."""
    full = cells[cells["window"] == FULL_SAMPLE]
    rows = []
    for param in PARAMS:
        for value, g in full.groupby(param):
            rows.append(
                {
                    "parameter": param,
                    "value": value,
                    "n_cells": len(g),
                    "share_positive": float((g["alpha_annualized"] > 0).mean()),
                    "median_alpha": float(g["alpha_annualized"].median()),
                    "median_t": float(g["t_stat"].median()),
                }
            )
    return pd.DataFrame(rows)
