"""Report assembly: metrics tables, equity-curve plot, and the markdown report.

Kept deliberately dumb (string templating, matplotlib basics) so the numbers
in the report are traceable straight back to metrics.py / attribution.py --
nothing is computed inline here that isn't tested elsewhere.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: never try to open a GUI window
import matplotlib.pyplot as plt
import pandas as pd

from . import metrics as qm
from .attribution import AttributionResult, SpanningResult

_METRIC_ORDER = [
    ("CAGR", "{:.2%}"),
    ("AnnVol", "{:.2%}"),
    ("Sharpe", "{:.2f}"),
    ("MaxDrawdown", "{:.2%}"),
    ("Calmar", "{:.2f}"),
    ("HitRate", "{:.2%}"),
    ("AnnTurnover", "{:.2%}"),
]


def plot_equity_curves(curves: dict[str, pd.Series], title: str, out_path: Path) -> None:
    """Save a log-scale growth-of-$1 chart for a set of return series."""
    fig, ax = plt.subplots(figsize=(10, 6))
    for label, series in curves.items():
        growth = qm.cumulative_growth(series)
        ax.plot(growth.index, growth.values, label=label, linewidth=1.6)
    ax.set_yscale("log")
    ax.set_title(title)
    ax.set_ylabel("Growth of $1 (log scale)")
    ax.set_xlabel("Date")
    ax.legend(loc="upper left")
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def metrics_table_markdown(rows: dict[str, dict[str, float]]) -> str:
    """rows: {row_label: metrics_dict} -> a markdown table, columns = metric names."""
    present_metrics = [name for name, _ in _METRIC_ORDER if any(name in r for r in rows.values())]
    header = "| Strategy/Benchmark | " + " | ".join(present_metrics) + " |"
    sep = "|---" * (len(present_metrics) + 1) + "|"
    lines = [header, sep]
    fmt_map = dict(_METRIC_ORDER)
    for label, r in rows.items():
        cells = []
        for name in present_metrics:
            val = r.get(name, float("nan"))
            fmt = fmt_map[name]
            cells.append("n/a" if pd.isna(val) else fmt.format(val))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def attribution_heading(result: AttributionResult | None) -> str:
    """Name the model that was actually estimated, not the factor data vendor.

    Four factors (Mkt-RF, SMB, HML, Mom) is Carhart (1997), not Fama-French
    three-factor -- the distinction matters here because the momentum loading
    is the whole point of the regression.
    """
    if result is not None and "Mom" not in result.factor_names:
        return "## Fama-French 3-factor attribution"
    return "## Carhart 4-factor (FF3 + momentum) attribution"


def attribution_table_markdown(result: AttributionResult | None, error: str | None) -> str:
    if result is None:
        reason = error or "not computed"
        return (
            "Factor attribution was **skipped**: " + reason + ". "
            "No factor data was fabricated to fill this gap -- see LIMITATIONS."
        )

    lines = [
        f"n = {result.n_obs} months, R² = {result.r_squared:.3f}",
        "",
        "| | Estimate | t-stat |",
        "|---|---|---|",
        f"| Alpha (monthly) | {result.alpha_monthly:.4%} | {result.alpha_tstat:.2f} |",
        f"| Alpha (annualized) | {result.alpha_annualized:.2%} | -- |",
    ]
    for name in result.factor_names:
        lines.append(
            f"| Beta {name} | {result.betas[name]:.3f} | {result.betas_tstat[name]:.2f} |"
        )
    lines.append("")
    lines.append(
        "Standard errors are Newey-West (HAC) with 3 lags to account for "
        "potential autocorrelation in monthly strategy returns."
    )
    return "\n".join(lines)


def spanning_table_markdown(result: SpanningResult | None, error: str | None) -> str:
    """Report the spanning regression, with the verdict derived from the p-value.

    The verdict sentence is generated from the estimate rather than written
    by hand, so the text in the report cannot drift away from the number
    above it when the sample changes.
    """
    if result is None:
        reason = error or "not computed"
        return (
            "The spanning test was **skipped**: " + reason + ". "
            "No substitute number was invented in its place -- see LIMITATIONS."
        )

    significant = result.alpha_pvalue < 0.05
    verdict = (
        "Alpha is significantly different from zero at the 5% level: the "
        "benchmark does **not** span the strategy on this sample."
        if significant
        else "Alpha is not distinguishable from zero at the 5% level: on this "
        "sample the benchmark spans the strategy, and the ranking adds "
        "nothing the benchmark could not have produced by scaling its own "
        "exposure."
    )

    return "\n".join(
        [
            "Regression of the strategy's monthly excess return on the "
            f"{result.benchmark_name}'s:",
            "",
            "    (r_strategy - rf) = alpha + beta * (r_benchmark - rf) + e",
            "",
            f"n = {result.n_obs} months, R² = {result.r_squared:.3f}",
            "",
            "| | Estimate | t-stat | p-value |",
            "|---|---|---|---|",
            f"| Alpha (monthly) | {result.alpha_monthly:.4%} | "
            f"{result.alpha_tstat:.2f} | {result.alpha_pvalue:.3f} |",
            f"| Alpha (annualized) | {result.alpha_annualized:.2%} | -- | -- |",
            f"| Beta ({result.benchmark_name}) | {result.beta:.3f} | "
            f"{result.beta_tstat:.2f} | -- |",
            "",
            verdict,
            "",
            "Why this and not a Sharpe comparison: two Sharpe ratios printed "
            "next to each other carry no standard error, so they cannot "
            "separate \"the ranking adds nothing\" from \"this sample is too "
            "small to see what it adds\". The intercept above is the part of "
            "the strategy's return the benchmark cannot reproduce by scaling "
            "itself up or down, and it comes with an error bar.",
            "",
            f"Standard errors are Newey-West (HAC) with {result.hac_lags} lags, "
            "the same convention as the factor attribution above.",
        ]
    )


LIMITATIONS_MARKDOWN = """\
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
"""


def build_report(
    *,
    title: str,
    run_config: dict[str, str],
    metrics_rows: dict[str, dict[str, float]],
    is_metrics_rows: dict[str, dict[str, float]] | None,
    oos_metrics_rows: dict[str, dict[str, float]] | None,
    attribution: AttributionResult | None,
    attribution_error: str | None,
    equity_curve_relpath: str,
    spanning: SpanningResult | None = None,
    spanning_error: str | None = None,
) -> str:
    parts = [f"# {title}", ""]

    parts.append("## Run configuration")
    parts.append("")
    for k, v in run_config.items():
        parts.append(f"- **{k}:** {v}")
    parts.append("")

    parts.append("## Performance -- full sample")
    parts.append("")
    parts.append(metrics_table_markdown(metrics_rows))
    parts.append("")

    if is_metrics_rows is not None and oos_metrics_rows is not None:
        parts.append("## Performance -- in-sample vs. out-of-sample")
        parts.append("")
        parts.append("**In-sample:**")
        parts.append("")
        parts.append(metrics_table_markdown(is_metrics_rows))
        parts.append("")
        parts.append("**Out-of-sample:**")
        parts.append("")
        parts.append(metrics_table_markdown(oos_metrics_rows))
        parts.append("")
        parts.append(
            "_Parameters are identical in both windows -- this split is a "
            "stability check, not a tuning step (see LIMITATIONS #3)._"
        )
        parts.append("")

    parts.append("## Equity curve")
    parts.append("")
    parts.append(f"![Equity curve]({equity_curve_relpath})")
    parts.append("")

    parts.append(attribution_heading(attribution))
    parts.append("")
    parts.append(attribution_table_markdown(attribution, attribution_error))
    parts.append("")

    parts.append("## Spanning test vs. the equal-weight benchmark")
    parts.append("")
    parts.append(spanning_table_markdown(spanning, spanning_error))
    parts.append("")

    parts.append(LIMITATIONS_MARKDOWN)

    return "\n".join(parts)
