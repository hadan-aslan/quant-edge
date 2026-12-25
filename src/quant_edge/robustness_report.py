"""Charts, markdown report and one-page PDF for the robustness grid.

Every number in the text is filled in from the results, and the verdict is
chosen by the p-value, so the wording cannot drift from the run it describes.
No output names the best cell; the CSV has all of them.
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

from . import robustness as rb

INK, MUTED, GRID, BLUE = "#191919", "#666666", "#e4e4e4", "#257de0"
DIVERGING = LinearSegmentedColormap.from_list("rd_gy_bu", ["#ec4647", "#efefef", "#257de0"])
FREQUENCY = {1: "Monthly", 3: "Quarterly", 6: "Half-yearly"}
SPAN, CARHART = "vs. equal weight", "Carhart 4-factor"


def _row(summary: pd.DataFrame, window: str = rb.FULL_SAMPLE, test: str = SPAN) -> pd.Series:
    return summary[(summary["window"] == window) & (summary["test"] == test)].iloc[0]


def heatmap_table(cells: pd.DataFrame) -> pd.DataFrame:
    """Full-sample t-stats at the baseline cost, grouped by frequency and by skip."""
    d = cells[(cells["window"] == rb.FULL_SAMPLE) & (cells["cost_bps"] == rb.BASELINE["cost_bps"])]
    table = d.pivot(index=["rebalance_every", "n_long"], columns=["skip", "formation"], values="t_stat")
    return table.sort_index(axis=0).sort_index(axis=1)


def plot_heatmap(cells: pd.DataFrame, out_path: Path) -> None:
    """t-stat of alpha for the 150 strategies at the baseline cost, full sample."""
    table = heatmap_table(cells)

    fig, ax = plt.subplots(figsize=(9, 7.6))
    # Blank strips between the skip and frequency groups.
    xs = [i + 0.4 * (i // len(rb.FORMATION_MONTHS)) for i in range(table.shape[1])]
    ys = [i + 0.4 * (i // len(rb.N_LONG)) for i in range(table.shape[0])]
    for y, (every, n_long) in zip(ys, table.index):
        for x, (skip, formation) in zip(xs, table.columns):
            t = table.loc[(every, n_long), (skip, formation)]
            color = DIVERGING(np.clip((t + 2) / 4, 0, 1))
            ax.add_patch(Rectangle((x, y), 0.96, 0.96, facecolor=color, linewidth=0))
            ax.text(x + 0.48, y + 0.5, _signed(t, ".1f"),
                    ha="center", va="center", fontsize=8.5, color=INK)
            if (formation, skip, n_long, every) == tuple(rb.BASELINE[p] for p in rb.PARAMS[:4]):
                ax.add_patch(Rectangle((x, y), 0.96, 0.96, fill=False, edgecolor=INK, linewidth=2.2))
    ax.set_xlim(-0.05, xs[-1] + 1)
    ax.set_ylim(ys[-1] + 1, -0.05)
    ax.set_xticks([x + 0.48 for x in xs], [f for _, f in table.columns])
    ax.set_yticks([y + 0.48 for y in ys], [n for _, n in table.index])
    ax.set_xlabel("Formation window in months", color=MUTED)
    ax.set_ylabel("Number of sectors held", color=MUTED, labelpad=8)
    ax.tick_params(length=0, colors=MUTED)
    ax.spines[:].set_visible(False)
    half = len(rb.FORMATION_MONTHS)
    for i, label in enumerate(["No skipped month", "One month skipped"]):
        ax.text(np.mean(xs[i * half : (i + 1) * half]) + 0.48, -0.25, label, ha="center", fontsize=10, color=INK)
    n = len(rb.N_LONG)
    for i, every in enumerate(rb.REBALANCE_EVERY):
        ax.text(xs[-1] + 1.15, np.mean(ys[i * n : (i + 1) * n]) + 0.48, FREQUENCY[every],
                rotation=270, va="center", fontsize=10, color=INK)
    fig.suptitle(f"{int((table > 1.96).to_numpy().sum())} of {table.size} strategies reach a t-stat of 1.96",
                 x=0.075, y=0.975, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.text(0.075, 0.925, "t-stat of alpha against the equal-weight benchmark, full sample, "
             f"{rb.BASELINE['cost_bps']} bps cost.\nBlue is above zero, red below. "
             "The outlined cell is the pre-specified baseline.", ha="left", va="center", fontsize=9.5, color=MUTED)
    fig.subplots_adjust(left=0.075, right=0.955, top=0.86, bottom=0.075)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_distribution(
    cells: pd.DataFrame, summary: pd.DataFrame, out: Path | io.BytesIO, plain: bool = False
) -> None:
    """Histogram of all full-sample t-stats with the two hurdles.

    `plain` is the version for the one-page summary: no title, no jargon.
    """
    s = _row(summary)
    t = cells.loc[cells["window"] == rb.FULL_SAMPLE, "t_stat"]

    fig, ax = plt.subplots(figsize=(9, 4.6))
    counts, *_ = ax.hist(t, bins=np.arange(-3, 3.61, 0.2), color=BLUE, rwidth=0.9)
    top = counts.max()
    ax.set_ylim(0, top * 1.32)
    for x, label, height in [
        (s["baseline_t"], f"{'Original settings' if plain else 'Baseline'}\n{s['baseline_t']:.2f}", 1.10),
        (1.96, f"Hurdle for one\n{'version' if plain else 'single test'}, 1.96", 0.80),
        (s["critical_t"], f"Hurdle for the best\nof {len(t)}, {s['critical_t']:.2f}", 0.80),
    ]:
        ax.plot([x, x], [0, top * height], color=INK, linewidth=1.4)
        ax.text(x, top * (height + 0.02), label, ha="center", va="bottom", fontsize=9.5, color=INK,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.set_xlim(-3, 3.8)
    ax.set_xlabel("Evidence that a version beats the yardstick (t-statistic)" if plain
                  else "t-stat of alpha against the equal-weight benchmark", color=MUTED)
    ax.set_ylabel(f"Number of {'versions' if plain else 'cells'}", color=MUTED)
    ax.tick_params(length=0, colors=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    if plain:
        fig.subplots_adjust(left=0.075, right=0.995, top=0.99, bottom=0.12)
    else:
        n_clear = s["n_t_above_1.96"]
        fig.suptitle(f"{s['share_positive']:.0%} of {len(t)} cells have a positive alpha, "
                     f"{n_clear or 'none'} a t-stat above 1.96",
                     x=0.075, y=0.965, ha="left", fontsize=14, color=INK, fontweight="bold")
        fig.text(0.075, 0.885, f"All parameter and cost combinations, {s['start']:%Y-%m} to {s['end']:%Y-%m}",
                 ha="left", va="center", fontsize=9.5, color=MUTED)
        fig.subplots_adjust(left=0.075, right=0.975, top=0.86, bottom=0.12)
    fig.savefig(out, dpi=200 if plain else 150, format="png")
    plt.close(fig)


def verdict(summary: pd.DataFrame) -> str:
    span = summary[summary["test"] == SPAN]
    hits = span[span["p_max_t"] < 0.05]
    if hits.empty:
        return (
            "The null result does not depend on the parameters I fixed. In no window does the "
            "best cell stand out from what luck alone produces in a grid of this size (5% level)."
        )
    return (
        "The null result does not hold everywhere: the best cell is better than chance "
        f"explains at the 5% level in {', '.join(hits['window'])}."
    )


def lower_verdict(summary: pd.DataFrame) -> str:
    hits = summary[summary["p_min_t"] < 0.05]
    if hits.empty:
        return (
            "In no row is the worst cell worse than luck alone explains at the 5% level, so the grid "
            "does not show\nthat any version reliably loses to the benchmark either."
        )
    names = ", ".join(f"{s['window']} ({s['test']})" for _, s in hits.iterrows())
    return f"The worst cell is worse than luck alone explains at the 5% level in: {names}."


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def _signed(x: float, fmt: str) -> str:
    """Format, but never print a negative zero."""
    text = format(x, fmt)
    return text.replace("-", "", 1) if not any(c in "123456789" for c in text) else text


def _row_name(s: pd.Series) -> str:
    return s["window"] if s["test"] == SPAN else f"{s['window']}, Carhart alpha"


def lower_tail_table(summary: pd.DataFrame) -> str:
    return _table(
        ["Window", "t < -1.96", "Smallest t", "Lower hurdle", "p-value"],
        [[_row_name(s), f"{s['n_t_below_-1.96']} of {s['n_cells']}", f"{s['min_t']:.2f}",
          f"{s['critical_t_low']:.2f}", f"{s['p_min_t']:.2f}"] for _, s in summary.iterrows()],
    )


def window_table(summary: pd.DataFrame) -> str:
    header = ["Window", "Months", "Alpha > 0", "Median alpha", "Middle 90% of alphas", "Median t",
              "t > 1.96", "Largest t", "Hurdle", "p-value"]
    rows = []
    for _, s in summary.iterrows():
        rows.append([
            _row_name(s), str(s["n_months"]), f"{s['share_positive']:.0%}", _signed(s["median_alpha"], "+.2%"),
            f"{s['alpha_p05']:+.1%} to {s['alpha_p95']:+.1%}", _signed(s["median_t"], ".2f"),
            f"{s['n_t_above_1.96']} of {s['n_cells']}", f"{s['max_t']:.2f}",
            f"{s['critical_t']:.2f}", f"{s['p_max_t']:.2f}",
        ])
    return _table(header, rows)


def parameter_table(cells: pd.DataFrame, only: str | None = None) -> str:
    names = {"formation": "Formation, months", "skip": "Skipped months", "n_long": "Sectors held",
             "rebalance_every": "Rebalanced every, months", "cost_bps": "Cost, bps"}
    d = rb.by_parameter(cells)
    d = d[d["parameter"] == only] if only else d
    return _table(
        ["Parameter", "Value", "Cells", "Alpha > 0", "Median alpha", "Median t"],
        [[names[r.parameter], str(r.value), str(r.n_cells), f"{r.share_positive:.0%}",
          _signed(r.median_alpha, "+.2%"), _signed(r.median_t, ".2f")] for r in d.itertuples()],
    )


def build_markdown(cells: pd.DataFrame, summary: pd.DataFrame, blocks: dict[float, float],
                   n_boot: int, mean_block: float) -> str:
    s = _row(summary)
    full = cells[cells["window"] == rb.FULL_SAMPLE]
    best_by_skip = full.groupby("skip")["t_stat"].max()
    sub_carhart = cells.loc[cells["window"] != rb.FULL_SAMPLE, "carhart_t_stat"]
    other = ", ".join(f"{p:.2f} with {b:g}-month blocks" for b, p in blocks.items())
    return f"""# Robustness grid

