# quant-edge

A cross-sectional sector-momentum backtest, built to demonstrate **methodological
rigor and honesty about backtesting pitfalls**, not to sell a great return. The
strategy here does **not** beat its simplest benchmark net of costs over the
full 27-year sample -- that result is reported as-is, not hidden or reframed.

```
py -3.14 run_backtest.py
```

Read the real output first: **[examples/report.md](examples/report.md)** -- a
genuine run over 1999-01 to today, not a cherry-picked window.

![Equity curve: momentum strategy vs. benchmarks, log scale](examples/equity_curve.png)

## Why this exists

This is the second of two portfolio projects bridging **Data Science × Finance**
(ESADE MSc in Finance). The interesting engineering problem in a retail-facing
backtest is almost never "can I compute a Sharpe ratio" -- it's **can this
result survive someone trying to break it**. Most amateur backtests fail
quietly on one of: look-ahead bias, ignored transaction costs, parameters
secretly tuned on the test data, survivorship bias in the universe, or
benchmarks chosen to make the strategy look better than it is. This project
tries to make each of those failure modes checkable rather than assumed away:

- **No look-ahead, tested mechanically, not just asserted.** `tests/test_no_lookahead.py`
  runs the full pipeline on a truncated prefix of the data and asserts every
  historical output is bit-identical to the same computation on the full,
  longer series. If any function secretly used `.shift(-1)` or otherwise
  peeked forward, that test fails.
- **Transaction costs are modeled, not ignored**, with turnover computed from
  actual weight drift between rebalances (not just a naive diff of target
  weights) -- see `backtest.py`.
- **Parameters are fixed from academic convention** (Jegadeesh & Titman 1993
  12-1 momentum), not tuned on this sample. An in-sample/out-of-sample split
  is reported for stability, not used to pick parameters.
- **Factor attribution against real Fama-French data**, fetched live from Ken
  French's public Data Library, with Newey-West (HAC) standard errors so
  autocorrelated monthly returns don't overstate alpha significance.
- **A LIMITATIONS section is the actual point of the deliverable** -- see
  below and the bottom of every generated report.

## The result, honestly

From the committed run in `examples/report.md` (1999-01 through today, 9
original SPDR sector ETFs, long top-3 by 12-1 momentum, 10bps transaction
cost, monthly rebalancing):

| | CAGR | Ann. Vol | Sharpe | Max Drawdown |
|---|---|---|---|---|
| Momentum strategy (net of costs) | 9.02% | 15.00% | 0.53 | -43.10% |
| Momentum strategy (gross) | 9.32% | 15.00% | 0.55 | -42.99% |
| Equal-weight universe (benchmark) | 9.40% | 14.64% | 0.56 | -49.12% |
| SPY buy & hold (benchmark) | 8.51% | 15.17% | 0.50 | -50.78% |

