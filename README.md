# quant-edge

Backtest of classic 12-1 cross-sectional momentum on the 9 original SPDR
sector ETFs (1999-2026). Headline finding: **no robust alpha after costs**.
Net of costs, momentum ranking fails to beat a naive equal-weight
portfolio of the same nine sectors (Sharpe 0.53 vs. 0.56). Regressed
directly on that benchmark, the strategy's alpha is +0.56% a year with a
t-stat of 0.43 (p = 0.67), and the Carhart 4-factor alpha is statistically
zero (t-stat -0.15). The null result holds across a
[grid of 900 parameter and cost combinations](#robustness-grid): over the
full sample none of them reaches a t-stat of 1.96.

There is a [one-page summary in plain language](examples/robustness_summary.pdf)
for readers without a statistics background.

quant-edge is one finished study; its sibling package quant-toolkit holds
reusable functions for factors, backtests and risk.

[![Tests](https://github.com/hadan-aslan/quant-edge/actions/workflows/tests.yml/badge.svg)](https://github.com/hadan-aslan/quant-edge/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](requirements.txt)

## Results

From the committed run in [examples/report.md](examples/report.md): 9 sector
ETFs, long the top 3 by 12-1 momentum, monthly rebalancing, 10 bps cost per
unit of one-way turnover (5 bps on each side of a trade). Prices are pulled
from 1999-01; after the momentum formation period the strategy is invested
from 2000-03 through 2026-06 (316 months). Every figure below comes from that
one sample, including Sharpe, which needs a risk-free rate. Ken French
publishes his factor file about two months in arrears, so a run with later
data is trimmed to the months RF covers.

| | CAGR | Ann. Vol | Sharpe | Max Drawdown |
|---|---|---|---|---|
| Momentum strategy (net of costs) | 9.13% | 15.01% | 0.53 | -43.10% |
| Momentum strategy (gross) | 9.43% | 15.02% | 0.55 | -42.99% |
| Equal-weight universe (benchmark) | 9.40% | 14.67% | 0.56 | -49.12% |
| SPY buy & hold (benchmark) | 8.55% | 15.19% | 0.49 | -50.78% |

![Equity curve: momentum strategy vs. benchmarks, log scale](examples/equity_curve.png)

Momentum beats SPY buy-and-hold here, but that is a low bar: equal-weighting
the nine sectors beats SPY too. Against the benchmark that actually matters,
the ranking adds nothing measurable. The equal-weight portfolio ends with a
higher CAGR and a higher Sharpe. What the strategy does deliver is a smaller
maximum drawdown (-43.10% vs. -49.12% and -50.78%). Carhart 4-factor
attribution (Mkt-RF, SMB, HML, Mom) over the same 316 months tells the same
story: monthly alpha of -0.02% (annualized -0.21%, t-stat -0.15), with the
returns mostly explained by market beta (0.929) plus a momentum-factor
loading of 0.214 (R² = 0.799).

#### Does the ranking add anything? (spanning test)

The Sharpe comparison is the weakest available form of that question: 0.53
vs. 0.56 is a gap between two point estimates with no standard error, and it
cannot tell "the ranking adds nothing" apart from "this sample is too small
to see what it adds". So the strategy's monthly excess return is regressed
straight onto the benchmark's:

```
(r_strategy - rf) = alpha + beta * (r_equal_weight - rf) + e
```

| | Estimate | t-stat | p-value |
|---|---|---|---|
| Alpha (monthly) | 0.0462% | 0.43 | 0.671 |
| Alpha (annualized) | 0.56% | -- | -- |
| Beta (equal-weight) | 0.909 | 21.72 | -- |

n = 316 months, R² = 0.787, Newey-West (HAC) standard errors with 3 lags, the
same convention as the factor attribution.

The null result survives the stronger test: p = 0.67 is nowhere near
significance, and the equal-weight benchmark spans the strategy. One detail
worth flagging rather than burying, because it cuts against the headline
table: the point estimate of alpha is *positive* (+0.56% a year) even though
the strategy's CAGR is below the benchmark's. Beta is 0.909, so the strategy
carries about 9% less benchmark exposure than the benchmark itself, and
adjusting for that turns a raw shortfall into a small positive intercept.
Both readings support the same conclusion only because neither is
distinguishable from zero. The standard error of the alpha is about 1.3% a
year, so this sample could not have confirmed a small edge either.
Quoting the raw gap alone would understate the strategy; quoting the
positive alpha without its t-stat would overstate it.

Two more things in the output:

- The in-sample/out-of-sample split (at 2013-01-01) looks dramatic at first
  glance: net Sharpe 0.20 before, 0.94 after. But every series improves in
  the second window (SPY goes from 0.08 to 0.94), so this is a regime effect,
  not evidence the strategy "got better".
- Costs are the whole margin. Annualized one-way turnover of 279.07% turns a
  9.43% gross CAGR into 9.13% net, a drag of 0.30 pp per year. Gross of
  costs the strategy and the equal-weight benchmark are a coin flip (9.43%
  vs. 9.40% CAGR, and the benchmark still has the better Sharpe at 0.56 vs.
  0.55); net of them the ranking is behind by 0.27 pp. Whatever the ranking
  picks up, it is smaller than the turnover needed to harvest it.

## Robustness grid

A single null result could be an accident of the parameters. So I ran the same
strategy for every combination of formation window (3, 6, 9, 11, 12 months),
skipped month (0 or 1), number of sectors held (1 to 5), rebalancing (monthly,
quarterly, half-yearly) and cost (0 to 50 bps). That gives 900 cells, over the
full sample and three sub-periods of about nine years. The baseline above stays
the pre-specified one. The grid tests the null result, and I do not use it to
pick parameters. The grid and the test were committed before the first run on
real data.

| Window | Months | Alpha > 0 | Median alpha | Middle 90% of alphas | Median t | t > 1.96 | Largest t | Hurdle | p-value |
|---|---|---|---|---|---|---|---|---|---|
| Full sample | 316 | 39% | -0.25% | -2.0% to +1.3% | -0.18 | 0 of 900 | 1.91 | 3.10 | 0.48 |
| Full sample, Carhart alpha | 316 | 19% | -0.91% | -2.8% to +0.6% | -0.58 | 0 of 900 | 1.10 | 3.06 | 0.83 |
| 2000-2008 | 106 | 50% | 0.00% | -2.9% to +2.8% | 0.00 | 0 of 900 | 1.73 | 3.56 | 0.56 |
| 2009-2017 | 108 | 31% | -0.90% | -6.0% to +1.8% | -0.47 | 0 of 900 | 1.79 | 3.43 | 0.57 |
| 2018-2026 | 102 | 49% | -0.04% | -2.7% to +6.1% | -0.02 | 23 of 900 | 2.21 | 3.31 | 0.33 |

Alpha is measured against the equal-weight benchmark, net of cost, with the
regression from the spanning test. The Carhart row uses the four factors
instead.

![Histogram of 900 t-stats with the baseline and the two significance hurdles](examples/robustness_distribution.png)

The largest of 900 t-stats is high by construction, so 1.96 is the wrong
hurdle for it. The hurdle in the table comes from a max-t bootstrap: every
alpha is set to zero, whole months are resampled in blocks for all cells
together, and the largest t-stat is recorded 5,000 times. The best cell has to
beat the 95th percentile of those. It does not in any window. In 2018-2026
there are 23 cells above 1.96, and a grid without any alpha produces a best
cell at least that good in 33% of the resamples.

The share of positive alphas moves with cost, from 61% at 0 bps to 21% at
50 bps. Even at 0 bps, where the strategy and the benchmark are on equal
terms, no cell reaches 1.96 over the full sample. The share itself is weak
evidence, because the cells hold similar portfolios and move together: without
any alpha it still lies between 9% and 91% in nine of ten resamples.

![Heatmap of the t-stats of 150 strategies at 10 bps](examples/robustness_heatmap.png)

The test is one-sided: it asks whether anything beats the benchmark. Some cells
do worse than the benchmark with a t-stat below -1.96 when judged alone, 3
cells over the full sample and 50 in 2009-2017. The same bootstrap gives a
hurdle for the worst cell, and none passes it in any window (p-values between
0.12 and 0.46). So the grid does not show that any version reliably loses either.

The 450 cells without a skipped month assume a trade at the same month-end
close that ends the signal, which nobody could execute exactly. The other 450
leave a full month in between. Over the full sample their t-stats reach at
most 1.52, against 1.91 without the skip.

What the grid cannot show: the hurdle of 3.10 corresponds to an alpha of about
4% a year at the baseline's standard error, so a smaller real edge would
probably have gone undetected. The full tables, the result for each parameter
and the remaining limits are in [examples/robustness.md](examples/robustness.md),
and every cell is in [examples/robustness_grid.csv](examples/robustness_grid.csv).

## Why I built it

I built this during the ESADE MSc in Finance. The question that interested me
was which of the classic backtest failure modes can be checked mechanically:
look-ahead bias, ignored transaction costs, parameters tuned on the test data,
survivorship bias, and a flattering benchmark. Each of those gets an explicit
answer in this repo:

- Look-ahead: `tests/test_no_lookahead.py` takes a synthetic monthly-returns
  frame, truncates it to a prefix, and requires the signal, the target
  weights, the applied weights, turnover and both return series to come out
  bit-identical on every row the two runs share. A hidden `.shift(-1)` in
  `signals.py` or `backtest.py` would trip it. The honest limit of that
  claim: the test starts *at* a returns frame, so `data.py` is outside it.
  yfinance's auto-adjusted closes (dividend and split factors applied
  retroactively across the whole history) and the month-end resampling are
  not covered by any truncation test. `tests/test_robustness.py` repeats the
  test for every skip and rebalancing frequency in the grid.
- Costs: turnover is computed from actual weight drift between rebalances
  (a naive diff of target weights understates it a little every month), then
  charged at a configurable bps rate.
- Tuning: parameters follow the usual 12-1 convention (after Jegadeesh & Titman 1993)
  and were never tuned on this data (the formation window is one month
  longer than Ken French's, see [Signal and timing](#signal-and-timing)). The
  IS/OOS split and the robustness grid only check stability.
- Attribution: Ken French factor data, run as a Carhart 4-factor
  regression (FF3 + momentum, because a momentum strategy has to be priced
  against the momentum factor), OLS with Newey-West (HAC, 3-lag) standard errors so
  autocorrelated monthly returns don't inflate the alpha t-stat.
- Flattering benchmark: the comparison that decides the verdict is not SPY
  but an equal-weight portfolio of the same nine sectors, which the ranking
  has to beat to be worth its turnover. The comparison is a spanning
  regression with a t-stat.
- Survivorship: can't be fully fixed with free data, so it is documented
  prominently instead (see [Limitations](#limitations)).

## Method

#### Universe

The 9 original SPDR sector ETFs (XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV,
XLY), all launched 1998-12-22. I excluded XLRE (2015) and XLC (2018) on
purpose: mixing inception dates inside one cross-sectional ranking either
shortens the whole backtest to the youngest ticker or silently changes the
size of the ranked universe mid-sample. Nine tickers with 25+ years of
common history avoids both problems.

#### Signal and timing

At ranking month m, assets are ranked by their compounded return over months
[m-12, m-1]; month m's own return is excluded to avoid short-term reversal
contamination. The portfolio is long the top 3 of 9, equal-weighted; a
long-short variant exists via `--n-short`. The backtest engine then shifts
target weights forward one more month before applying them to realized
returns.

Those two shifts compose, so it is worth writing the result out end-to-end
rather than leaving it to be reconstructed from `--lookback 12 --skip 1`.
The weights **held during month t** are formed from return months t-13
through t-2, and month t-1 is skipped entirely:

| | Formation window | Skipped | Length |
|---|---|---|---|
| This repo (weights held in month t) | t-13 ... t-2 | t-1 | 12 months |
| Ken French's momentum factor, "prior 2-12" | t-12 ... t-2 | t-1 | 11 months |

The one-month gap between formation and holding, which does the work against
short-term reversal and against look-ahead, is the classic convention exactly.
The formation window itself is one month longer than French's eleven. I measured this rather than derived it: shocking one asset in
one return month and checking which holding months' weights move gives
exactly the window above, no more and no less.

I am not changing the strategy to close that one-month difference. Adjusting
a parameter after seeing the results is the data-snooping this repo argues
against. The robustness grid includes the 11-month window: with the other
settings unchanged its t-stat is 0.63 instead of 0.43. Exact mechanics are in
the `signals.py` and `backtest.py` docstrings; the timing proof is
`tests/test_no_lookahead.py`.

#### Data

yfinance auto-adjusted daily closes, resampled to month-end (versions pinned
in `requirements.txt`). Fama-French factors come live from Ken French's
public Data Library; if that download fails, the report says so explicitly
and skips attribution rather than filling the gap with made-up numbers.
Yahoo sometimes returns a single ticker empty. Every ETF therefore needs a
price on the last trading day of every month. If one is missing, both scripts
name it and stop without writing anything.

#### Transaction costs

A flat charge per unit of one-way turnover (default 10 bps, configurable).
Replacing the whole portfolio is a sale and a purchase but one unit of one-way
turnover, so 10 bps here means 5 bps on each side.
Prior weights are drifted forward by each period's realized returns before
comparison with the new targets, so cost is not understated by ignoring
price drift between rebalances.

#### Benchmarks

An equal-weight, monthly-rebalanced portfolio of the same 9 sectors (does
ranking beat naive diversification?) and SPY buy-and-hold. Both are gross of
costs while the strategy is net, an asymmetry discussed in the limitations.
The equal-weight comparison is settled by the spanning regression above rather than by eyeballing the metrics table.

## Quick start

```bash
pip install -r requirements.txt
python run_backtest.py --end 2026-07-01    # the committed baseline report
python run_robustness.py                   # the robustness grid, about a minute
```

`run_backtest.py` without `--end` uses all data up to today, and
`run_robustness.py` stops at the baseline's end date by default. Both download
prices from Yahoo Finance and factors from Ken French's site. The same input
gives byte-identical files, but both sources revise their histories, so the
last digit can move. Two downloads on the same day changed single t-stats in
the grid by less than 0.0001, and a new factor file took the baseline's Carhart
alpha from -0.20% to -0.21%.

Developed on Python 3.14 (Windows launcher: `py -3.14`); CI runs the test suite on
3.11, 3.12, 3.13 and 3.14, and the pinned versions in `requirements.txt` install on
all four. Both scripts write to `examples/`, or to `--output-dir`.

## Tests

```bash
python -m pytest -q                                                  # offline, deterministic
QUANT_EDGE_LIVE_TESTS=1 python -m pytest tests/test_live_smoke.py -v # real network calls
```

The offline tests cover: the engine against synthetic prices with
hand-computed expected values, every metric formula against hand-computed
numbers, truncation-invariance (no look-ahead), cost monotonicity in bps,
signal and weight construction, attribution recovering known alpha/betas
from noiseless synthetic data, the spanning regression on synthetic series
where the answer is known by construction (a strategy identical to the
benchmark must return alpha 0 and beta 1; a strategy that is only levered
benchmark must return alpha 0 and its leverage as beta), and the Ken French
CSV parser against a hand-built fixture. Damaged price downloads (a ticker
missing, starting late, with a gap or cut off mid-month) must stop both scripts.
For the grid they cover quarterly
rebalancing by hand, the fast regression against statsmodels, the baseline cell
against the headline backtest, and the bootstrap itself: it rejects about 5% of
the time when no alpha exists and finds one that was planted. The numbers in
the robustness section above are checked against the committed results. The
two live smoke tests hit real yfinance and Ken French endpoints and are opt-in.

## Project structure

```
run_backtest.py                baseline backtest and report
run_robustness.py              robustness grid, charts and one-page summary
src/quant_edge/
  data.py                      price loading and completeness check, Ken French factors
  signals.py                   12-1 momentum signal + target-weight construction
  backtest.py                  engine: weight shifting, turnover, transaction costs
  metrics.py                   CAGR, vol, Sharpe, Max Drawdown, Calmar, hit rate, turnover
  attribution.py               Carhart 4-factor + benchmark-spanning OLS, Newey-West errors
  report.py                    metrics tables, equity-curve plot, markdown report assembly
  robustness.py                parameter grid, sub-periods, max-t bootstrap for both tails
  robustness_report.py         heatmap, histogram, grid report and summary PDF
tests/                         offline deterministic tests + 2 opt-in live smoke tests
examples/                      committed results of both scripts
NOTES.md                       build decisions and their rationale
```

## Limitations

The full version is generated into every report ([examples/report.md](examples/report.md))
and kept in sync with the code. Short version: yfinance's
current sector-ETF universe is not point-in-time, so some survivorship bias
remains (smaller than for individual stocks, but nonzero); there is no
slippage or market-impact modeling beyond the flat bps cost; nine assets is
a small cross-section, so any alpha t-stat deserves skepticism; benchmarks
are gross of costs while the strategy is net (disclosed above); and fixing
parameters from academic convention avoids data-snooping on this sample but
does not by itself mean the strategy would generalize to live trading. The
grid has limits of its own, listed in [examples/robustness.md](examples/robustness.md#limits).

## License

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Hadan Aslan.

---
Built by Hadan Aslan during the ESADE MSc in Finance. For research and
demonstration purposes only, not investment advice.
