"""Market data from Yahoo Finance (free, via yfinance).

Privacy: only ticker symbols are sent. Quantities, values and account details
never leave this computer.
"""
from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import time
from pathlib import Path

import pandas as pd

INFO_FIELDS = ("quoteType", "sector", "country", "category", "netExpenseRatio",
               "dividendYield", "longName", "shortName")
INFO_MAX_AGE = 30 * 86400          # refresh sector / fee data monthly
logging.getLogger("yfinance").setLevel(logging.CRITICAL)   # unknown tickers are reported by us


def _yf(sym: str) -> str:
    return sym.replace(".", "-")


def price_history(symbols, period: str = "1y") -> pd.DataFrame:
    """Daily closes (dividend-adjusted), one column per symbol. Missing symbols are absent."""
    syms = sorted(set(symbols))
    if not syms:
        return pd.DataFrame()
    import yfinance as yf
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        raw = yf.download([_yf(s) for s in syms], period=period, interval="1d",
                          auto_adjust=True, actions=True, progress=False, threads=True)
    if raw is None or raw.empty:
        return pd.DataFrame()

    def field(name):
        f = raw[name]
        if isinstance(f, pd.Series):
            f = f.to_frame(_yf(syms[0]))
        f = f.rename(columns={_yf(s): s for s in syms})
        f.index = pd.to_datetime(f.index).tz_localize(None).normalize()
        return f

    df = field("Close").dropna(axis=1, how="all").dropna(how="all")
    # Prices are split-adjusted; statements' share counts are not. Keep the
    # splits so quantities can be brought up to date.
    if "Stock Splits" in raw:
        sp = field("Stock Splits").fillna(0)
        df.attrs["splits"] = {s: {d.date().isoformat(): float(r) for d, r in sp[s].items() if r}
                              for s in sp.columns if (sp[s] > 0).any()}
    return df


def info(symbols, cache_path: Path) -> dict[str, dict]:
    """Type / sector / country / expense ratio per symbol, cached on disk."""
    cache: dict = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text())
        except ValueError:
            cache = {}
    now = time.time()
    if os.environ.get("PORTFOLIO_OFFLINE"):           # tests: cache only
        return {s: cache.get(s, {}) for s in symbols}
    stale = [s for s in sorted(set(symbols))
             if now - cache.get(s, {}).get("_t", 0) > INFO_MAX_AGE]
    if stale:
        import yfinance as yf
        for s in stale:
            try:
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    i = yf.Ticker(_yf(s)).info or {}
            except Exception:
                i = {}
            if i.get("quoteType"):
                cache[s] = {k: i.get(k) for k in INFO_FIELDS} | {"_t": now}
            elif s in cache:
                cache[s]["_t"] = now - INFO_MAX_AGE + 86400   # retry tomorrow
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return {s: cache.get(s, {}) for s in symbols}
