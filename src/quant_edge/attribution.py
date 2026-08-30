"""Carhart 4-factor attribution via OLS (statsmodels), with Newey-West (HAC) errors.

Regresses portfolio *excess* returns (portfolio return minus the risk-free
rate, both monthly) on Mkt-RF, SMB, HML, and optionally Mom (momentum). With
`use_momentum=True` (the default, and what the report uses) that is the
Carhart (1997) 4-factor model, i.e. Fama-French 3 plus momentum -- naming it
"Fama-French" would understate the model, since a momentum strategy's
loading on the momentum factor is exactly what the regression is there to
absorb. With `use_momentum=False` it reduces to plain Fama-French 3-factor.
The factor *data* is Fama-French/Ken French either way; only the model
specification changes. Uses
HAC (Newey-West) standard errors because monthly strategy returns -- momentum
in particular -- are plausibly autocorrelated, which would otherwise bias
plain OLS t-stats upward (overstating significance). This is exactly the kind
of "small thing that's easy to skip and quietly overstates your alpha"
this project is meant to guard against.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import statsmodels.api as sm


@dataclass
class AttributionResult:
    alpha_monthly: float
    alpha_annualized: float
    alpha_tstat: float
    betas: dict[str, float]
    betas_tstat: dict[str, float]
    r_squared: float
    n_obs: int
    factor_names: list[str] = field(default_factory=list)


def run_factor_attribution(
    portfolio_returns: pd.Series,
    factors: pd.DataFrame,
    use_momentum: bool = True,
    hac_lags: int = 3,
) -> AttributionResult:
    """Regress portfolio excess returns on the Carhart 4-factor set.

    `factors` must have columns 'Mkt-RF', 'SMB', 'HML', 'RF', and 'Mom' if
    `use_momentum=True`, all as decimal monthly returns (see data.py).
    """
    factor_cols = ["Mkt-RF", "SMB", "HML"] + (["Mom"] if use_momentum else [])
    missing = [c for c in factor_cols + ["RF"] if c not in factors.columns]
    if missing:
        raise ValueError(f"factors frame missing required columns: {missing}")

    aligned = pd.concat(
        [portfolio_returns.rename("port"), factors[factor_cols + ["RF"]]],
        axis=1,
        join="inner",
    ).dropna()

    if len(aligned) < len(factor_cols) + 5:
        raise ValueError(
            f"too few overlapping observations ({len(aligned)}) for a factor regression"
        )

    excess_return = aligned["port"] - aligned["RF"]
    X = sm.add_constant(aligned[factor_cols])
    model = sm.OLS(excess_return, X)
    fit = model.fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})

    alpha_monthly = float(fit.params["const"])
    betas = {c: float(fit.params[c]) for c in factor_cols}
    betas_tstat = {c: float(fit.tvalues[c]) for c in factor_cols}

    return AttributionResult(
        alpha_monthly=alpha_monthly,
        alpha_annualized=(1.0 + alpha_monthly) ** 12 - 1.0,
        alpha_tstat=float(fit.tvalues["const"]),
        betas=betas,
        betas_tstat=betas_tstat,
        r_squared=float(fit.rsquared),
        n_obs=int(fit.nobs),
        factor_names=factor_cols,
    )


@dataclass
class SpanningResult:
    """Output of `run_spanning_regression` -- see that function's docstring."""

    alpha_monthly: float
    alpha_annualized: float
    alpha_tstat: float
    alpha_pvalue: float
    beta: float
    beta_tstat: float
    r_squared: float
    n_obs: int
    hac_lags: int
    benchmark_name: str


def run_spanning_regression(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series,
    risk_free: pd.Series,
    hac_lags: int = 3,
    benchmark_name: str = "benchmark",
) -> SpanningResult:
    """Does the benchmark span the strategy? Regress one excess return on the other.

        (r_strategy - rf) = alpha + beta * (r_benchmark - rf) + e

    The point of this over a Sharpe comparison: "0.53 vs. 0.56" is a
    difference between two point estimates with no standard error attached,
    so it cannot distinguish "the ranking adds nothing" from "the ranking
    adds something this sample is too small to see". The intercept of this
    regression is the part of the strategy's return the benchmark cannot
    reproduce by levering itself up or down, and it comes with a t-stat.

    Standard errors are Newey-West (HAC), same estimator and same default lag
    count as `run_factor_attribution`, for the same reason: monthly momentum
    returns are plausibly autocorrelated, and OLS errors would overstate the
    precision of alpha. Keeping the two regressions on one convention means a
    reader does not have to ask why two t-stats in the same report were
    computed differently.

    All three inputs are monthly simple returns; they are inner-joined and
    NaN rows dropped, so the regression runs on whatever months all three
    cover.
    """
    aligned = pd.concat(
        [
            portfolio_returns.rename("port"),
            benchmark_returns.rename("bench"),
            risk_free.rename("rf"),
        ],
        axis=1,
        join="inner",
    ).dropna()

    if len(aligned) < 6:
        raise ValueError(
            f"too few overlapping observations ({len(aligned)}) for a spanning regression"
        )

    y = aligned["port"] - aligned["rf"]
    X = sm.add_constant((aligned["bench"] - aligned["rf"]).rename("bench_excess"))
    fit = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})

    alpha_monthly = float(fit.params["const"])

    return SpanningResult(
        alpha_monthly=alpha_monthly,
        alpha_annualized=(1.0 + alpha_monthly) ** 12 - 1.0,
        alpha_tstat=float(fit.tvalues["const"]),
        alpha_pvalue=float(fit.pvalues["const"]),
        beta=float(fit.params["bench_excess"]),
        beta_tstat=float(fit.tvalues["bench_excess"]),
        r_squared=float(fit.rsquared),
        n_obs=int(fit.nobs),
        hac_lags=hac_lags,
        benchmark_name=benchmark_name,
    )
