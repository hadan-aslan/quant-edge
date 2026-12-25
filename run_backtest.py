#!/usr/bin/env python
"""quant-edge CLI: run the default cross-sectional 12-1 momentum backtest
over the 9 original SPDR sector ETFs, and write a report + equity-curve plot.

Usage:
    python run_backtest.py
    python run_backtest.py --start 2000-01-01 --cost-bps 15 --n-long 3

Parameters are fixed from academic convention by default (see README /
LIMITATIONS) -- CLI flags exist for transparency and sensitivity-checking,
not for tuning-until-it-looks-good on this exact sample.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "src"))

import pandas as pd

from quant_edge import metrics as qm
from quant_edge.attribution import run_factor_attribution, run_spanning_regression
from quant_edge.backtest import equal_weight_benchmark, run_backtest
from quant_edge.data import SECTOR_ETFS, DataFetchError, load_dataset
from quant_edge.report import build_report, plot_equity_curves
from quant_edge.signals import build_target_weights, momentum_signal


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", default="1999-01-01", help="Data start date (YYYY-MM-DD)")
    p.add_argument("--end", default=None, help="Data end date (YYYY-MM-DD), default = today")
    p.add_argument("--lookback", type=int, default=12, help="Momentum lookback months")
    p.add_argument("--skip", type=int, default=1, help="Months skipped before formation")
    p.add_argument("--n-long", type=int, default=3, help="Number of long positions (top-N)")
    p.add_argument("--n-short", type=int, default=0, help="Number of short positions (bottom-N)")
    p.add_argument("--cost-bps", type=float, default=10.0, help="One-way cost, bps of turnover")
    p.add_argument(
        "--oos-start",
        default="2013-01-01",
        help="Out-of-sample window start (stability check only, not a tuning split)",
    )
    p.add_argument("--output-dir", default=str(REPO_ROOT / "examples"), help="Report/plot output dir")
    p.add_argument(
        "--no-factors", action="store_true", help="Skip the factor download and attribution entirely"
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    print(f"Loading data from {args.start} to {args.end or 'today'} ...")
    try:
        dataset = load_dataset(start=args.start, end=args.end, include_factors=not args.no_factors)
    except DataFetchError as exc:
        print(f"ERROR: {exc}")
        return 1
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    prices = dataset.prices_monthly
    returns = prices.pct_change()
    benchmark_returns = dataset.benchmark_monthly.pct_change()

    print(f"Universe: {list(prices.columns)} ({len(prices)} months of price data)")

    signal = momentum_signal(returns, lookback=args.lookback, skip=args.skip)
    weights = build_target_weights(signal, n_long=args.n_long, n_short=args.n_short)
    result = run_backtest(returns, weights, cost_bps=args.cost_bps)

    ew_returns = equal_weight_benchmark(returns)

    # Align everything to the window where the strategy is actually invested
    # (drop the burn-in period where it's flat by construction) -- fair,
    # like-for-like comparison across strategy/benchmarks.
    active_mask = result.applied_weights.abs().sum(axis=1) > 0
    if not active_mask.any():
        print("ERROR: strategy never became active (insufficient history) -- aborting.")
        return 1
    active_start = active_mask.idxmax()
    print(f"Strategy first active month: {active_start.date()}")

    idx = result.net_returns.index[result.net_returns.index >= active_start]

    # One sample for every number in this report.
    #
    # Sharpe is an excess-return metric, so it needs RF; CAGR, vol and
    # drawdown do not. Ken French publishes the factor file with roughly two
    # months' lag, so RF ends before the price data does, and the Sharpe
    # computation used to drop those trailing months on its own while the
    # other columns kept them. The table then printed metrics from two
    # different samples side by side as if they were one. Trimming the whole
    # evaluation window to the months where RF exists costs a couple of
    # months of history and buys a table whose columns are comparable to
    # each other -- and one index shared by the metrics, the factor
    # regression and the spanning regression.
    rf_all = dataset.factors_monthly["RF"] if dataset.factors_monthly is not None else None
    rf_trim_note = None
    if rf_all is not None:
        rf_covered = rf_all.reindex(idx).dropna().index
        if len(rf_covered) == 0:
            print("ERROR: no overlap between the strategy window and the risk-free rate -- aborting.")
            return 1
        n_dropped = len(idx) - len(rf_covered)
        if n_dropped:
            print(
                f"Trimming {n_dropped} month(s) with no published risk-free rate "
                f"({idx[-1].date()} -> {rf_covered[-1].date()}) so every metric "
                f"uses the same sample."
            )
            rf_trim_note = (
                f"{n_dropped} month(s) dropped because Ken French's factor file "
                f"(and with it RF) ends before the price data does. Every number "
                f"in this report uses the same {len(rf_covered)} months."
            )
        idx = rf_covered

    strat_net = result.net_returns.loc[idx]
    strat_gross = result.gross_returns.loc[idx]
    turnover = result.turnover.loc[idx]
    ew = ew_returns.reindex(idx)
    spy = benchmark_returns.reindex(idx)

    rf_series = rf_all.reindex(idx) if rf_all is not None else None

    def _metrics(r, rf=None, to=None):
        return qm.summarize(r, risk_free=(rf if rf is not None else 0.0), turnover=to)

    metrics_rows = {
        "Momentum strategy (net of costs)": _metrics(strat_net, rf_series, turnover),
        "Momentum strategy (gross)": _metrics(strat_gross, rf_series, turnover),
        "Equal-weight universe (benchmark)": _metrics(ew, rf_series),
        "SPY buy & hold (benchmark)": _metrics(spy, rf_series),
    }

    oos_start_ts = pd.Timestamp(args.oos_start)
    is_mask = idx < oos_start_ts
    oos_mask = idx >= oos_start_ts
    is_rows = oos_rows = None
    if is_mask.sum() >= 24 and oos_mask.sum() >= 24:
        is_rows = {
            "Momentum strategy (net)": _metrics(strat_net[is_mask], rf_series[is_mask] if rf_series is not None else None, turnover[is_mask]),
            "Equal-weight universe": _metrics(ew[is_mask], rf_series[is_mask] if rf_series is not None else None),
            "SPY buy & hold": _metrics(spy[is_mask], rf_series[is_mask] if rf_series is not None else None),
        }
        oos_rows = {
            "Momentum strategy (net)": _metrics(strat_net[oos_mask], rf_series[oos_mask] if rf_series is not None else None, turnover[oos_mask]),
            "Equal-weight universe": _metrics(ew[oos_mask], rf_series[oos_mask] if rf_series is not None else None),
            "SPY buy & hold": _metrics(spy[oos_mask], rf_series[oos_mask] if rf_series is not None else None),
        }
    else:
        print("NOTE: not enough data on one side of --oos-start for a meaningful IS/OOS split; skipping.")

    attribution = None
    attribution_error = dataset.factors_error
    if dataset.factors_monthly is not None:
        try:
            attribution = run_factor_attribution(strat_net, dataset.factors_monthly, use_momentum=True)
        except ValueError as exc:
            attribution_error = str(exc)
    elif attribution_error is None:
        attribution_error = "factor attribution disabled via --no-factors"

    # Does the equal-weight benchmark span the strategy? The headline claim of
    # this project is that the ranking adds nothing over naive equal-weight;
    # comparing two Sharpe ratios states that without an error bar, so the
    # claim gets a regression with one.
    spanning = None
    spanning_error = None
    if rf_series is not None:
        try:
            spanning = run_spanning_regression(
                strat_net, ew, rf_series, benchmark_name="equal-weight universe"
            )
        except ValueError as exc:
            spanning_error = str(exc)
    else:
        spanning_error = (
            "no risk-free series available, so excess returns could not be formed "
            "(--no-factors, or the Ken French download failed)"
        )

    plot_path = out_dir / "equity_curve.png"
    plot_equity_curves(
        {
            "Momentum (net)": strat_net,
            "Momentum (gross)": strat_gross,
            "Equal-weight universe": ew,
            "SPY buy & hold": spy,
        },
        title="Cross-Sectional 12-1 Sector Momentum vs. Benchmarks",
        out_path=plot_path,
    )
    print(f"Wrote equity curve plot to {plot_path}")

    run_config = {
        "Universe": ", ".join(f"{t} ({n})" for t, n in SECTOR_ETFS.items()),
        "Data window (active)": f"{idx[0].date()} to {idx[-1].date()} ({len(idx)} months)",
        "Momentum": f"lookback={args.lookback}m, skip={args.skip}m",
        "Portfolio": f"long top {args.n_long}"
        + (f", short bottom {args.n_short}" if args.n_short else " (long-only)"),
        "Transaction cost": f"{args.cost_bps:.1f} bps per unit one-way turnover",
        "Rebalancing": "monthly",
        "OOS split": args.oos_start if is_rows is not None else "not applied (insufficient data on one side)",
    }
    if rf_trim_note is not None:
        run_config["Sample alignment"] = rf_trim_note

    report_md = build_report(
        title="Cross-Sectional Sector Momentum -- Backtest Report",
        run_config=run_config,
        metrics_rows=metrics_rows,
        is_metrics_rows=is_rows,
        oos_metrics_rows=oos_rows,
        attribution=attribution,
        attribution_error=attribution_error,
        equity_curve_relpath=plot_path.name,
        spanning=spanning,
        spanning_error=spanning_error,
    )
    report_path = out_dir / "report.md"
    report_path.write_text(report_md, encoding="utf-8")
    print(f"Wrote report to {report_path}")

    print("\n--- Summary ---")
    for label, m in metrics_rows.items():
        print(
            f"{label:38s}  CAGR={m['CAGR']:+.2%}  Sharpe={m['Sharpe']:.2f}  "
            f"MaxDD={m['MaxDrawdown']:.2%}"
        )
    if attribution is not None:
        print(
            f"Carhart 4-factor alpha (annualized) = {attribution.alpha_annualized:+.2%}  "
            f"(t-stat={attribution.alpha_tstat:.2f}, n={attribution.n_obs})"
        )
    else:
        print(f"Factor attribution skipped: {attribution_error}")
    if spanning is not None:
        print(
            f"Spanning vs. equal-weight: alpha (annualized) = "
            f"{spanning.alpha_annualized:+.2%}  (t-stat={spanning.alpha_tstat:.2f}, "
            f"p={spanning.alpha_pvalue:.3f}, beta={spanning.beta:.3f}, n={spanning.n_obs})"
        )
    else:
        print(f"Spanning test skipped: {spanning_error}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
