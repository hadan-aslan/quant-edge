import numpy as np
import pandas as pd
import pytest

from quant_edge.attribution import run_factor_attribution, run_spanning_regression


def _synthetic_factor_universe(n=36, seed=3):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2018-01-31", periods=n, freq="ME")
    factors = pd.DataFrame(
        {
            "Mkt-RF": rng.normal(0.006, 0.04, n),
            "SMB": rng.normal(0.0, 0.02, n),
            "HML": rng.normal(0.0, 0.02, n),
            "Mom": rng.normal(0.0, 0.03, n),
            "RF": np.full(n, 0.0015),
        },
        index=dates,
    )
    return factors


def test_attribution_recovers_known_alpha_and_betas_noiseless():
    factors = _synthetic_factor_universe()
    true_alpha = 0.004
    true_betas = {"Mkt-RF": 1.2, "SMB": 0.5, "HML": -0.3, "Mom": 0.2}

    excess = (
        true_alpha
        + true_betas["Mkt-RF"] * factors["Mkt-RF"]
        + true_betas["SMB"] * factors["SMB"]
        + true_betas["HML"] * factors["HML"]
        + true_betas["Mom"] * factors["Mom"]
    )
    portfolio_returns = excess + factors["RF"]  # no noise -> should recover exactly

    result = run_factor_attribution(portfolio_returns, factors, use_momentum=True)

    assert result.alpha_monthly == pytest.approx(true_alpha, abs=1e-8)
    for name, beta in true_betas.items():
        assert result.betas[name] == pytest.approx(beta, abs=1e-6)
    assert result.r_squared == pytest.approx(1.0, abs=1e-6)
    assert result.n_obs == 36


def test_attribution_without_momentum_factor():
    factors = _synthetic_factor_universe()
    portfolio_returns = 0.002 + 0.8 * factors["Mkt-RF"] + factors["RF"]

    result = run_factor_attribution(portfolio_returns, factors, use_momentum=False)

    assert "Mom" not in result.betas
    assert result.betas["Mkt-RF"] == pytest.approx(0.8, abs=1e-6)


def test_attribution_raises_on_missing_columns():
    factors = _synthetic_factor_universe().drop(columns=["Mom"])
    portfolio_returns = 0.002 + factors["Mkt-RF"]

    with pytest.raises(ValueError, match="missing required columns"):
        run_factor_attribution(portfolio_returns, factors, use_momentum=True)


def test_attribution_raises_on_too_few_observations():
    factors = _synthetic_factor_universe(n=5)
    portfolio_returns = 0.002 + factors["Mkt-RF"]

    with pytest.raises(ValueError, match="too few overlapping observations"):
        run_factor_attribution(portfolio_returns, factors, use_momentum=True)


# --- spanning regression: strategy excess return on benchmark excess return ---


def _synthetic_benchmark(n=120, seed=17):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2016-01-31", periods=n, freq="ME")
    benchmark = pd.Series(rng.normal(0.007, 0.04, n), index=dates, name="ew")
    risk_free = pd.Series(np.full(n, 0.0015), index=dates, name="rf")
    return benchmark, risk_free


def test_spanning_strategy_identical_to_benchmark_gives_zero_alpha_unit_beta():
    """The degenerate case the whole test exists to pin down: if the strategy
    *is* the benchmark, the benchmark spans it perfectly -- alpha 0, beta 1."""
    benchmark, risk_free = _synthetic_benchmark()

    result = run_spanning_regression(benchmark, benchmark, risk_free)

    assert result.alpha_monthly == pytest.approx(0.0, abs=1e-12)
    assert result.alpha_annualized == pytest.approx(0.0, abs=1e-12)
    assert result.beta == pytest.approx(1.0, abs=1e-10)
    assert result.r_squared == pytest.approx(1.0, abs=1e-10)
    assert result.n_obs == 120


def test_spanning_recovers_known_alpha_and_beta_noiseless():
    benchmark, risk_free = _synthetic_benchmark()
    true_alpha, true_beta = 0.003, 1.4

    strategy = true_alpha + true_beta * (benchmark - risk_free) + risk_free

    result = run_spanning_regression(strategy, benchmark, risk_free)

    assert result.alpha_monthly == pytest.approx(true_alpha, abs=1e-10)
    assert result.beta == pytest.approx(true_beta, abs=1e-10)
    assert result.alpha_annualized == pytest.approx((1 + true_alpha) ** 12 - 1, abs=1e-10)


def test_spanning_levered_benchmark_has_no_alpha():
    """Beta is not alpha: a strategy that is nothing but 1.6x the benchmark
    must come out with zero intercept, or the regression would credit
    leverage as skill."""
    benchmark, risk_free = _synthetic_benchmark()
    strategy = 1.6 * (benchmark - risk_free) + risk_free

    result = run_spanning_regression(strategy, benchmark, risk_free)

    assert result.alpha_monthly == pytest.approx(0.0, abs=1e-12)
    assert result.beta == pytest.approx(1.6, abs=1e-10)


def test_spanning_with_noise_reports_usable_tstat_and_pvalue():
    benchmark, risk_free = _synthetic_benchmark()
    rng = np.random.default_rng(99)
    noise = pd.Series(rng.normal(0.0, 0.01, len(benchmark)), index=benchmark.index)
    strategy = 0.9 * (benchmark - risk_free) + risk_free + noise

    result = run_spanning_regression(strategy, benchmark, risk_free)

    assert np.isfinite(result.alpha_tstat)
    assert 0.0 <= result.alpha_pvalue <= 1.0
    assert np.isfinite(result.beta_tstat)
    assert 0.0 < result.r_squared < 1.0
    assert result.hac_lags == 3


def test_spanning_uses_only_overlapping_months():
    benchmark, risk_free = _synthetic_benchmark()
    strategy = benchmark.iloc[10:]  # strategy starts late

    result = run_spanning_regression(strategy, benchmark, risk_free)

    assert result.n_obs == len(benchmark) - 10


def test_spanning_raises_on_too_few_observations():
    benchmark, risk_free = _synthetic_benchmark(n=4)

    with pytest.raises(ValueError, match="too few overlapping observations"):
        run_spanning_regression(benchmark, benchmark, risk_free)
