# Cross-Sectional Sector Momentum -- Backtest Report

## Run configuration

- **Universe:** XLB (Materials), XLE (Energy), XLF (Financials), XLI (Industrials), XLK (Technology), XLP (Consumer Staples), XLU (Utilities), XLV (Health Care), XLY (Consumer Discretionary)
- **Data window (active):** 2000-03-31 to 2026-07-31 (317 months)
- **Momentum:** lookback=12m, skip=1m
- **Portfolio:** long top 3 (long-only)
- **Transaction cost:** 10.0 bps per unit one-way turnover
- **Rebalancing:** monthly
- **OOS split:** 2013-01-01

## Performance -- full sample

| Strategy/Benchmark | CAGR | AnnVol | Sharpe | MaxDrawdown | Calmar | HitRate | AnnTurnover |
|---|---|---|---|---|---|---|---|
| Momentum strategy (net of costs) | 9.02% | 15.00% | 0.53 | -43.10% | 0.21 | 64.67% | 278.27% |
| Momentum strategy (gross) | 9.32% | 15.00% | 0.55 | -42.99% | 0.22 | 64.67% | 278.27% |
| Equal-weight universe (benchmark) | 9.40% | 14.64% | 0.56 | -49.12% | 0.19 | 65.62% | n/a |
| SPY buy & hold (benchmark) | 8.51% | 15.17% | 0.50 | -50.78% | 0.17 | 63.41% | n/a |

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
| Momentum strategy (net) | 13.92% | 13.32% | 0.94 | -16.85% | 0.83 | 68.10% | 252.97% |
| Equal-weight universe | 13.29% | 13.75% | 0.85 | -23.60% | 0.56 | 69.94% | n/a |
| SPY buy & hold | 14.89% | 14.25% | 0.95 | -23.93% | 0.62 | 69.33% | n/a |

_Parameters are identical in both windows -- this split is a stability check, not a tuning step (see LIMITATIONS #3)._

## Equity curve

![Equity curve](equity_curve.png)

## Carhart 4-factor (FF3 + momentum) attribution

n = 315 months, R² = 0.799

| | Estimate | t-stat |
|---|---|---|
| Alpha (monthly) | -0.0171% | -0.15 |
| Alpha (annualized) | -0.20% | -- |
| Beta Mkt-RF | 0.930 | 21.45 |
| Beta SMB | -0.138 | -2.60 |
| Beta HML | 0.221 | 3.76 |
| Beta Mom | 0.215 | 5.94 |

Standard errors are Newey-West (HAC) with 3 lags to account for potential autocorrelation in monthly strategy returns.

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
   look-ahead. This does NOT eliminate all bias (e.g. yfinance's adjusted
   close incorporates dividend/split adjustments that were only knowable
   after the fact in some edge cases), but the core signal-to-trade timing
   is deliberately conservative and unit-tested (see tests/test_no_lookahead.py).
3. **Overfitting / data-snooping risk.** Strategy parameters (12-1 momentum
   lookback/skip, top-tercile long selection, monthly rebalancing) are fixed
   from academic convention (Jegadeesh & Titman 1993, and the construction
   used by Ken French's own momentum factor), **not** tuned on this dataset.
   One honest deviation from that convention: the weights held in month t are
   formed from return months [t-13, t-2], a 12-month formation window with a
   1-month gap, where J&T's "prior 2-12" is the 11 months [t-12, t-2]. The
   gap matches; the window is one month longer. It is left as-is rather than
   trimmed after the fact -- see the README section "Signal and timing".
   No parameter grid search, no walk-forward re-optimization, no
   "try until Sharpe looks good" was performed. The in-sample/out-of-sample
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
