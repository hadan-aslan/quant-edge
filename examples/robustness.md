# Robustness grid

The null result does not depend on the parameters I fixed. In no window does the best cell stand out from what luck alone produces in a grid of this size (5% level).

The baseline is unchanged: 12-month formation, 1 skipped month, top 3, monthly, 10 bps.
Its alpha against equal weight is +0.56% a year with a t-stat of 0.43.
82% of the grid has a lower t-stat than that. The grid tests the null result.
I do not use it to choose parameters, and this report does not name the best cell.
Every cell is in [robustness_grid.csv](robustness_grid.csv).

## What is varied

| Parameter | Values |
|---|---|
| Formation window | 3, 6, 9, 11, 12 months |
| Skipped month | 0 or 1 |
| Sectors held | 1, 2, 3, 4, 5 |
| Rebalancing | monthly, quarterly (March, June, September, December), half-yearly (June, December) |
| Cost | 0, 10, 20, 30, 40, 50 bps per unit of one-way turnover (half of that on each side of a trade) |
| Window | full sample and three sub-periods of about nine years |

That is 900 cells per window. All of them enter from cash in March 2000 and use the same months.

## Result by window

| Window | Months | Alpha > 0 | Median alpha | Middle 90% of alphas | Median t | t > 1.96 | Largest t | Hurdle | p-value |
|---|---|---|---|---|---|---|---|---|---|
| Full sample | 316 | 39% | -0.25% | -2.0% to +1.3% | -0.18 | 0 of 900 | 1.91 | 3.10 | 0.48 |
| Full sample, Carhart alpha | 316 | 19% | -0.91% | -2.8% to +0.6% | -0.58 | 0 of 900 | 1.10 | 3.06 | 0.83 |
| 2000-2008 | 106 | 50% | 0.00% | -2.9% to +2.8% | 0.00 | 0 of 900 | 1.73 | 3.56 | 0.56 |
| 2009-2017 | 108 | 31% | -0.90% | -6.0% to +1.8% | -0.47 | 0 of 900 | 1.79 | 3.43 | 0.57 |
| 2018-2026 | 102 | 49% | -0.04% | -2.7% to +6.1% | -0.02 | 23 of 900 | 2.21 | 3.31 | 0.33 |

Alpha is annualized, net of cost, and comes from the spanning regression on the equal-weight
benchmark; the Carhart row uses the four-factor regression. Newey-West errors, 3 lags.

![Histogram of the t-stats](robustness_distribution.png)

![Heatmap of t-stats by parameter](robustness_heatmap.png)

## Result by parameter, full sample

| Parameter | Value | Cells | Alpha > 0 | Median alpha | Median t |
|---|---|---|---|---|---|
| Formation, months | 3 | 180 | 19% | -0.74% | -0.48 |
| Formation, months | 6 | 180 | 48% | -0.04% | -0.04 |
| Formation, months | 9 | 180 | 37% | -0.26% | -0.18 |
| Formation, months | 11 | 180 | 52% | +0.12% | 0.05 |
| Formation, months | 12 | 180 | 40% | -0.27% | -0.19 |
| Skipped months | 0 | 450 | 41% | -0.26% | -0.18 |
| Skipped months | 1 | 450 | 38% | -0.25% | -0.17 |
| Sectors held | 1 | 180 | 46% | -0.10% | -0.03 |
| Sectors held | 2 | 180 | 34% | -0.52% | -0.30 |
| Sectors held | 3 | 180 | 36% | -0.36% | -0.26 |
| Sectors held | 4 | 180 | 39% | -0.22% | -0.19 |
| Sectors held | 5 | 180 | 41% | -0.15% | -0.17 |
| Rebalanced every, months | 1 | 300 | 45% | -0.11% | -0.07 |
| Rebalanced every, months | 3 | 300 | 38% | -0.26% | -0.18 |
| Rebalanced every, months | 6 | 300 | 34% | -0.43% | -0.31 |
| Cost, bps | 0 | 150 | 61% | +0.27% | 0.17 |
| Cost, bps | 10 | 150 | 53% | +0.03% | 0.02 |
| Cost, bps | 20 | 150 | 43% | -0.13% | -0.09 |
| Cost, bps | 30 | 150 | 32% | -0.33% | -0.21 |
| Cost, bps | 40 | 150 | 25% | -0.51% | -0.34 |
| Cost, bps | 50 | 150 | 21% | -0.73% | -0.51 |

These are averages over everything else in the grid. They show how sensitive the result is,
and they are not a recommendation for a value.

## Correction for multiple testing

The largest of 900 t-stats is high by construction. The hurdle in the table is the
t-stat the best cell needs for a 5% error rate over the whole grid. It comes from a max-t
bootstrap: I set every alpha to zero, resample whole months in blocks of 6 on average,
the same months for all cells, and record the largest t-stat of each of 5,000 resamples.
The p-value is the share of resamples whose largest t-stat is at least as high as the one I
observed. For the full sample it is 0.48, and 0.50 with 3-month blocks, 0.43 with 12-month blocks.

The same resamples show why the share of positive alphas is weak evidence. The cells hold
similar portfolios, so they rise and fall together: with no alpha anywhere, the share lies between
9% and 91% in nine of ten resamples. I observe 39%.

## The lower tail

The test above is one-sided. It asks whether any cell beats the benchmark, because that is the
claim a momentum strategy makes. Some cells also do worse than the benchmark with a t-stat below
-1.96 when judged alone. The same resamples give a hurdle for the worst cell, again at 5%:

| Window | t < -1.96 | Smallest t | Lower hurdle | p-value |
|---|---|---|---|---|
| Full sample | 3 of 900 | -2.23 | -3.12 | 0.32 |
| Full sample, Carhart alpha | 7 of 900 | -2.19 | -3.44 | 0.40 |
| 2000-2008 | 11 of 900 | -2.69 | -3.12 | 0.12 |
| 2009-2017 | 50 of 900 | -3.06 | -3.62 | 0.12 |
| 2018-2026 | 2 of 900 | -2.07 | -3.66 | 0.46 |

In no row is the worst cell worse than luck alone explains at the 5% level, so the grid does not show
that any version reliably loses to the benchmark either.
The cells pay trading costs and the benchmark does not, which pulls every t-stat with a cost above
0 bps down.

## Limits

- The sample is small for this question. The baseline alpha has a standard error of
  1.3% a year, so the grid hurdle of 3.10 corresponds to an alpha of about
  4.0% a year. A smaller real edge would probably have gone undetected.
- I chose the grid after I knew the baseline result. The values and the test were committed
  before the first run on real data.
- Quarterly and half-yearly trading use fixed calendar months. Other starting months give
  other returns, and I did not vary them.
- The p-values are per window and per tail. They are not corrected for looking at several windows
  or at both tails.
- The CSV also holds Carhart t-stats for the three sub-periods, from -3.72 to 2.55. I did
  not run the max-t test on them, so they carry no conclusion here.
- The 450 cells without a skipped month assume a trade at the same month-end close that ends
  the signal. No future return enters the signal, but I would have had to know that price and trade
  at it in the same moment. The 450 cells with a skipped month leave a full month in between.
  Over the full sample their t-stats reach at most 1.52, against 1.91 without the skip.
- Everything in the [limitations of the main report](report.md) applies here as well, including
  the benchmark that carries no costs and the nine-sector universe. The extra month of buffer in
  point 2 there exists only in cells with a skipped month.
