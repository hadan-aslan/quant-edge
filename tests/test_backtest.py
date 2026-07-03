import pandas as pd
import pytest

from quant_edge.backtest import equal_weight_benchmark, run_backtest
from quant_edge.signals import build_target_weights, momentum_signal


def _dates(n):
    return pd.date_range("2020-01-31", periods=n, freq="ME")


def _constant_return_universe(n=24):
    """3 assets with constant, ranked monthly returns: A > B > C, always.

    With a constant cross-section the 12-1 momentum signal ranks A first in
    every month once it becomes valid (row 12), so the top-1 portfolio simply
    holds A from then on -- a hand-computable "known result".
    """
    dates = _dates(n)
    return pd.DataFrame(
        {"A": [0.02] * n, "B": [0.01] * n, "C": [-0.01] * n}, index=dates
    )


def test_engine_known_result_no_costs():
    returns = _constant_return_universe(24)
    signal = momentum_signal(returns, lookback=12, skip=1)
    weights = build_target_weights(signal, n_long=1)
    result = run_backtest(returns, weights, cost_bps=0.0)

    dates = returns.index
    # First month A is actually held is row 13 (target formed at row 12,
    # applied one month later at row 13 -- see backtest.py docstring).
    assert result.applied_weights.loc[dates[12], "A"] == pytest.approx(0.0)
    assert result.applied_weights.loc[dates[13], "A"] == pytest.approx(1.0)

    # Held asset is always A once active -> gross return == A's return (2%).
    assert result.gross_returns.loc[dates[13]] == pytest.approx(0.02)
    assert result.gross_returns.loc[dates[20]] == pytest.approx(0.02)

    # No costs configured -> net == gross everywhere.
    pd.testing.assert_series_equal(result.net_returns, result.gross_returns, check_names=False)


def test_engine_known_result_with_costs():
    returns = _constant_return_universe(24)
    signal = momentum_signal(returns, lookback=12, skip=1)
    weights = build_target_weights(signal, n_long=1)
    result = run_backtest(returns, weights, cost_bps=100.0)  # 1% per unit turnover

    dates = returns.index

    # Turnover: moving from flat (0) to 100% A is a turnover of 0.5 (L1/2).
    assert result.turnover.loc[dates[13]] == pytest.approx(0.5)
    # Cost = turnover * cost_bps/10000 = 0.5 * 0.01 = 0.005 (0.5%).
    expected_net_13 = 0.02 - 0.5 * (100.0 / 10_000.0)
    assert result.net_returns.loc[dates[13]] == pytest.approx(expected_net_13)

    # Once fully invested in A and ranking doesn't change, weights don't
    # drift away from A (single-asset portfolio -> drift stays at 1.0) so
    # turnover collapses to ~0 and net == gross again.
    assert result.turnover.loc[dates[14]] == pytest.approx(0.0, abs=1e-9)
    assert result.net_returns.loc[dates[14]] == pytest.approx(result.gross_returns.loc[dates[14]])


def test_costs_effect_monotonic_in_bps():
    """Higher transaction costs must never produce higher net returns on a
    month with positive turnover, all else equal."""
    returns = _constant_return_universe(24)
    signal = momentum_signal(returns, lookback=12, skip=1)
    weights = build_target_weights(signal, n_long=1)

    low_cost = run_backtest(returns, weights, cost_bps=5.0)
    high_cost = run_backtest(returns, weights, cost_bps=50.0)

    dates = returns.index
    assert low_cost.net_returns.loc[dates[13]] > high_cost.net_returns.loc[dates[13]]
    # Gross returns must be identical regardless of the cost assumption.
    pd.testing.assert_series_equal(low_cost.gross_returns, high_cost.gross_returns)


def test_equal_weight_benchmark():
    returns = _constant_return_universe(3)
    ew = equal_weight_benchmark(returns)
    expected = (0.02 + 0.01 - 0.01) / 3
    assert ew.sub(expected).abs().max() == pytest.approx(0.0, abs=1e-12)
