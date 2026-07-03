# quant-edge -- build notes

Second portfolio flagship (DS x Finance), companion to `edgar-insight-agent`.
Scaffold/brief lived in the vault at
`areas/studium/esade-master/finance-career/projects/02-quant-edge-ds-finance/`
(brief.md picked Variant B: factor backtest). This repo is the actual
implementation; the vault folder was left untouched.

## Status: complete

All modules built, tested, and a real end-to-end run is committed under
`examples/`. `py -3.14 -m pytest -q` is green (offline suite). The two live
smoke tests (`tests/test_live_smoke.py`) require `QUANT_EDGE_LIVE_TESTS=1` and
were run manually against real yfinance + Ken French endpoints during
development -- both passed.

## Key decisions

- **Universe = 9 original SPDR sectors, not 11.** XLRE (2015) and XLC (2018)
  were dropped to keep one consistent cross-section across the whole 27-year
  sample instead of either shortening the backtest to 2018+ or silently
  changing the ranked universe's size partway through. Documented in
  `data.py`'s module docstring and the README.
- **Signal timing convention.** `momentum_signal` at month m uses returns
  [m-12, m-1] (excludes month m's own return -- "skip the last month" per the
  brief). The backtest engine then shifts weights forward *again* by one
  month before applying them to returns. That's a full extra month of
  look-ahead buffer beyond the strict minimum, chosen deliberately for
  conservatism and because it makes the no-look-ahead property trivially
  provable via truncation-invariance tests (see `tests/test_no_lookahead.py`).
- **Turnover computed with drift, not a naive weight diff.** Prior weights
  are drifted forward by realized per-asset returns before comparing to new
  targets -- otherwise turnover (and therefore cost) would be slightly
  understated every month the portfolio doesn't rebalance to identical
  weights.
- **IS/OOS split (default 2013-01-01) is a stability check, not a tuning
  step.** Parameters are identical on both sides -- see README/LIMITATIONS
  point 3. This was a deliberate choice over grid-searching parameters and
  reporting only the OOS window, which would just be data-snooping with
  extra steps.
- **Benchmarks are gross of costs; the strategy is net.** Disclosed
  explicitly rather than applying an arbitrary cost assumption to
  buy-and-hold SPY (which needs ~zero turnover) or to the equal-weight
  benchmark (whose cost would conflate "is diversification good" with "is
  monthly rebalancing worth its cost").
- **Fama-French data fetched live, never fabricated.** If the Ken French
  Data Library download fails, `data.py` raises `DataFetchError`, and
  `run_backtest.py`/`report.py` surface that as an explicit "attribution
  skipped: <reason>" in the report rather than silently omitting the section
  or inventing numbers.

## Real backtest result (committed, not cherry-picked)

1999-01 to today, 9-sector universe, long top-3, 12-1 momentum, 10bps cost,
monthly rebalancing (see `examples/report.md` for the full report):

- Momentum (net): CAGR 9.02%, Sharpe 0.53, MaxDD -43.10%
- Equal-weight benchmark: CAGR 9.40%, Sharpe 0.56, MaxDD -49.12%
- SPY buy & hold: CAGR 8.51%, Sharpe 0.50, MaxDD -50.78%
- FF alpha (annualized): -0.20%, t-stat -0.15 (n=315 months) -- not
  significant

Honest takeaway: momentum ranking does not add measurable value over naive
equal-weight diversification across only 9 sectors, net of costs, over this
sample. The strategy's main edge vs. both benchmarks is a smaller drawdown,
not a higher return. This is reported as-is in the README and report.md.

## Possible next steps (not started, not required for "done")

- Long-short variant (`--n-short`) is implemented and tested but not run/
  reported by default -- could add a second committed example.
- Individual-stock universe (S&P sector constituents) would need explicit
  point-in-time index membership to avoid materially worse survivorship bias
  than the ETF universe -- deliberately out of scope here.
- Rolling/expanding-window walk-forward re-estimation of the FF regression
  (currently a single full-sample regression) would show whether the
  (already-insignificant) alpha is stable over time.
