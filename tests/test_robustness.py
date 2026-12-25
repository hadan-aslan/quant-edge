"""Offline tests for the robustness grid, all on synthetic data."""

import numpy as np
import pandas as pd
import pytest

from quant_edge import robustness as rb
from quant_edge.attribution import run_factor_attribution, run_spanning_regression
from quant_edge.backtest import equal_weight_benchmark, run_backtest
from quant_edge.signals import build_target_weights, momentum_signal

FACTORS = ["Mkt-RF", "SMB", "HML", "Mom"]


def _market(n_months=150, n_assets=9, seed=3):
    rng = np.random.default_rng(seed)
    index = pd.date_range("1999-02-28", periods=n_months, freq="ME")
    common = rng.normal(0.006, 0.04, size=(n_months, 1))
    returns = pd.DataFrame(
        common + rng.normal(0, 0.03, size=(n_months, n_assets)),
        index=index,
        columns=[f"S{i}" for i in range(n_assets)],
    )
    factors = pd.DataFrame(rng.normal(0, 0.03, size=(n_months, 4)), index=index, columns=FACTORS)
    factors["RF"] = 0.002
    return returns, factors


@pytest.fixture(scope="module")
def grid_run():
    returns, factors = _market()
    sample = returns.index[13:]
    grid = rb.run_grid(returns, sample)
    cells, summary = rb.evaluate(grid, factors, n_boot=60)
    return returns, factors, sample, grid, cells, summary


# --- rebalancing frequency in the engine ---------------------------------------


def test_quarterly_rebalancing_by_hand():
    """Two assets, target flips every month, trades allowed only after March/June."""
    index = pd.date_range("2020-02-29", periods=4, freq="ME")  # Feb, Mar, Apr, May
    returns = pd.DataFrame({"A": [0.0, 0.10, 0.0, 0.0], "B": [0.0, 0.0, 0.0, 0.0]}, index=index)
    target = pd.DataFrame({"A": [0.5, 0.0, 1.0, 1.0], "B": [0.5, 1.0, 0.0, 0.0]}, index=index)
    res = run_backtest(returns, target, cost_bps=0.0, rebalance_every=3)

    # March: enters 50/50 from cash although February is no quarter end.
    assert res.applied_weights.iloc[1].tolist() == [0.5, 0.5]
    # April: the March decision (all B) is a quarter-end decision, so it trades.
    # A had drifted to 0.55/1.05, all of which is sold.
    assert res.applied_weights.iloc[2].tolist() == [0.0, 1.0]
    assert res.turnover.iloc[2] == pytest.approx(0.55 / 1.05)
    # May: the April decision (all A) is ignored, no trade and no turnover.
    assert res.applied_weights.iloc[3].tolist() == [0.0, 1.0]
    assert res.turnover.iloc[3] == pytest.approx(0.0, abs=1e-12)


def test_unrebalanced_weights_drift_with_prices():
    index = pd.date_range("2020-03-31", periods=3, freq="ME")
    returns = pd.DataFrame({"A": [0.0, 0.10, 0.02], "B": [0.0, 0.0, 0.0]}, index=index)
    target = pd.DataFrame({"A": [0.5] * 3, "B": [0.5] * 3}, index=index)
    res = run_backtest(returns, target, cost_bps=50.0, rebalance_every=3)
    assert res.applied_weights["A"].iloc[2] == pytest.approx(0.55 / 1.05)
    assert res.net_returns.iloc[2] == pytest.approx(0.02 * 0.55 / 1.05)


def test_rebalance_every_rejects_uneven_calendar():
    returns, _ = _market(20)
    with pytest.raises(ValueError):
        run_backtest(returns, returns * 0, rebalance_every=5)


@pytest.mark.parametrize("skip", rb.SKIP_MONTHS)
@pytest.mark.parametrize("every", rb.REBALANCE_EVERY)
def test_no_lookahead_at_every_skip_and_frequency(skip, every):
    """The baseline truncation test, repeated where the grid leaves the baseline.

    skip=0 is the tight case: the last return used is the one just before the
    holding month."""
    returns, _ = _market(60)

    def net(r):
        w = build_target_weights(momentum_signal(r, 3, skip), n_long=2)
        return run_backtest(r, w, cost_bps=20.0, rebalance_every=every).net_returns

    pd.testing.assert_series_equal(net(returns).iloc[:41], net(returns.iloc[:41]))


# --- the grid itself -------------------------------------------------------------


def test_grid_is_the_full_cross_product(grid_run):
    *_, grid, cells, _ = grid_run
    assert len(grid.cells) == 5 * 2 * 5 * 3 * 6 == 900
    assert not grid.cells.duplicated().any()
    assert np.isfinite(grid.net).all()
    assert not cells.isna().any().any()


