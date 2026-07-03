"""Opt-in live smoke test: real network calls to yfinance + Ken French's
Data Library. Skipped by default -- the rest of the suite is offline and
deterministic on purpose. Run explicitly to prove the data layer still works
against the real sources:

    QUANT_EDGE_LIVE_TESTS=1 py -3.14 -m pytest tests/test_live_smoke.py -v
"""

from __future__ import annotations

import os

import pytest

from quant_edge.data import SECTOR_ETFS, fetch_fama_french_monthly, load_dataset

pytestmark = pytest.mark.skipif(
    os.environ.get("QUANT_EDGE_LIVE_TESTS") != "1",
    reason="Live-network test (yfinance + Ken French Data Library); "
    "set QUANT_EDGE_LIVE_TESTS=1 to run for real.",
)


def test_live_fetch_fama_french_monthly():
    factors = fetch_fama_french_monthly()
    for col in ["Mkt-RF", "SMB", "HML", "RF", "Mom"]:
        assert col in factors.columns
    assert len(factors) > 100  # decades of monthly history
    # Sanity: monthly factor returns should be small decimals, not percent.
    assert factors["Mkt-RF"].abs().max() < 0.5


def test_live_load_dataset_sector_universe():
    dataset = load_dataset(start="2015-01-01", include_factors=True)

    assert set(dataset.prices_monthly.columns) == set(SECTOR_ETFS.keys())
    assert len(dataset.prices_monthly) > 60
    assert dataset.benchmark_monthly.notna().sum() > 60
    assert dataset.factors_error is None
    assert dataset.factors_monthly is not None