{verdict(summary)}

The baseline is unchanged: 12-month formation, 1 skipped month, top 3, monthly, 10 bps.
Its alpha against equal weight is {s['baseline_alpha']:+.2%} a year with a t-stat of {s['baseline_t']:.2f}.
{s['share_below_baseline']:.0%} of the grid has a lower t-stat than that. The grid tests the null result.
I do not use it to choose parameters, and this report does not name the best cell.
Every cell is in [robustness_grid.csv](robustness_grid.csv).

## What is varied

| Parameter | Values |
|---|---|
| Formation window | {', '.join(map(str, rb.FORMATION_MONTHS))} months |
| Skipped month | {' or '.join(map(str, rb.SKIP_MONTHS))} |
| Sectors held | {', '.join(map(str, rb.N_LONG))} |
| Rebalancing | monthly, quarterly (March, June, September, December), half-yearly (June, December) |
| Cost | {', '.join(map(str, rb.COST_BPS))} bps per unit of one-way turnover (half of that on each side of a trade) |
| Window | full sample and three sub-periods of about nine years |

That is {s['n_cells']} cells per window. All of them enter from cash in {s['start']:%B %Y} and use the same months.

## Result by window

{window_table(summary)}

Alpha is annualized, net of cost, and comes from the spanning regression on the equal-weight
benchmark; the Carhart row uses the four-factor regression. Newey-West errors, 3 lags.

