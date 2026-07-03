"""Offline, deterministic tests for the Fama-French CSV parser.

Uses a small hand-built fixture that mimics the real Ken French zip/CSV
layout (free-text header lines, a leading-comma column header, monthly rows
in percent, then a blank line before the annual section) -- no network
access needed. The live-download path is covered separately by the opt-in
smoke test in test_live_smoke.py.
"""

from quant_edge.data import DataFetchError, _parse_ff_monthly_csv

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
    import pytest

    with pytest.raises(DataFetchError):
        _parse_ff_monthly_csv("nothing useful in here\nat all\n")


def test_parsed_index_is_month_end_timestamps():
    df = _parse_ff_monthly_csv(_FIXTURE_3FACTOR)
    assert df.index[0].day == df.index[0].days_in_month
    assert df.index[0].month == 1
    assert df.index[0].year == 2024
