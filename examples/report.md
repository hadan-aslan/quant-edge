# Cross-Sectional Sector Momentum -- Backtest Report

## Run configuration

- **Universe:** XLB (Materials), XLE (Energy), XLF (Financials), XLI (Industrials), XLK (Technology), XLP (Consumer Staples), XLU (Utilities), XLV (Health Care), XLY (Consumer Discretionary)
- **Data window (active):** 2000-03-31 to 2026-06-30 (316 months)
- **Momentum:** lookback=12m, skip=1m
- **Portfolio:** long top 3 (long-only)
- **Transaction cost:** 10.0 bps per unit one-way turnover
- **Rebalancing:** monthly
- **OOS split:** 2013-01-01

## Performance -- full sample

| Strategy/Benchmark | CAGR | AnnVol | Sharpe | MaxDrawdown | Calmar | HitRate | AnnTurnover |
|---|---|---|---|---|---|---|---|
| Momentum strategy (net of costs) | 9.13% | 15.01% | 0.53 | -43.10% | 0.21 | 64.87% | 279.07% |
| Momentum strategy (gross) | 9.43% | 15.02% | 0.55 | -42.99% | 0.22 | 64.87% | 279.07% |
| Equal-weight universe (benchmark) | 9.40% | 14.67% | 0.56 | -49.12% | 0.19 | 65.51% | n/a |
| SPY buy & hold (benchmark) | 8.55% | 15.19% | 0.49 | -50.78% | 0.17 | 63.61% | n/a |

## Performance -- in-sample vs. out-of-sample

**In-sample:**

| Strategy/Benchmark | CAGR | AnnVol | Sharpe | MaxDrawdown | Calmar | HitRate | AnnTurnover |
|---|---|---|---|---|---|---|---|
| Momentum strategy (net) | 4.06% | 16.54% | 0.20 | -43.10% | 0.09 | 61.04% | 305.06% |
| Equal-weight universe | 5.42% | 15.51% | 0.29 | -49.12% | 0.11 | 61.04% | n/a |
| SPY buy & hold | 2.15% | 15.96% | 0.08 | -50.78% | 0.04 | 57.14% | n/a |

**Out-of-sample:**

| Strategy/Benchmark | CAGR | AnnVol | Sharpe | MaxDrawdown | Calmar | HitRate | AnnTurnover |
|---|---|---|---|---|---|---|---|
| Momentum strategy (net) | 14.18% | 13.33% | 0.94 | -16.85% | 0.84 | 68.52% | 254.37% |
| Equal-weight universe | 13.32% | 13.79% | 0.86 | -23.60% | 0.56 | 69.75% | n/a |
| SPY buy & hold | 15.01% | 14.29% | 0.94 | -23.93% | 0.63 | 69.75% | n/a |

