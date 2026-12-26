"""Cross-sectional 12-1 momentum signal and target-weight construction.

Convention (documented precisely so the no-look-ahead claim is checkable):

    signal.loc[m] = compounded return over months [m-12, m-1]

i.e. the trailing 12-month return *as of month m*, with the most recent
month's return (month m itself) excluded from the window ("skip the last
month" -- avoids short-term reversal contamination of the momentum signal).
Computing signal.loc[m] therefore only ever touches prices up to and
including P_{m-1}; it does not need P_m at all.

Target weights are also indexed by the *decision* month m: `weights.loc[m]`
is the portfolio an investor would form using information available at the
end of month m. It is the backtest engine's job (see backtest.py) to apply
`weights.loc[m]` to the *next* month's return, `returns.loc[m+1]` -- one
extra month of separation between "last data used" and "first return
earned", by construction.

End-to-end consequence, stated explicitly because the two shifts compose and
the composite is what a reader actually cares about: the weights *held
during* month t are formed from return months [t-13, t-2], and month t-1 is
skipped. That is a 12-month formation window with a 1-month gap. The gap
matches the classic convention; the window does not quite -- Ken
French's "prior 2-12" is [t-12, t-2], eleven months. The default
lookback=12/skip=1 is one formation month longer.
Documented rather than "corrected": re-tuning a parameter after seeing
results is exactly the data-snooping this project is built to avoid.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def momentum_signal(
    returns: pd.DataFrame, lookback: int = 12, skip: int = 1
) -> pd.DataFrame:
    """Trailing compounded return over months [m-lookback-skip+1, m-skip].

    Default lookback=12, skip=1 gives the classic "12-1" momentum: months
    [m-12, m-1]. Uses log-returns internally for exact compounding, then
    converts back to a simple cumulative return. NaN until enough history
    has accumulated (first `lookback + skip - 1` rows).
    """
    if lookback < 1:
        raise ValueError("lookback must be >= 1")
    if skip < 0:
        raise ValueError("skip must be >= 0")

    log_r = np.log1p(returns)
    shifted = log_r.shift(skip) if skip > 0 else log_r
    signal_log = shifted.rolling(lookback).sum()
    return np.expm1(signal_log)


def build_target_weights(
    signal: pd.DataFrame,
    n_long: int,
    n_short: int = 0,
) -> pd.DataFrame:
    """Equal-weight top-`n_long` (long) and bottom-`n_short` (short) by signal.

    Long-only by default (n_short=0). Long-short is dollar-neutral: longs sum
    to +1.0, shorts sum to -1.0. A month is skipped (all-zero weights) if
    fewer than `n_long + n_short` assets have a non-NaN signal that month --
    we never trade on a partially-populated cross-section.
    """
    if n_long < 1:
        raise ValueError("n_long must be >= 1")
    if n_short < 0:
        raise ValueError("n_short must be >= 0")

    weights = np.zeros(signal.shape)
    for month, row in enumerate(signal.to_numpy(dtype=float)):
        valid = np.flatnonzero(~np.isnan(row))
        if len(valid) < n_long + n_short:
            continue  # not enough assets ranked yet -- stay flat this month
        # Sorted from the back and reversed: among equal signals the first column wins.
        backwards = valid[::-1]
        ranked = backwards[np.argsort(row[backwards])][::-1]
        weights[month, ranked[:n_long]] = 1.0 / n_long
        if n_short > 0:
            weights[month, ranked[-n_short:]] = -1.0 / n_short

    return pd.DataFrame(weights, index=signal.index, columns=signal.columns)
