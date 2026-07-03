import numpy as np
import pandas as pd
import pytest

from quant_edge.signals import build_target_weights, momentum_signal


def _dates(n):
    return pd.date_range("2020-01-31", periods=n, freq="ME")


def test_momentum_signal_known_value_constant_return():
    """A constant 1%/month return for 24 months: signal at row 12 (first valid
    row, 0-indexed) must equal (1.01**12 - 1), using only rows [0, 11]."""
    n = 24
    returns = pd.DataFrame({"A": [0.01] * n}, index=_dates(n))
    sig = momentum_signal(returns, lookback=12, skip=1)

    assert sig["A"].iloc[:12].isna().all()
    expected = 1.01**12 - 1
    assert sig["A"].iloc[12] == pytest.approx(expected)
    assert sig["A"].iloc[23] == pytest.approx(expected)  # still constant thereafter


def test_momentum_signal_excludes_most_recent_month():
    """Changing only the *current* month's return must NOT move that month's
    own signal value (skip=1 means the window is [m-12, m-1])."""
    n = 20
    base = pd.DataFrame({"A": [0.01] * n}, index=_dates(n))
    bumped = base.copy()
    bumped.loc[bumped.index[19], "A"] = 5.0  # huge return in the very last month

    sig_base = momentum_signal(base, lookback=12, skip=1)
    sig_bumped = momentum_signal(bumped, lookback=12, skip=1)

    # Row 19's signal must be identical -- it must not "see" row 19's own return.
    assert sig_base["A"].iloc[19] == pytest.approx(sig_bumped["A"].iloc[19])


def test_build_target_weights_long_only_top_n():
    dates = _dates(3)
    signal = pd.DataFrame(
        {
            "A": [0.10, 0.10, 0.10],
            "B": [0.05, 0.05, 0.05],
            "C": [-0.02, -0.02, -0.02],
        },
        index=dates,
    )
    weights = build_target_weights(signal, n_long=1)

    assert weights.loc[dates[0], "A"] == pytest.approx(1.0)
    assert weights.loc[dates[0], "B"] == pytest.approx(0.0)
    assert weights.loc[dates[0], "C"] == pytest.approx(0.0)
    assert weights.sum(axis=1).eq(1.0).all()


def test_build_target_weights_long_short_dollar_neutral():
    dates = _dates(1)
    signal = pd.DataFrame({"A": [0.10], "B": [0.05], "C": [-0.02]}, index=dates)
    weights = build_target_weights(signal, n_long=1, n_short=1)

    assert weights.loc[dates[0], "A"] == pytest.approx(1.0)
    assert weights.loc[dates[0], "C"] == pytest.approx(-1.0)
    assert weights.loc[dates[0], "B"] == pytest.approx(0.0)
    assert weights.sum(axis=1).iloc[0] == pytest.approx(0.0)


def test_build_target_weights_skips_month_with_insufficient_valid_signals():
    dates = _dates(2)
    signal = pd.DataFrame(
        {"A": [np.nan, 0.10], "B": [np.nan, 0.05], "C": [np.nan, -0.02]}, index=dates
    )
    weights = build_target_weights(signal, n_long=1)

    assert (weights.loc[dates[0]] == 0.0).all()
    assert weights.loc[dates[1], "A"] == pytest.approx(1.0)
