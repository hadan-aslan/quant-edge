import numpy as np
import pandas as pd
import pytest

from quant_edge.attribution import run_factor_attribution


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