![Histogram of the t-stats](robustness_distribution.png)

![Heatmap of t-stats by parameter](robustness_heatmap.png)

## Result by parameter, full sample

{parameter_table(cells)}

These are averages over everything else in the grid. They show how sensitive the result is,
and they are not a recommendation for a value.

## Correction for multiple testing

The largest of {s['n_cells']} t-stats is high by construction. The hurdle in the table is the
t-stat the best cell needs for a 5% error rate over the whole grid. It comes from a max-t
bootstrap: I set every alpha to zero, resample whole months in blocks of {mean_block:g} on average,
the same months for all cells, and record the largest t-stat of each of {n_boot:,} resamples.
The p-value is the share of resamples whose largest t-stat is at least as high as the one I
observed. For the full sample it is {s['p_max_t']:.2f}, and {other}.

The same resamples show why the share of positive alphas is weak evidence. The cells hold
similar portfolios, so they rise and fall together: with no alpha anywhere, the share lies between
{s['null_share_p05']:.0%} and {s['null_share_p95']:.0%} in nine of ten resamples. I observe {s['share_positive']:.0%}.

## The lower tail

The test above is one-sided. It asks whether any cell beats the benchmark, because that is the
claim a momentum strategy makes. Some cells also do worse than the benchmark with a t-stat below
-1.96 when judged alone. The same resamples give a hurdle for the worst cell, again at 5%:

