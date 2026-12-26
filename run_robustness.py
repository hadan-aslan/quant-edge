#!/usr/bin/env python
"""Robustness grid around the pre-specified momentum backtest.

Usage:
    python run_robustness.py

Runs 900 parameter and cost combinations over the full sample and three
sub-periods, corrects for multiple testing, and writes the results to examples/.
The default end date is the one of the committed baseline report, so the grid
and the headline numbers use the same months.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from quant_edge import robustness as rb
from quant_edge import robustness_report as rr
from quant_edge.data import DataFetchError, load_dataset
from quant_edge.signals import momentum_signal

MEAN_BLOCK = 6.0
SEED = 20260701
WORKERS = 4  # each process reserves about 570 MB; twelve ran out of memory


def main(workers: int = 1) -> int:
    """Run the analysis. More than one worker needs a `__main__` guard in the calling program."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--end", default="2026-07-01", help="Data end date (exclusive), YYYY-MM-DD")
    p.add_argument("--n-boot", type=int, default=5000, help="Bootstrap resamples per window")
    p.add_argument("--output-dir", type=Path, default=REPO_ROOT / "examples")
    args = p.parse_args()

    try:
        dataset = load_dataset(start="1999-01-01", end=args.end)
    except DataFetchError as exc:
        print(f"ERROR: {exc}")
        return 1
    if dataset.factors_monthly is None:
        print(f"ERROR: no factor data, and alpha needs the risk-free rate: {dataset.factors_error}")
        return 1
    factors = dataset.factors_monthly
    returns = dataset.prices_monthly.pct_change()

    # Same sample as run_backtest.py: from the baseline's first month in the
    # market to the last month with a published risk-free rate.
    first_signal = momentum_signal(returns, rb.BASELINE["formation"], rb.BASELINE["skip"]).dropna().index[0]
    sample = returns.index[(returns.index > first_signal) & returns.index.isin(factors.index)]

    grid = rb.run_grid(returns, sample)
    print(f"{len(grid.cells)} cells, {sample[0].date()} to {sample[-1].date()} ({len(sample)} months)")
    with ProcessPoolExecutor(workers) if workers > 1 else nullcontext() as pool:
        pool_map = pool.map if pool else map
        cells, summary = rb.evaluate(grid, factors, args.n_boot, MEAN_BLOCK, SEED, pool_map)
        blocks = rb.block_length_check(grid, factors, (3.0, 12.0), args.n_boot, SEED, pool_map)

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    cells.to_csv(out / "robustness_grid.csv", index=False, float_format="%.7f", lineterminator="\n")
    rr.plot_heatmap(cells, out / "robustness_heatmap.png")
    rr.plot_distribution(cells, summary, out / "robustness_distribution.png")
    report = rr.build_markdown(cells, summary, blocks, args.n_boot, MEAN_BLOCK)
    (out / "robustness.md").write_text(report, encoding="utf-8", newline="\n")
    rr.build_summary_pdf(cells, summary, out / "robustness_summary.pdf")

    print("\n" + rr.window_table(summary))
    print("\n" + rr.verdict(summary))
    print("\n" + rr.lower_tail_table(summary))
    print("\n" + rr.lower_verdict(summary))
    print(f"\nWrote robustness.md, robustness_grid.csv, two charts and robustness_summary.pdf to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(WORKERS))