The strategy beats SPY buy-and-hold, but **does not beat the naive
equal-weight sector benchmark net of costs** -- momentum ranking adds no
measurable value over just holding all 9 sectors equally on this sample. Its
main advantage over both benchmarks is a smaller drawdown, not higher return.
Fama-French attribution: monthly alpha of -0.02% (annualized -0.20%,
t-stat -0.15) -- statistically indistinguishable from zero. This is reported
as the actual finding, not softened. See [LIMITATIONS](#limitations-the-actual-point)
for why a 9-asset, 27-year sample is exactly the kind of result that should
be read with real skepticism either way (too good *or* too disappointing).

## Method

**Universe:** the 9 original SPDR sector ETFs (XLB, XLE, XLF, XLI, XLK, XLP,
XLU, XLV, XLY; inception 1998-12-22). XLRE (2015) and XLC (2018) are
deliberately excluded -- mixing tickers with very different start dates inside
one cross-sectional ranking either shortens the whole backtest to the
youngest ticker or silently changes the ranked universe's size partway
through the sample. Nine tickers with 25+ years of common history is the more
honest default.

**Signal:** classic "12-1" momentum -- at month m, rank assets by their
compounded return over months [m-12, m-1] (the most recent month, m, is
excluded from the ranking window to avoid short-term reversal contamination).
Long the top 3 of 9, equal-weighted; long-short is supported via `--n-short`.

**No-look-ahead alignment:** the signal at month m never uses month m's own
return. The backtest engine then shifts target weights forward by one more
month before applying them to realized returns -- a full extra month of
buffer beyond the minimum required. See `signals.py` and `backtest.py`
docstrings for the exact mechanics, and `tests/test_no_lookahead.py` for the
truncation-invariance proof.

**Transaction costs:** a flat bps-per-unit-of-turnover charge (default 10bps
one-way). Turnover is computed properly: prior weights are drifted forward by
that period's realized per-asset returns before comparing to the new target
weights, so cost isn't understated by ignoring price drift between rebalances.

**Benchmarks:** an equal-weight, monthly-rebalanced portfolio of the same 9
sectors (isolates "does ranking beat naive diversification"), and SPY
buy-and-hold (the standard passive baseline). Both are reported gross of
costs -- a disclosed asymmetry, see LIMITATIONS.

**Factor attribution:** portfolio excess returns (over the risk-free rate)
regressed on Fama-French Mkt-RF/SMB/HML/Mom via OLS with Newey-West (HAC,
3-lag) standard errors. Factor data is fetched live from Ken French's public
Data Library; if that download fails, the report says so explicitly and
skips attribution -- no factor data is ever fabricated to fill the gap.

## Quick start

```bash
py -3.14 -m pip install -r requirements.txt
py -3.14 run_backtest.py                                  # full default run
py -3.14 run_backtest.py --start 2010-01-01 --cost-bps 20 # sensitivity check
```

Output: `examples/report.md` (metrics tables + factor attribution + limitations)
and `examples/equity_curve.png` (log-scale growth-of-$1 chart, strategy vs.
both benchmarks).

## Testing

```bash
py -3.14 -m pytest -q                                              # offline, deterministic, <2s
QUANT_EDGE_LIVE_TESTS=1 py -3.14 -m pytest tests/test_live_smoke.py -v  # real yfinance + Ken French calls
```

The offline suite covers: the backtest engine against synthetic prices with a
hand-computed known result (`test_backtest.py`), all metric formulas against
hand-computed values (`test_metrics.py`), truncation-invariance no-look-ahead
tests (`test_no_lookahead.py`), transaction-cost monotonicity
(`test_backtest.py::test_costs_effect_monotonic_in_bps`), signal/weight
construction (`test_signals.py`), Fama-French OLS attribution recovering
known alpha/betas on synthetic noiseless data (`test_attribution.py`), and
the Ken French CSV parser against a hand-built fixture (`test_data.py`).

## Project structure

```
run_backtest.py                CLI entry point
src/quant_edge/
  data.py                      yfinance price loading + Ken French factor loading/parsing
  signals.py                   12-1 momentum signal + target-weight construction
  backtest.py                  engine: weight shifting, turnover, transaction costs
  metrics.py                   CAGR, vol, Sharpe, Max Drawdown, Calmar, hit rate, turnover
  attribution.py               Fama-French OLS regression with Newey-West errors
  report.py                    metrics tables, equity-curve plot, markdown report assembly
tests/                         offline deterministic tests + 2 opt-in live smoke tests
examples/                      committed showcase run (report.md + equity_curve.png)
```

## Limitations (the actual point)

The full, prominent version of this section is generated into every report
(`examples/report.md`) and kept in sync with the code -- read it there. Short
version: yfinance's current sector-ETF universe is not a point-in-time
universe (survivorship bias, smaller than for individual stocks but not
zero); no slippage/market-impact modeling exists beyond the flat bps cost;
nine assets is a small cross-section, so any alpha's statistical significance
should be read skeptically regardless of the t-stat; benchmarks are gross of
costs while the strategy is net (disclosed, not hidden); and parameters are
fixed from academic convention rather than tuned on this data, which is a
form of rigor but does not by itself guarantee the strategy generalizes to
live trading.

## License

MIT -- see [LICENSE](LICENSE). Copyright (c) 2026 Hadan Aslan.

---
Built by Hadan Aslan as part of an ESADE MSc in Finance portfolio bridging
Data Science and Finance. For research and demonstration purposes only --
not investment advice.
