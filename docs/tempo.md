# Speed and size, 26 December 2026

Way back to the state before this work (the tag stays in the repository):

```
git switch -C master vor-tempo-2026-12-26
```

Measured on Windows 11, 10 cores, with other programs running. Yahoo and Ken French responses were
recorded once and replayed from disk, so no network time is included. Medians of five
runs, old and new state in turn unless noted. Shares come from a
profiler run of the old state, which slows Python code more than library code.

## Where the time went

| Place | Before | Share | Cause | Change |
|---|---|---|---|---|
| Bootstrap in `robustness.py` | 40 s in the profiler | 63 % of `run_robustness.py` | 5,000 resamples per window, repeated for two other block lengths, on one core | four worker processes |
| `run_grid` (50 weight tables, 150 backtests) | 16 s in the profiler | 25 % of `run_robustness.py` | one pandas ranking per month and table | ranking on a numpy array: 11.2 s to 1.05 s without the profiler |
| Loading statsmodels, scipy, yfinance | 6.7 s in the profiler | 81 % of `run_backtest.py` | import time of the libraries | none |

## Result

| Run | Before | After | Factor |
|---|---|---|---|
| `run_robustness.py` | 85.2 s | 32.5 s | 2.6; on a quieter machine 1.9 and 2.9 were measured |
| `run_backtest.py` | 7.7 s | 6.4 s | no proven gain, single runs ranged from 4.3 to 17.8 s |
| Test suite (75 passed, 2 skipped) | 18.7 s | 13.6 s | 1.4 |
| Lines of code without tests | 2,083 | 2,048 | |
| Lines of tests | 970 | 970 | |

The bootstrap uses the same random numbers in the same order as before. It stops at four processes: threads
gave nothing, and twelve processes ran out of memory on this machine. Only the command line uses the processes:
`main()` called from another program runs on one core, as before.

## Same results

- All output files of both scripts are byte-identical, for `run_backtest.py` with seven sets of arguments.
- 300 random price tables give the same ranking, 14 well-formed and broken input files the same table or the same error.
- No test was removed or changed.

## Known differences

The first and the last cannot be reached through the two scripts, the second only with a corrupt download.

- `build_target_weights` with a duplicate month ranks each row on its own (before: the union of both rows), with a
  duplicate column name it weights one of them (before: both). Signals stored as text are ranked as numbers if they
  can be converted (before: as text) and raise a `ValueError` otherwise. Whole numbers above 2^53 are compared as
  floats, complex numbers by their real part.
- A Ken French file with an impossible year and a second broken row raises a different exception type. The script
  stops without output files, as before.
- `build_report` with an empty run configuration prints one blank line more.