{lower_tail_table(summary)}

{lower_verdict(summary)}
The cells pay trading costs and the benchmark does not, which pulls every t-stat with a cost above
0 bps down.

## Limits

- The sample is small for this question. The baseline alpha has a standard error of
  {s['baseline_se']:.1%} a year, so the grid hurdle of {s['critical_t']:.2f} corresponds to an alpha of about
  {s['baseline_se'] * s['critical_t']:.1%} a year. A smaller real edge would probably have gone undetected.
- I chose the grid after I knew the baseline result. The values and the test were committed
  before the first run on real data.
- Quarterly and half-yearly trading use fixed calendar months. Other starting months give
  other returns, and I did not vary them.
- The p-values are per window and per tail. They are not corrected for looking at several windows
  or at both tails.
- The CSV also holds Carhart t-stats for the three sub-periods, from {sub_carhart.min():.2f} to {sub_carhart.max():.2f}. I did
  not run the max-t test on them, so they carry no conclusion here.
- The {(full['skip'] == 0).sum()} cells without a skipped month assume a trade at the same month-end close that ends
  the signal. No future return enters the signal, but I would have had to know that price and trade
  at it in the same moment. The {(full['skip'] == 1).sum()} cells with a skipped month leave a full month in between.
  Over the full sample their t-stats reach at most {best_by_skip[1]:.2f}, against {best_by_skip[0]:.2f} without the skip.
- Everything in the [limitations of the main report](report.md) applies here as well, including
  the benchmark that carries no costs and the nine-sector universe. The extra month of buffer in
  point 2 there exists only in cells with a skipped month.
