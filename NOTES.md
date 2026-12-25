# quant-edge -- build notes

Second portfolio flagship (DS x Finance), companion to `edgar-insight-agent`.
The project brief (which picked Variant B: factor backtest) lives in my
private planning workspace; this repo is the actual implementation.

## Status: complete

All modules built, tested, and a real end-to-end run is committed under
`examples/`. `py -3.14 -m pytest -q` is green (offline suite). The two live
smoke tests (`tests/test_live_smoke.py`) require `QUANT_EDGE_LIVE_TESTS=1` and
were run manually against real yfinance + Ken French endpoints during
development -- both passed.

## Key decisions

- **Universe = 9 original SPDR sectors, not 11.** I dropped XLRE (2015) and
  XLC (2018) to keep one consistent cross-section across the whole 27-year
  sample instead of either shortening the backtest to 2018+ or silently
  changing the ranked universe's size partway through. Documented in
  `data.py`'s module docstring and the README.
- **Signal timing convention.** `momentum_signal` at month m uses returns
  [m-12, m-1] (excludes month m's own return -- "skip the last month" per the
  brief). The backtest engine then shifts weights forward *again* by one
  month before applying them to returns. That's a full extra month of
  look-ahead buffer beyond the strict minimum. Composite effect, measured
  rather than assumed: weights held in month t come from return months
  [t-13, t-2], skipping t-1 -- a 12-month formation window against Ken French's
  11-month "prior 2-12", same 1-month gap. I chose it for conservatism
  and because it makes the no-look-ahead property trivially provable via
  truncation-invariance tests (see `tests/test_no_lookahead.py`).
- **Turnover computed with drift, not a naive weight diff.** Prior weights
  are drifted forward by realized per-asset returns before comparing to new
  targets -- otherwise turnover (and therefore cost) would be slightly
  understated every month the portfolio doesn't rebalance to identical
  weights.
- **IS/OOS split (default 2013-01-01) is a stability check, not a tuning
  step.** Parameters are identical on both sides -- see README/LIMITATIONS
  point 3. I considered grid-searching parameters and reporting only the OOS
  window, then decided against it: that would just be data-snooping with
  extra steps. The robustness grid below is a different thing: it reports the
  whole distribution and picks nothing.
- **Benchmarks are gross of costs; the strategy is net.** Disclosed
  explicitly. The alternative (applying some arbitrary cost assumption to
  buy-and-hold SPY, which needs ~zero turnover, or to the equal-weight
  benchmark) would conflate "is diversification good" with "is monthly
  rebalancing worth its cost".
- **The headline claim gets a standard error.** "Ranking adds nothing" used
  to rest on a Sharpe comparison (0.53 vs. 0.56), which is two point
  estimates with no error bar -- it cannot separate "adds nothing" from
  "sample too small to see it". `run_spanning_regression` regresses the
  strategy's excess return on the equal-weight benchmark's and reports the
  intercept with a t-stat and p-value. Same HAC estimator and lag count as
  the factor regression, deliberately: two differently-computed t-stats in
  one report invite the question of which one to trust.
- **One sample for every reported metric.** Sharpe needs RF, CAGR and
  drawdown do not, and Ken French publishes RF about two months in arrears --
  so Sharpe was being computed on a shorter window than the columns printed
  next to it. Two options: annotate every metric with its own n, or trim the
  evaluation window to the months RF covers. I took the trim. It costs two
  months of the sample and makes the metrics table, the factor regression and
  the spanning regression all share one index, which is worth more than the
  two months. `run_backtest.py` prints the trim and the report discloses it
  under "Sample alignment".
- **Fama-French data fetched live, never fabricated.** If the Ken French
  Data Library download fails, `data.py` raises `DataFetchError`, and
  `run_backtest.py`/`report.py` surface that as an explicit "attribution
  skipped: <reason>" in the report rather than silently omitting the section
  or inventing numbers.

- **An incomplete price download stops the run.** yfinance returns a failed
  ticker as an empty column and carries on. Two scripts downloading at the same
  time were enough to trigger it (its cache was locked), and so was a first run
  with an empty cache. Tickers are now fetched one after the other. The backtest
  had ranked eight sectors under a report that listed nine. `check_complete` in
  `data.py` now requires a price for every ticker at every month-end.

