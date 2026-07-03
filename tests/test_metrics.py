import numpy as np
import pandas as pd
import pytest

from quant_edge.metrics import (
    annualized_turnover,
    annualized_vol,
    cagr,
    calmar_ratio,
    hit_rate,
    max_drawdown,
    sharpe_ratio,
    summarize,
)


def _dates(n):
    return pd.date_range("2020-01-31", periods=n, freq="QE")  # 4 "periods" = 1 year


@pytest.fixture
def hand_computed_returns():
    # Growth path: 1.10, 0.88, 0.968, 1.0648 -- peak 1.10, trough 0.88 -> MDD -20%.
    return pd.Series([0.10, -0.20, 0.10, 0.10], index=_dates(4))


def test_cagr_matches_hand_computation(hand_computed_returns):
    # periods_per_year=4 and exactly 4 periods -> n_years=1, so CAGR == total growth - 1.
    result = cagr(hand_computed_returns, periods_per_year=4)
    assert result == pytest.approx(1.10 * 0.80 * 1.10 * 1.10 - 1.0)
    assert result == pytest.approx(0.0648, abs=1e-6)


def test_annualized_vol_matches_hand_computation(hand_computed_returns):
    # std(ddof=1) of [0.10,-0.20,0.10,0.10] = 0.15 exactly; annualized *sqrt(4)=2.
    result = annualized_vol(hand_computed_returns, periods_per_year=4)
    assert result == pytest.approx(0.30, abs=1e-6)


def test_sharpe_matches_hand_computation(hand_computed_returns):
    # mean=0.025, std=0.15 -> monthly Sharpe .1667, annualized *2 = .3333
    result = sharpe_ratio(hand_computed_returns, risk_free=0.0, periods_per_year=4)
    assert result == pytest.approx(0.025 / 0.15 * 2, abs=1e-6)


def test_max_drawdown_matches_hand_computation(hand_computed_returns):
    result = max_drawdown(hand_computed_returns)
    assert result == pytest.approx(-0.20, abs=1e-6)


def test_calmar_matches_hand_computation(hand_computed_returns):
    c = cagr(hand_computed_returns, periods_per_year=4)
    result = calmar_ratio(hand_computed_returns, periods_per_year=4)
    assert result == pytest.approx(c / 0.20, abs=1e-6)


def test_hit_rate_matches_hand_computation(hand_computed_returns):
    result = hit_rate(hand_computed_returns)
    assert result == pytest.approx(0.75)


def test_annualized_turnover():
    turnover = pd.Series([0.5, 0.0, 0.0, 0.2], index=_dates(4))
    result = annualized_turnover(turnover, periods_per_year=12)
    assert result == pytest.approx(turnover.mean() * 12)


def test_sharpe_with_series_risk_free():
    idx = _dates(4)
    returns = pd.Series([0.05, 0.05, 0.05, 0.05], index=idx)
    rf = pd.Series([0.01, 0.01, 0.01, 0.01], index=idx)
    result = sharpe_ratio(returns, risk_free=rf, periods_per_year=4)
    # Excess return is constant 0.04 every period -> zero std -> NaN (guarded).
    assert np.isnan(result)


def test_summarize_returns_all_keys(hand_computed_returns):
    turnover = pd.Series([0.1, 0.1, 0.1, 0.1], index=hand_computed_returns.index)
    out = summarize(hand_computed_returns, periods_per_year=4, turnover=turnover)
    for key in ["CAGR", "AnnVol", "Sharpe", "MaxDrawdown", "Calmar", "HitRate", "AnnTurnover"]:
        assert key in out
        assert not np.isnan(out[key])


def test_cagr_empty_series_returns_nan():
    empty = pd.Series([], dtype=float)
    assert np.isnan(cagr(empty))
