"""Data loading: sector ETF prices (yfinance) and Fama-French factors (Ken French Data Library).

Design choices:

* Universe = the 9 **original** SPDR sector ETFs (XLB, XLE, XLF, XLI, XLK, XLP, XLU,
  XLV, XLY), all inception 1998-12-22. We deliberately exclude XLRE (Real Estate,
  inception 2015-10-08) and XLC (Communication Services, inception 2018-06-18)
  because mixing tickers with very different start dates inside one cross-sectional
  ranking either (a) shortens the whole backtest to the youngest ticker's history, or
  (b) silently changes the size of the ranked universe partway through the sample --
  both are a subtle form of look-ahead / data-snooping risk. Nine tickers with 25+
  years of common history avoids both.
* Prices are yfinance's auto-adjusted Close (dividends + splits baked in), resampled
  to month-end. This is a simplification: continuously-reinvested-dividend accuracy
  is a bit better than month-end-adjusted-close accuracy, but the difference is
  second-order for a monthly-rebalanced strategy. Documented in LIMITATIONS.
* Fama-French data is fetched live from Ken French's public Data Library (free,
  no key required). If the download fails (no internet, site down, blocked), we
  raise a typed exception and the caller (report.py) prints an explicit
  "attribution skipped" note in the output.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from urllib.request import Request, urlopen
from urllib.error import URLError

import pandas as pd

# --- Universe -----------------------------------------------------------------

SECTOR_ETFS: dict[str, str] = {
    "XLB": "Materials",
    "XLE": "Energy",
    "XLF": "Financials",
    "XLI": "Industrials",
    "XLK": "Technology",
    "XLP": "Consumer Staples",
    "XLU": "Utilities",
    "XLV": "Health Care",
    "XLY": "Consumer Discretionary",
}

BENCHMARK_TICKER = "SPY"

FF_FACTORS_URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    "F-F_Research_Data_Factors_CSV.zip"
)
FF_MOMENTUM_URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    "F-F_Momentum_Factor_CSV.zip"
)

_UA_HEADERS = {"User-Agent": "Mozilla/5.0 (quant-edge research script)"}


class DataFetchError(RuntimeError):
    """Raised when a live data source (yfinance, Ken French library) can't be reached.

    Never swallowed silently. Callers surface it to the user (the report gets
    an explicit "attribution skipped" note) instead of substituting made-up
    numbers.
    """


# --- Price data (yfinance) ------------------------------------------------------


def fetch_daily_prices(tickers: list[str], start: str, end: str | None = None) -> pd.DataFrame:
    """Download auto-adjusted daily Close prices for `tickers` via yfinance.

    Returns a DataFrame indexed by date, one column per ticker.
    Raises DataFetchError if yfinance returns nothing usable.
    """
    import yfinance as yf

    try:
        raw = yf.download(
            tickers,
            start=start,
            end=end,
            progress=False,
            auto_adjust=True,
            group_by="column",
            # In parallel, yfinance's own cache can lock on a first run and drop a ticker.
            threads=False,
        )
    except Exception as exc:  # pragma: no cover - network path
        raise DataFetchError(f"yfinance download failed: {exc}") from exc

    if raw is None or raw.empty:
        raise DataFetchError(f"yfinance returned no data for tickers={tickers}")

    if isinstance(raw.columns, pd.MultiIndex):
        closes = raw["Close"]
    else:
        # Single ticker: yfinance returns flat columns.
        closes = raw[["Close"]]
        closes.columns = tickers

    closes = closes.dropna(how="all")
    if closes.empty:
        raise DataFetchError("yfinance returned an all-NaN Close frame")
    return closes


def to_month_end(daily_prices: pd.DataFrame) -> pd.DataFrame:
    """Resample daily prices to last available observation per calendar month."""
    monthly = daily_prices.resample("ME").last()
    return monthly.dropna(how="all")


def check_complete(daily_prices: pd.DataFrame, universe: list[str], benchmark: str) -> None:
    """Raise DataFetchError unless every ticker has a price at every month-end.

    yfinance reports a failed ticker as an all-NaN column and carries on, which
    would shrink the ranked universe without a word. The check starts in the
    first month in which any ticker of the universe trades (SPY is older than
    the sector ETFs). It looks at the last trading day of each month, because
    `to_month_end` would otherwise pass off a quote from mid-month as a
    month-end price.
    """
    prices = daily_prices.reindex(columns=[*universe, benchmark])
    month_ends = prices.groupby(prices.index.to_period("M")).tail(1)
    month_ends.index = month_ends.index.to_period("M")
    traded = month_ends.index[month_ends[universe].notna().any(axis=1)]
    if traded.empty:
        raise DataFetchError(f"no month-end prices for any of {', '.join(universe)}")
    months = pd.period_range(traded[0], month_ends.index[-1], freq="M")
    missing = month_ends.reindex(months).isna()
    if missing.any(axis=None):
        gaps = [
            f"{ticker} ({n} of {len(months)}, first {missing[ticker].idxmax()})"
            for ticker, n in missing.sum().items()
            if n
        ]
        raise DataFetchError(
            f"incomplete price data, month-end prices missing for {', '.join(gaps)}. "
            "Usually a failed Yahoo request: run the script again."
        )


# --- Fama-French factors (Ken French Data Library) ------------------------------


def _download_zip_csv(url: str) -> str:
    req = Request(url, headers=_UA_HEADERS)
    try:
        with urlopen(req, timeout=30) as resp:
            payload = resp.read()
    except (URLError, OSError, TimeoutError) as exc:
        raise DataFetchError(f"could not download {url}: {exc}") from exc

    try:
        zf = zipfile.ZipFile(io.BytesIO(payload))
        name = zf.namelist()[0]
        text = zf.read(name).decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, IndexError) as exc:
        raise DataFetchError(f"unexpected content at {url}: {exc}") from exc
    return text


def _parse_ff_monthly_csv(text: str) -> pd.DataFrame:
    """Parse a Ken French monthly factor CSV (as bundled in their zip files).

    Format: a few free-text header lines, then a line like ',Mkt-RF,SMB,HML,RF'
    (leading comma = the date column has no name), then one row per month as
    'YYYYMM, v1, v2, ...' until a blank line, after which annual data follows
    (which we ignore). Values are in percent; we convert to decimal returns.
    """
    lines = text.splitlines()

    header_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(",") and any(c.isalpha() for c in stripped):
            header_idx = i
            break
    if header_idx is None:
        raise DataFetchError("could not locate header row in Fama-French CSV")

    columns = [c.strip() for c in lines[header_idx].split(",")][1:]

    records = []
    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if not stripped:
            break  # blank line -> annual section starts next, stop here
        parts = [p.strip() for p in stripped.split(",")]
        date_token = parts[0]
        if len(date_token) != 6 or not date_token.isdigit():
            break
        values = []
        ok = True
        for v in parts[1:]:
            try:
                values.append(float(v) / 100.0)
            except ValueError:
                ok = False
                break
        if not ok:
            break
        period = pd.Period(date_token, freq="M")
        records.append((period.to_timestamp(how="end").normalize(), *values))

    if not records:
        raise DataFetchError("parsed zero monthly rows from Fama-French CSV")

    df = pd.DataFrame.from_records(records, columns=["date", *columns]).set_index("date")
    # Align index to month-end timestamps matching `to_month_end` convention.
    df.index = df.index.to_period("M").to_timestamp(how="end").normalize()
    df.index.name = "date"
    return df


def fetch_fama_french_monthly() -> pd.DataFrame:
    """Fetch Mkt-RF, SMB, HML, RF (3-factor file) + Mom (momentum file), merged.

    Returns a monthly DataFrame indexed at month-end, decimal returns.
    Raises DataFetchError if either download fails -- caller must handle this
    (attribution becomes an explicitly-skipped, honestly-reported step).
    """
    factors_text = _download_zip_csv(FF_FACTORS_URL)
    mom_text = _download_zip_csv(FF_MOMENTUM_URL)

    factors = _parse_ff_monthly_csv(factors_text)
    mom = _parse_ff_monthly_csv(mom_text)

    merged = factors.join(mom, how="inner")
    return merged


@dataclass
class Dataset:
    """Bundled inputs for a backtest run."""

    prices_monthly: pd.DataFrame  # universe, month-end adjusted close
    benchmark_monthly: pd.Series  # SPY, month-end adjusted close
    factors_monthly: pd.DataFrame | None  # Fama-French, or None if unavailable
    factors_error: str | None = None


def load_dataset(
    start: str,
    end: str | None = None,
    tickers: dict[str, str] | None = None,
    include_factors: bool = True,
) -> Dataset:
    """Load everything a backtest needs in one call.

    Raises DataFetchError if any price series is missing or has gaps. Missing
    factors do not raise: they come back as None with the reason in
    `factors_error`, and the caller decides.
    """
    universe = list(tickers or SECTOR_ETFS)
    daily = fetch_daily_prices([*universe, BENCHMARK_TICKER], start=start, end=end)
    check_complete(daily, universe, BENCHMARK_TICKER)
    monthly = to_month_end(daily)

    prices_monthly = monthly[universe]
    benchmark_monthly = monthly[BENCHMARK_TICKER]

    factors_monthly = None
    factors_error = None
    if include_factors:
        try:
            factors_monthly = fetch_fama_french_monthly()
        except DataFetchError as exc:
            factors_error = str(exc)

    return Dataset(
        prices_monthly=prices_monthly,
        benchmark_monthly=benchmark_monthly,
        factors_monthly=factors_monthly,
        factors_error=factors_error,
    )