"""


def build_summary_pdf(cells: pd.DataFrame, summary: pd.DataFrame, out_path: Path) -> None:
    """One A4 page for readers without a statistics background."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table

    s = _row(summary)
    subs = summary[(summary["test"] == SPAN) & (summary["window"] != rb.FULL_SAMPLE)]
    lucky = subs.loc[subs["n_t_above_1.96"].idxmax()] if len(subs) else s
    n = s["n_cells"]
    years = f"{s['n_months'] / 12:.0f} years"
    chart = io.BytesIO()
    plot_distribution(cells, summary, chart, plain=True)

    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.2, leading=14.4, textColor=HexColor(INK))
    head = ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=11, spaceBefore=8, spaceAfter=2)
    title = ParagraphStyle("title", parent=head, fontSize=18, leading=22, spaceBefore=0)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=HexColor(MUTED))
    figure = ParagraphStyle("figure", parent=title, textColor=HexColor(INK))

    holds = (summary.loc[summary["test"] == SPAN, "p_max_t"] >= 0.05).all()
    headline = ("Buying last year's winning sectors: no reliable gain in any version I tried" if holds
                else "Buying last year's winning sectors: the result depends on the version")

    def para(text: str) -> Paragraph:
        return Paragraph(text, body)

    figures = Table(
        [[Paragraph(v, figure) for v in (f"{n}", f"{s['share_positive']:.0%}", f"{s['n_t_above_1.96']}")],
         [Paragraph(v, small) for v in (
             f"versions of the strategy tested on the same {years}",
             "of them did better than simply holding all nine sectors, after adjusting for market exposure and costs",
             "of them did so clearly enough to pass the usual statistical test")]],
        colWidths=[58 * mm] * 3, hAlign="LEFT",
    )
    figures.setStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                      ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1),
                      ("BOTTOMPADDING", (0, 0), (-1, -1), 1)])

    width = 174 * mm
    story = [
        Paragraph(headline, title),
        Spacer(1, 4),
        para("Momentum investing means buying what has risen most recently. I tested it on the nine original "
             "US sector funds, from technology to utilities. Each month the strategy buys the three sectors "
             "with the best past year. The yardstick is owning all nine in equal parts, which needs no "
             "forecast. In my first study the strategy did not reliably beat that yardstick."),
        Paragraph("The question on this page", head),
        para("Was that down to the settings? A year of history, three sectors and monthly trading are "
             "conventions. So I changed them all: how far back to look, whether to ignore the latest month, "
             "how many sectors to hold, how often to trade, and what trading costs."),
        Spacer(1, 7), figures,
        Spacer(1, 4),
        Image(chart, width=width, height=width * 4.6 / 9),
        para("Each bar counts versions. Further right means stronger evidence that the version beats the "
             "yardstick, and zero means no difference. The first hurdle on the right applies to a single version "
             f"tested on its own, the second to the best of {n}. On the left, {s['n_t_below_-1.96']} versions look clearly "
             "worse than the yardstick when judged alone, "
             + ("also within what luck produces." if s["p_min_t"] >= 0.05 else "more than luck explains.")),
        Paragraph("Why one good version would not be proof", head),
        para(f"Whoever tries {n} versions will find some that look good by luck. In {lucky['window']}, "
             f"{lucky['n_t_above_1.96']} versions pass the usual test when each is judged alone. I therefore simulated "
             f"grids of the same size in which no version has any edge. The best version of such a grid is at least "
             f"as good as my best one {lucky['p_max_t']:.0%} of the time in that period, and "
             f"{s['p_max_t']:.0%} of the time over the full sample. "
             + ("That is well within what luck produces." if holds else "Where this falls below 5%, luck is an unlikely explanation.")),
        Paragraph("What this does not show", head),
        para(f"It does not prove that momentum never works. Nine sectors and {years} are little data: an advantage "
             f"below roughly {s['baseline_se'] * s['critical_t']:.0%} a year could easily have gone unnoticed. Studies with hundreds of "
             "single stocks ask a different question. And the original settings remain the result of the study. "
             "I did not swap them for a version that looks better in hindsight."),
        Spacer(1, 7),
        Paragraph(f"Hadan Aslan, quant-edge. Data: Yahoo Finance prices and the Ken French Data Library, "
                  f"{s['start']:%B %Y} to {s['end']:%B %Y}. Costs between 0 and 0.50% of the portfolio each time it is "
                  "replaced completely. Method and all results: robustness.md. Research project, not investment advice.", small),
    ]
    SimpleDocTemplate(
        str(out_path), pagesize=A4, invariant=1, title="Sector momentum: robustness in plain language",
        author="Hadan Aslan", leftMargin=18 * mm, rightMargin=18 * mm, topMargin=12 * mm, bottomMargin=10 * mm,
    ).build(story)