_Parameters are identical in both windows -- this split is a stability check, not a tuning step (see LIMITATIONS #3)._

## Equity curve

![Equity curve](equity_curve.png)

## Carhart 4-factor (FF3 + momentum) attribution

n = 316 months, R² = 0.799

| | Estimate | t-stat |
|---|---|---|
| Alpha (monthly) | -0.0173% | -0.15 |
| Alpha (annualized) | -0.21% | -- |
| Beta Mkt-RF | 0.929 | 21.39 |
| Beta SMB | -0.139 | -2.63 |
| Beta HML | 0.221 | 3.79 |
| Beta Mom | 0.214 | 5.95 |

Standard errors are Newey-West (HAC) with 3 lags to account for potential autocorrelation in monthly strategy returns.

## Spanning test vs. the equal-weight benchmark

Regression of the strategy's monthly excess return on the equal-weight universe's:

    (r_strategy - rf) = alpha + beta * (r_benchmark - rf) + e

n = 316 months, R² = 0.787

| | Estimate | t-stat | p-value |
|---|---|---|---|
| Alpha (monthly) | 0.0462% | 0.43 | 0.671 |
| Alpha (annualized) | 0.56% | -- | -- |
| Beta (equal-weight universe) | 0.909 | 21.72 | -- |

Alpha is not distinguishable from zero at the 5% level: on this sample the benchmark spans the strategy, and the ranking adds nothing the benchmark could not have produced by scaling its own exposure.

Why this and not a Sharpe comparison: two Sharpe ratios printed next to each other carry no standard error, so they cannot separate "the ranking adds nothing" from "this sample is too small to see what it adds". The intercept above is the part of the strategy's return the benchmark cannot reproduce by scaling itself up or down, and it comes with an error bar.

Standard errors are Newey-West (HAC) with 3 lags, the same convention as the factor attribution above.

## Limitations (read this before the numbers above)

Each item below names a concrete way this backtest could mislead.

1. **Survivorship bias.** The universe is today's 9 original SPDR sector ETFs,
   fetched live via yfinance. This is *not* a point-in-time universe: sector
   composition, index methodology, and even which ETFs exist have all been
   quietly curated by survival to today. A backtest on "the sectors that are
   still around" is structurally biased optimistic versus a true
   point-in-time universe. I chose sector ETFs specifically because this
   effect is much smaller than for individual stocks (no delisting, no
   bankruptcy dropout) -- but it is not zero (e.g. sector definitions have
   been revised over time by S&P/MSCI GICS changes).
2. **Look-ahead avoidance -- what was actually done.** The momentum signal for
   month m uses only trailing returns through month m-1 (see signals.py), and
   the backtest engine additionally shifts target weights forward by one more
   month before applying them to realized returns (see backtest.py). That
   is a full extra month of buffer beyond the minimum needed to avoid
   look-ahead. The buffer comes from the default skip of one month. With
   `--skip 0` there is none: the signal then ends at the same month-end close
   at which the trade is assumed to happen. This does NOT eliminate all bias
   (e.g. yfinance's adjusted close incorporates dividend/split adjustments
   that were only knowable after the fact in some edge cases), but the core
   signal-to-trade timing is deliberately conservative and unit-tested (see
   tests/test_no_lookahead.py).
3. **Overfitting / data-snooping risk.** Strategy parameters (12-1 momentum
   lookback/skip, top-tercile long selection, monthly rebalancing) are fixed
   from academic convention (Jegadeesh & Titman 1993, and the construction
   used by Ken French's own momentum factor), **not** tuned on this dataset.
   One honest deviation from that convention: the weights held in month t are
   formed from return months [t-13, t-2], a 12-month formation window with a
   1-month gap, where Ken French's "prior 2-12" is the 11 months [t-12, t-2]. The
   gap matches; the window is one month longer. It is left as-is rather than
   trimmed after the fact -- see the README section "Signal and timing".
   No walk-forward re-optimization and no "try until Sharpe looks good" was
   performed. A parameter grid was run later, with the baseline already fixed
   and committed, to test whether the null result depends on these choices;
   it did not change them (see robustness.md). The in-sample/out-of-sample
   split reported above exists purely to check *stability* across time, not
   to select parameters -- OOS parameters are identical to IS parameters.
4. **Small sample.** Nine assets is a small cross-section for ranking-based
   momentum (long top-3 of 9 -- one-third of the universe). Results are more
   exposed to idiosyncratic single-sector noise than a strategy built on
   hundreds of stocks. Statistical significance of any alpha should be read
   with this in mind regardless of the reported t-stat.
5. **No slippage / market-impact modeling.** Transaction costs are modeled as
   a flat basis-point charge on turnover (see the cost assumption below).
   Real-world execution would also face bid-ask spread variation, market
   impact (larger for less liquid sector-tilted flows), and the fact that
   ETFs can gap between the "decision" price and the achievable execution
   price. None of that is modeled here.
6. **Transaction cost assumption.** The flat bps-per-turnover cost is a
   simplification, not a broker quote. It is configurable (see README) so the
   sensitivity of net returns to this assumption can be inspected directly --
   I deliberately do not present a single number as "the" cost.
7. **Benchmarks are gross of costs; the strategy is net.** The equal-weight
   and SPY buy-and-hold benchmarks have zero rebalancing/trading costs applied
   (buy-and-hold needs essentially none; equal-weight rebalancing costs are
   left out to isolate "does the ranking add value" from "is turnover worth
   paying for"). This is a disclosed asymmetry, not an oversight.
8. **Adjusted-close return approximation.** Monthly returns are computed from
   month-end adjusted close prices, which approximates but does not exactly
   replicate continuously-reinvested-dividend total return. Second-order
   effect for monthly rebalancing, but not exactly zero.
