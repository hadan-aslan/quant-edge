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
