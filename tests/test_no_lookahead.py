"""No-look-ahead guarantees, tested via truncation invariance.

The core claim: nothing computed for month m may depend on data from any
month after m. The cleanest way to test that mechanically (rather than by
code review) is *truncation invariance*: running the whole pipeline on a
longer series and on a truncated prefix of the same series must produce
bit-identical outputs for every row that exists in both runs. If any function
secretly used `.shift(-1)`, forgot a `.shift(1)`, or otherwise peeked forward,
truncating the input would change historical outputs and this test would fail.
"""

import numpy as np
import pandas as pd
import pytest

from quant_edge.backtest import run_backtest
from quant_edge.signals import build_target_weights, momentum_signal


def _synthetic_returns(n, seed=7):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2015-01-31", periods=n, freq="ME")
    data = {
        ticker: rng.normal(loc=0.005, scale=0.04, size=n)
        for ticker in ["A", "B", "C", "D", "E"]
    }
    return pd.DataFrame(data, index=dates)


CUT = 24
FULL_N = 40


def test_momentum_signal_truncation_invariant():
    full_returns = _synthetic_returns(FULL_N)
    truncated_returns = full_returns.iloc[:CUT]

    sig_full = momentum_signal(full_returns)
    sig_trunc = momentum_signal(truncated_returns)

    pd.testing.assert_frame_equal(sig_full.iloc[:CUT], sig_trunc)


def test_build_target_weights_truncation_invariant():
    full_returns = _synthetic_returns(FULL_N)
    truncated_returns = full_returns.iloc[:CUT]

    weights_full = build_target_weights(momentum_signal(full_returns), n_long=2)
    weights_trunc = build_target_weights(momentum_signal(truncated_returns), n_long=2)

    pd.testing.assert_frame_equal(weights_full.iloc[:CUT], weights_trunc)


def test_backtest_truncation_invariant():
    full_returns = _synthetic_returns(FULL_N)
    truncated_returns = full_returns.iloc[:CUT]

    weights_full = build_target_weights(momentum_signal(full_returns), n_long=2)
    weights_trunc = build_target_weights(momentum_signal(truncated_returns), n_long=2)

    result_full = run_backtest(full_returns, weights_full, cost_bps=10.0)
    result_trunc = run_backtest(truncated_returns, weights_trunc, cost_bps=10.0)

    pd.testing.assert_series_equal(
        result_full.gross_returns.iloc[:CUT], result_trunc.gross_returns
    )
    pd.testing.assert_series_equal(
        result_full.net_returns.iloc[:CUT], result_trunc.net_returns
    )
    pd.testing.assert_series_equal(
        result_full.turnover.iloc[:CUT], result_trunc.turnover
    )
    pd.testing.assert_frame_equal(
        result_full.applied_weights.iloc[:CUT], result_trunc.applied_weights
    )


def test_perturbing_only_the_final_month_does_not_change_earlier_rows():
    """A second, more intuitive framing of the same property: change only the
    very last month's returns and confirm every earlier row is untouched."""
    base_returns = _synthetic_returns(FULL_N)
    perturbed_returns = base_returns.copy()
    perturbed_returns.iloc[-1] = perturbed_returns.iloc[-1] + 5.0  # absurd shock

    sig_base = momentum_signal(base_returns)
    sig_pert = momentum_signal(perturbed_returns)
    pd.testing.assert_frame_equal(sig_base.iloc[:-1], sig_pert.iloc[:-1])

    w_base = build_target_weights(sig_base, n_long=2)
    w_pert = build_target_weights(sig_pert, n_long=2)
    pd.testing.assert_frame_equal(w_base.iloc[:-1], w_pert.iloc[:-1])

    r_base = run_backtest(base_returns, w_base, cost_bps=10.0)
    r_pert = run_backtest(perturbed_returns, w_pert, cost_bps=10.0)
    pd.testing.assert_series_equal(
        r_base.gross_returns.iloc[:-1], r_pert.gross_returns.iloc[:-1]
    )