def test_baseline_cell_is_the_headline_backtest(grid_run):
    returns, factors, sample, grid, cells, _ = grid_run
    weights = build_target_weights(momentum_signal(returns, 12, 1), n_long=3)
    net = run_backtest(returns, weights, cost_bps=10.0).net_returns.reindex(sample)
    col = (grid.cells[rb.PARAMS] == pd.Series(rb.BASELINE)).all(axis=1).to_numpy()
    np.testing.assert_allclose(grid.net[:, col][:, 0], net.to_numpy(), atol=1e-15)

    fit = run_spanning_regression(net, equal_weight_benchmark(returns), factors["RF"])
    row = cells[(cells["window"] == rb.FULL_SAMPLE) & np.tile(col, len(cells) // 900)].iloc[0]
    assert row["alpha_annualized"] == pytest.approx(fit.alpha_annualized, abs=1e-12)
    assert row["t_stat"] == pytest.approx(fit.alpha_tstat, abs=1e-9)


def test_fast_regression_matches_statsmodels(grid_run):
    returns, factors, sample, grid, cells, _ = grid_run
    full = cells[cells["window"] == rb.FULL_SAMPLE]
    for i in (0, 137, 450, 899):
        net = pd.Series(grid.net[:, i], index=sample)
        span = run_spanning_regression(net, grid.benchmark, factors["RF"])
        carhart = run_factor_attribution(net, factors)
        assert full["t_stat"].iloc[i] == pytest.approx(span.alpha_tstat, abs=1e-9)
        assert full["carhart_t_stat"].iloc[i] == pytest.approx(carhart.alpha_tstat, abs=1e-9)


def test_higher_costs_never_raise_alpha(grid_run):
    *_, cells, _ = grid_run
    full = cells[cells["window"] == rb.FULL_SAMPLE]
    wide = full.pivot(index=rb.PARAMS[:-1], columns="cost_bps", values="alpha_annualized")
    assert (wide.diff(axis=1).iloc[:, 1:] < 0).all().all()


def test_sub_periods_do_not_overlap_and_cover_the_sample():
    index = pd.date_range("2000-03-31", "2026-06-30", freq="ME")
    masks = rb.windows(index)
    parts = [m for name, m in masks.items() if name != rb.FULL_SAMPLE]
    assert len(parts) == 3
    assert (np.sum(parts, axis=0) == 1).all()


# --- the multiple-testing correction ----------------------------------------------


def _panel(n=120, cells=30, seed=0, alpha=0.0):
    """Correlated cells (shared noise), alpha added to the first cell only."""
    rng = np.random.default_rng(seed)
    x = rng.normal(0.005, 0.04, size=(n, 1))
    y = 0.9 * x + 0.02 * (rng.normal(size=(n, 1)) + rng.normal(size=(n, cells)))
    y[:, 0] += alpha
    return y, x


def _max_t_p(y, x, seed=1, n_boot=199):
    _, t, resid = rb.alpha_and_tstat(y, x)
    return rb.max_t_bootstrap(resid, x, n_boot, 6.0, seed).p_value(t.max())


def test_bootstrap_rejects_about_five_percent_when_nothing_is_there():
    p = [_max_t_p(*_panel(seed=s), seed=s) for s in range(200)]
    rate = np.mean(np.array(p) <= 0.05)
    assert 0.01 <= rate <= 0.10  # 5%, give or take three standard errors


def test_uncorrected_t_stats_would_be_fooled_far_more_often():
    best = [rb.alpha_and_tstat(*_panel(seed=s))[1].max() for s in range(200)]
    assert np.mean(np.array(best) > 1.96) > 0.20


def test_bootstrap_finds_an_alpha_that_is_really_there():
    y, x = _panel(alpha=0.015)
    assert _max_t_p(y, x) < 0.05


def test_critical_value_is_stricter_than_the_single_test_one():
    y, x = _panel()
    resid = rb.alpha_and_tstat(y, x)[2]
    assert rb.max_t_bootstrap(resid, x, 199, 6.0, 1).critical_value > 1.96


def test_bootstrap_blocks_are_consecutive_and_the_right_length():
    rng = np.random.default_rng(0)
    idx = rb.stationary_bootstrap_indices(20_000, 6.0, rng)
    assert idx.min() >= 0 and idx.max() < 20_000
    breaks = (np.diff(idx) % 20_000 != 1).sum()
    assert 20_000 / (breaks + 1) == pytest.approx(6.0, rel=0.1)


def test_same_seed_same_result():
    y, x = _panel()
    assert _max_t_p(y, x, seed=5) == _max_t_p(y, x, seed=5)
