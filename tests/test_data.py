"""Offline, deterministic tests for the data layer: Fama-French parser and price check.

The parser tests use a small hand-built fixture that mimics the real Ken French zip/CSV
layout (free-text header lines, a leading-comma column header, monthly rows
in percent, then a blank line before the annual section) -- no network
access needed. The live-download path is covered separately by the opt-in
smoke test in test_live_smoke.py.
"""

import numpy as np
import pandas as pd
import pytest

import run_backtest
import run_robustness
from quant_edge import data
from quant_edge.data import BENCHMARK_TICKER, SECTOR_ETFS, DataFetchError, _parse_ff_monthly_csv, load_dataset

_FIXTURE_3FACTOR = """\
This file was created using the 202605 CRSP database.
Some other header note about methodology.

,Mkt-RF,SMB,HML,RF
202401,   3.00,  -1.00,   0.50,   0.40
202402,  -1.50,   0.20,  -0.30,   0.40
202403,   2.25,   0.10,   0.10,   0.42

Annual Factors: January-December
,Mkt-RF,SMB,HML,RF
  2024,  40.00,  -5.00,   2.00,   4.80
"""

_FIXTURE_MOMENTUM = """\
This file was created using the 202605 CRSP database.
Momentum factor construction notes.

,Mom
202401,   1.10
202402,  -0.40
202403,   0.85

Annual Factors:
January-December
"""


def test_parse_ff_monthly_csv_three_factor_fixture():
    df = _parse_ff_monthly_csv(_FIXTURE_3FACTOR)

    assert list(df.columns) == ["Mkt-RF", "SMB", "HML", "RF"]
    assert len(df) == 3
    # Values converted from percent to decimal.
    assert df["Mkt-RF"].iloc[0] == 0.03
    assert df["RF"].iloc[-1] == 0.0042
    # Annual section must NOT leak into the parsed monthly frame.
    assert not (df.abs() > 1.0).any().any()


def test_parse_ff_monthly_csv_momentum_fixture():
    df = _parse_ff_monthly_csv(_FIXTURE_MOMENTUM)

    assert list(df.columns) == ["Mom"]
    assert len(df) == 3
    assert df["Mom"].iloc[1] == -0.004


def test_parse_ff_monthly_csv_raises_on_garbage():
    with pytest.raises(DataFetchError):
        _parse_ff_monthly_csv("nothing useful in here\nat all\n")


def test_parsed_index_is_month_end_timestamps():
    df = _parse_ff_monthly_csv(_FIXTURE_3FACTOR)
    assert df.index[0].day == df.index[0].days_in_month
    assert df.index[0].month == 1
    assert df.index[0].year == 2024


# --- incomplete downloads --------------------------------------------------------


@pytest.fixture
def daily(monkeypatch):
    """Synthetic daily closes in the shape yfinance returns; tests damage them in place."""
    index = pd.bdate_range("1999-01-04", "2001-12-31", name="Date")
    steps = np.random.default_rng(0).normal(0.0003, 0.01, size=(len(index), 10))
    frame = pd.DataFrame(100 * np.exp(steps.cumsum(axis=0)), index=index, columns=[*SECTOR_ETFS, BENCHMARK_TICKER])
    monkeypatch.setattr(data, "fetch_daily_prices", lambda *a, **k: frame)
    return frame


def test_complete_download_is_accepted(daily):
    ds = load_dataset("1999-01-01", include_factors=False)
    assert list(ds.prices_monthly.columns) == list(SECTOR_ETFS)
    assert len(ds.prices_monthly) == 36
    assert ds.prices_monthly.notna().all().all() and ds.benchmark_monthly.notna().all()


def test_months_before_the_universe_exists_are_not_a_gap(daily):
    """SPY is older than the sector ETFs, so an early start date leaves them empty at first."""
    daily.loc[:"1999-06-30", list(SECTOR_ETFS)] = np.nan
    ds = load_dataset("1999-01-01", include_factors=False)
    assert ds.prices_monthly.dropna().index[0] == pd.Timestamp("1999-07-31")


@pytest.mark.parametrize(
    "ticker, start, end",
    [
        ("XLU", None, None),  # the whole ticker failed
        ("SPY", None, None),
        ("XLU", None, "1999-06-30"),  # history starts later than the rest
        ("XLU", "2000-05-01", "2000-05-31"),  # one month missing
        ("XLU", "2001-12-15", None),  # stops mid-month; the last quote would look like a month-end price
    ],
)
def test_incomplete_ticker_stops_the_load_and_is_named(daily, ticker, start, end):
    daily.loc[start:end, ticker] = np.nan
    with pytest.raises(DataFetchError, match=ticker):
        load_dataset("1999-01-01", include_factors=False)


def test_ticker_column_missing_altogether(daily, monkeypatch):
    monkeypatch.setattr(data, "fetch_daily_prices", lambda *a, **k: daily.drop(columns="XLB"))
    with pytest.raises(DataFetchError, match="XLB"):
        load_dataset("1999-01-01", include_factors=False)


def test_month_missing_for_every_ticker(daily, monkeypatch):
    monkeypatch.setattr(data, "fetch_daily_prices", lambda *a, **k: daily.drop(daily.loc["2000-05"].index))
    with pytest.raises(DataFetchError, match="2000-05"):
        load_dataset("1999-01-01", include_factors=False)


def test_no_sector_prices_at_all(daily):
    daily[list(SECTOR_ETFS)] = np.nan
    with pytest.raises(DataFetchError):
        load_dataset("1999-01-01", include_factors=False)


@pytest.mark.parametrize("script", [run_backtest, run_robustness])
def test_scripts_fail_and_write_nothing_on_a_partial_download(daily, script, monkeypatch, tmp_path, capsys):
    daily["XLU"] = np.nan
    monkeypatch.setattr("sys.argv", ["script", "--output-dir", str(tmp_path / "out")])
    assert script.main() == 1
    assert "XLU" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()