## Real backtest result (committed, not cherry-picked)

Prices from 1999-01, run with `--end 2026-07-01`, 9-sector universe, long top-3, 12-1 momentum, 10bps cost,
monthly rebalancing (see `examples/report.md` for the full report):

- Momentum (net): CAGR 9.13%, Sharpe 0.53, MaxDD -43.10%
- Equal-weight benchmark: CAGR 9.40%, Sharpe 0.56, MaxDD -49.12%
- SPY buy & hold: CAGR 8.55%, Sharpe 0.49, MaxDD -50.78%
- Carhart 4-factor alpha (annualized): -0.21%, t-stat -0.15 (n=316 months)
  -- not significant
- Spanning vs. equal-weight: alpha (annualized) +0.56%, t-stat 0.43,
  p = 0.671, beta 0.909, R² 0.787 (n=316) -- not significant

All four rows are computed on the same 316 months (2000-03 to 2026-06). The
window stops where Ken French's RF stops, not where the price data stops, so
that the excess-return metrics and the return-only metrics cannot drift onto
different samples.

Takeaway: momentum ranking does not add measurable value over naive
equal-weight diversification across only 9 sectors, net of costs, over this
sample. The strategy's main edge vs. both benchmarks is a smaller drawdown
rather than a higher return. Reported as-is in the README and report.md.

Note the spanning alpha is *positive* while the CAGR is below the benchmark:
beta is 0.909, so the strategy runs less benchmark exposure and the
beta-adjusted intercept comes out slightly above zero. It does not change
the conclusion (t-stat 0.43), but it is the reason the raw table and the
regression appear to disagree, and it is stated in the README rather than
smoothed over.

## Robustness grid

`python run_robustness.py` writes the five `examples/robustness*` files.

- **The grid was fixed before it was run.** The parameter values and the test
  went into git (commit "define the parameter grid and the max-t test before
  running either") before the first run on real data. I already knew the baseline result, and
  the report says so.
- **11 months is in the grid** because it is the length of Ken French's
  "prior 2-12" window, and this repo's baseline is one month longer.
- **Max-t bootstrap, not a deflated Sharpe ratio.** The deflated Sharpe ratio
  needs the number of independent trials. 900 cells that hold similar
  portfolios are far fewer than 900 independent trials, and any figure I put
  in would be a guess. The bootstrap resamples all cells together, so it takes
  their correlation from the data. It also tests the same alpha as the
  headline instead of a Sharpe ratio.
- **Does the bootstrap keep its promise?** On 2,000 simulated datasets without
  any alpha (30 correlated cells, 199 resamples, the generator in
  `tests/test_robustness.py`) it rejects 5.1% of the time with 316 months and
  6.0% with 106 months, the length of a sub-period. Comparing the best cell
  with 1.96 would reject 27% and 31% of the time. The test suite repeats this
  with 200 datasets to stay fast.
- **Both tails are reported.** The question is one-sided (does anything beat the
  benchmark?), but the CSV shows cells with t < -1.96, so the report counts them
  and gives the worst cell its own hurdle from the same resamples.
- **Every cell uses the baseline's months** and starts from cash in March
  2000. Shorter formation windows could start earlier, but then differences
  between cells would mix parameters with sample.
- **Quarterly and half-yearly rebalancing use fixed calendar months.** Between
  trades the weights drift with prices and cost nothing.
- **The end date is pinned** to that of the baseline report, so the grid's
  baseline cell equals the headline numbers.

## Possible next steps (not started, not required for "done")

- Long-short variant (`--n-short`) is implemented and tested but not run/
  reported by default -- could add a second committed example.
- Individual-stock universe (S&P sector constituents) would need explicit
  point-in-time index membership to avoid materially worse survivorship bias
  than the ETF universe -- deliberately out of scope here.
- Rolling/expanding-window walk-forward re-estimation of the factor regression
  (currently a single full-sample regression) would show whether the
  (already-insignificant) alpha is stable over time.
