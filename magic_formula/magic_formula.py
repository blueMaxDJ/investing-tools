#!/usr/bin/env python3
"""
Magic Formula Investing Screener — Top 3000 US Stocks
Joel Greenblatt – "The Little Book That Beats the Market"

Universe:   Top 3000 US stocks by market cap (NASDAQ + NYSE)
Formulas    (book appendix pp. 138-142):
  Return on Capital  = EBIT / (Net Working Capital + Net Fixed Assets)
  Earnings Yield     = EBIT / Enterprise Value
  EV                 = Market Cap + Total Interest-Bearing Debt − Cash
  NWC                = Current Assets − Cash − (Current Liabilities − Short-term Debt)
  Net Fixed Assets   = Net PP&E  (goodwill excluded per book)

Data:       yfinance TTM (last 4 quarters EBIT + latest quarterly balance sheet)
            → yfinance annual → SEC EDGAR XBRL annual (fallback)
Dedup:      one row per company (share classes like FOX/FOXA collapsed by CIK)
Usage:      python magic_formula.py [--limit N] [--top N]
Processing: Parallel via ThreadPoolExecutor (~10 workers)
Exclusions: Financials, Utilities, Real Estate, non-US/ADRs, negative EBIT, mkt cap < $1B
"""

import argparse
import os
import time
import threading
import warnings
import requests
import pandas as pd
import yfinance as yf
from tabulate import tabulate
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

warnings.filterwarnings("ignore")

# ── constants ─────────────────────────────────────────────────────────────────

TARGET_UNIVERSE   = 3000
MIN_MARKET_CAP    = 1_000_000_000          # $1 billion
MAX_WORKERS       = 6                       # parallel threads (Yahoo rate-limits above this)
RETRY_WORKERS     = 2                       # threads for retry passes
SAVE_EVERY        = 500                     # checkpoint every N companies

EXCLUDED_SECTORS = {
    "Financial Services", "Financial", "Banks", "Insurance", "Financials",
    "Utilities", "Real Estate",
}

# SEC asks for a contact in the User-Agent; set SEC_CONTACT in your shell, e.g.
#   export SEC_CONTACT="you@example.com"
EDGAR_UA = {"User-Agent": f"magic-formula-screener {os.environ.get('SEC_CONTACT', '')}".strip()}

# XBRL tag priority lists (first match used)
_EBIT_TAGS        = ["OperatingIncomeLoss"]
_CURR_ASSETS_TAGS = ["AssetsCurrent"]
_CURR_LIABS_TAGS  = ["LiabilitiesCurrent"]
_CASH_TAGS = [
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsIncludingDisposalGroupAndDiscontinuedOperations",
    "CashAndCashEquivalentsAtCarryingValue",
]
_NET_PPE_TAGS = ["PropertyPlantAndEquipmentNet"]
_LT_DEBT_TAGS = ["LongTermDebtNoncurrent", "LongTermDebt"]
_ST_DEBT_TAGS = ["DebtCurrent", "ShortTermBorrowings", "LongTermDebtCurrent"]


# ── EDGAR rate limiter (≤ 8 req/sec across all threads) ──────────────────────

_edgar_lock      = threading.Lock()
_edgar_last_call = 0.0

def _edgar_throttle() -> None:
    global _edgar_last_call
    with _edgar_lock:
        gap = time.time() - _edgar_last_call
        if gap < 0.125:
            time.sleep(0.125 - gap)
        _edgar_last_call = time.time()


# ── universe building ─────────────────────────────────────────────────────────

def _fetch_screener(exchange: str) -> list[dict]:
    """Pull all stocks for one exchange from the NASDAQ screener API."""
    r = requests.get(
        "https://api.nasdaq.com/api/screener/stocks",
        params={"tableonly": "true", "limit": 9999, "exchange": exchange},
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        timeout=20,
    )
    return r.json()["data"]["table"]["rows"]


def build_universe() -> list[tuple[str, str]]:
    """
    Return list of (ticker, cik_str) for top TARGET_UNIVERSE US stocks by
    market cap.  Deduplicates across NASDAQ + NYSE; CIKs from EDGAR ticker map.
    """
    print("  Fetching NASDAQ tickers …", end="", flush=True)
    nasdaq_rows = _fetch_screener("nasdaq")
    print(f" {len(nasdaq_rows)} found")

    print("  Fetching NYSE tickers …", end="", flush=True)
    nyse_rows = _fetch_screener("nyse")
    print(f" {len(nyse_rows)} found")

    # Combine, deduplicate, parse market cap
    all_rows = nasdaq_rows + nyse_rows
    df = pd.DataFrame(all_rows).drop_duplicates(subset="symbol")
    df["_mcap"] = pd.to_numeric(
        df["marketCap"].str.replace(",", "", regex=False), errors="coerce"
    ).fillna(0)

    # Filter ≥ $1B, sort descending, cap at TARGET_UNIVERSE
    df = (
        df[df["_mcap"] >= MIN_MARKET_CAP]
        .sort_values("_mcap", ascending=False)
        .head(TARGET_UNIVERSE)
        .reset_index(drop=True)
    )
    print(f"  Eligible (≥$1B mcap): {len(df)} stocks")

    # Build CIK map from EDGAR
    print("  Fetching EDGAR CIK map …", end="", flush=True)
    try:
        r = requests.get(
            "https://www.sec.gov/files/company_tickers.json",
            headers=EDGAR_UA, timeout=15,
        )
        edgar_map = {
            v["ticker"].upper(): str(v["cik_str"])
            for v in r.json().values()
        }
        print(f" {len(edgar_map)} entries")
    except Exception as e:
        print(f" failed ({e}), EDGAR fallback disabled")
        edgar_map = {}

    return [
        (row["symbol"].strip(), edgar_map.get(row["symbol"].strip().upper(), ""))
        for _, row in df.iterrows()
    ]


# ── shared helpers ────────────────────────────────────────────────────────────

def _yf_get(df: pd.DataFrame, keys: list[str]) -> float | None:
    for k in keys:
        if k in df.index:
            vals = df.loc[k].dropna()          # skip a just-reported, still-empty period
            if not vals.empty:
                return float(vals.iloc[0])
    return None


def _yf_ttm(q: pd.DataFrame, keys: list[str]) -> float | None:
    """Trailing-twelve-month sum over the 4 most recent quarters (None if any missing)."""
    if q is None or q.empty or q.shape[1] < 4:
        return None
    for k in keys:
        if k in q.index:
            row = q.loc[k]
            first = row.first_valid_index()    # skip leading empty quarter(s)
            if first is None:
                continue
            vals = row.loc[first:].iloc[:4]
            if len(vals) == 4 and vals.notna().all():
                return float(vals.sum())
    return None


def _spike_flag(q: pd.DataFrame, keys: list[str], ttm: float | None) -> str:
    """'ONE-OFF?' when a single quarter is >60% of TTM EBIT (asset sale, licensing
    windfall, legal gain…) — the earnings yield is then likely overstated."""
    if not ttm or ttm <= 0 or q is None or q.empty:
        return ""
    for k in keys:
        if k in q.index:
            row = q.loc[k]
            first = row.first_valid_index()
            if first is None:
                continue
            vals = row.loc[first:].iloc[:4]
            if len(vals) == 4 and vals.notna().all():
                return "ONE-OFF?" if vals.max() > 0.6 * ttm else ""
    return ""


def _with_retry(fn, tries: int = 3, base_delay: float = 2.0):
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(base_delay * (2 ** i))


def _edgar_annual(facts: dict, tags: list[str], is_flow: bool = False) -> float | None:
    for tag in tags:
        if tag not in facts:
            continue
        usd = facts[tag].get("units", {}).get("USD", [])
        annual = [v for v in usd if v.get("form") in ("10-K", "10-K/A")]
        if is_flow:
            def _ok(v):
                if "start" not in v or "end" not in v:
                    return False
                try:
                    d = (datetime.fromisoformat(v["end"]) -
                         datetime.fromisoformat(v["start"])).days
                    return 330 <= d <= 380
                except Exception:
                    return False
            annual = [v for v in annual if _ok(v)]
        if not annual:
            continue
        return float(max(annual, key=lambda v: v["end"])["val"])
    return None


def _build_result(
    ticker, company, sector, mkt_cap,
    ebit, cash, curr_assets, curr_liabs, st_debt, net_ppe, total_debt, source,
) -> dict | None:
    if ebit is None or ebit <= 0:
        return None
    if any(v is None for v in [curr_assets, curr_liabs, net_ppe]):
        return None

    cash = cash or 0.0
    st_debt = st_debt or 0.0
    total_debt = total_debt or 0.0

    nwc              = curr_assets - cash - (curr_liabs - st_debt)
    # Negative working capital (customers/suppliers fund the business, e.g. ABBV,
    # CSCO, NFLX) means no working capital is needed: floor at 0 instead of dropping.
    tangible_capital = max(nwc, 0.0) + net_ppe
    if tangible_capital <= 0:
        return None

    ev = mkt_cap + total_debt - cash
    if ev <= 0:
        return None

    return {
        "Ticker":      ticker,
        "Company":     company,
        "Sector":      sector,
        "Mkt Cap $B":  round(mkt_cap / 1e9, 2),
        "EBIT $M":     round(ebit / 1e6, 1),
        "EV $B":       round(ev / 1e9, 2),
        "Tang Cap $M": round(tangible_capital / 1e6, 1),
        "_roc_raw":    ebit / tangible_capital,
        "_ey_raw":     ebit / ev,
        "_source":     source,
    }


# ── yfinance path ─────────────────────────────────────────────────────────────

FETCH_FAIL = "FETCH_FAIL"   # sentinel: download failed (retryable), vs None = no valid data


def _try_yfinance(ticker: str, company: str, sector: str, mkt_cap: float) -> dict | None:
    try:
        stock = yf.Ticker(ticker)
        ebit_keys = ["EBIT", "Operating Income"]

        # Prefer TTM EBIT + most recent quarterly balance sheet (what the book uses)
        qi     = _with_retry(lambda: stock.quarterly_income_stmt)
        ebit   = _yf_ttm(qi, ebit_keys)
        flag   = _spike_flag(qi, ebit_keys, ebit)
        bs     = _with_retry(lambda: stock.quarterly_balance_sheet)
        source = "yf-TTM"
        if ebit is None or bs is None or bs.empty:
            inc = _with_retry(lambda: stock.income_stmt)
            bs  = _with_retry(lambda: stock.balance_sheet)
            if bs is None or bs.empty or inc is None or inc.empty:
                return FETCH_FAIL            # empty statements → usually throttled
            ebit   = _yf_get(inc, ebit_keys)
            source = "yf-annual"
            flag   = ""

        res = _build_result(
            ticker, company, sector, mkt_cap,
            ebit        = ebit,
            # "excess cash": include short-term investments, used in both EV and NWC
            cash        = _yf_get(bs, ["Cash Cash Equivalents And Short Term Investments",
                                       "Cash And Cash Equivalents"]) or 0.0,
            curr_assets = _yf_get(bs, ["Current Assets"]),
            curr_liabs  = _yf_get(bs, ["Current Liabilities"]),
            st_debt     = _yf_get(bs, ["Current Debt And Capital Lease Obligation",
                                        "Current Debt"]) or 0.0,
            net_ppe     = _yf_get(bs, ["Net PPE"]),
            total_debt  = _yf_get(bs, ["Total Debt"]) or 0.0,
            source      = source,
        )
        if res:
            res["Flag"] = flag
        return res
    except Exception:
        return FETCH_FAIL


# ── EDGAR fallback path ───────────────────────────────────────────────────────

def _try_edgar(ticker: str, company: str, sector: str, mkt_cap: float, cik: str) -> dict | None:
    if not cik:
        return None
    try:
        _edgar_throttle()
        padded = cik.strip().lstrip("0").zfill(10)
        r = requests.get(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json",
            headers=EDGAR_UA, timeout=15,
        )
        if r.status_code != 200:
            return None
        facts = r.json().get("facts", {}).get("us-gaap", {})
        if not facts:
            return None

        lt_debt = _edgar_annual(facts, _LT_DEBT_TAGS) or 0.0
        st_debt = _edgar_annual(facts, _ST_DEBT_TAGS) or 0.0
        return _build_result(
            ticker, company, sector, mkt_cap,
            ebit        = _edgar_annual(facts, _EBIT_TAGS,        is_flow=True),
            cash        = _edgar_annual(facts, _CASH_TAGS)        or 0.0,
            curr_assets = _edgar_annual(facts, _CURR_ASSETS_TAGS),
            curr_liabs  = _edgar_annual(facts, _CURR_LIABS_TAGS),
            st_debt     = st_debt,
            net_ppe     = _edgar_annual(facts, _NET_PPE_TAGS),
            total_debt  = lt_debt + st_debt,
            source      = "EDGAR-annual",
        )
    except Exception:
        return None


# ── per-ticker worker (runs in thread pool) ───────────────────────────────────

def process_ticker(ticker_cik: tuple) -> tuple[str, dict | None]:
    """
    Returns (status, result_dict). status is "ok" or the reason it was dropped.
    """
    ticker, cik = ticker_cik

    try:
        info = _with_retry(lambda: yf.Ticker(ticker).info) or {}
    except Exception:
        return "fetch_failed", None
    if not info.get("marketCap") and not info.get("sector"):
        return "fetch_failed", None

    sector  = info.get("sector", "")
    country = info.get("country", "")
    mkt_cap = info.get("marketCap")

    # Exclusion checks
    if sector in EXCLUDED_SECTORS:
        return "excl_sector", None
    if country and country not in ("United States", "US"):
        return "excl_country", None
    if not mkt_cap or mkt_cap < MIN_MARKET_CAP:
        return "excl_mcap", None

    company = info.get("shortName") or info.get("longName") or ticker

    # yfinance financials
    data = _try_yfinance(ticker, company, sector, mkt_cap)

    # EDGAR fallback
    yf_failed = data is FETCH_FAIL
    if data is None or yf_failed:
        data = _try_edgar(ticker, company, sector, mkt_cap, cik)

    if data is None:
        return ("fetch_failed" if yf_failed else "no_data_or_neg_ebit"), None
    data["_cik"] = cik
    return "ok", data


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description="Magic Formula screener")
    ap.add_argument("--limit", type=int, default=None,
                    help="only process the N largest tickers (quick test run)")
    ap.add_argument("--top", type=int, default=30, help="how many picks to display")
    args = ap.parse_args()

    print("=" * 72)
    print("  MAGIC FORMULA INVESTING SCREENER  —  Top 3000 US Stocks")
    print("  Joel Greenblatt – The Little Book That Beats the Market")
    print("=" * 72)

    # ── Step 1: Build universe ────────────────────────────────────────────
    print(f"\nStep 1 — Building universe (top {TARGET_UNIVERSE} by market cap) …")
    universe = build_universe()
    if args.limit:
        universe = universe[: args.limit]
    print(f"  Universe ready: {len(universe)} tickers\n")

    # ── Step 2: Parallel data fetch ───────────────────────────────────────
    print(f"Step 2 — Fetching financials ({MAX_WORKERS} parallel workers) …")
    results    = []
    checkpoint = []
    stats: dict[str, int] = {}

    def _slow(item):
        time.sleep(1.0)                      # gentle pacing for retry passes
        return process_ticker(item)

    # Pass 1 is fast; later passes retry only download failures (usually Yahoo
    # rate limiting) with fewer workers and a pause first.
    pending = universe
    for attempt, (workers, fn) in enumerate(
        [(MAX_WORKERS, process_ticker), (RETRY_WORKERS, _slow), (RETRY_WORKERS, _slow)], 1
    ):
        if not pending:
            break
        if attempt > 1:
            print(f"\n  Retry pass {attempt - 1}: {len(pending)} failed downloads "
                  f"({workers} workers), cooling down 60s …")
            time.sleep(60)
        failed = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(fn, item): item for item in pending}
            pbar    = tqdm(as_completed(futures), total=len(futures),
                           ncols=80, unit="ticker")

            for future in pbar:
                try:
                    status, data = future.result(timeout=180)
                except Exception:
                    status, data = "fetch_failed", None

                if status == "fetch_failed":
                    failed.append(futures[future])
                else:
                    key = data["_source"] if data else status
                    stats[key] = stats.get(key, 0) + 1
                    if data:
                        results.append(data)

                pbar.set_postfix(ok=len(results), failed=len(failed), refresh=False)

                # Checkpoint save
                checkpoint.append(data)
                if len(checkpoint) >= SAVE_EVERY:
                    _checkpoint_save(results)
                    checkpoint.clear()
        pending = failed

    if pending:
        stats["fetch_failed"] = len(pending)
        print(f"\n  ⚠ {len(pending)} tickers still failed after retries — results incomplete")

    print(f"\n{'─'*72}")
    print(f"  Valid companies  : {len(results)}")
    for k, v in sorted(stats.items(), key=lambda kv: -kv[1]):
        print(f"    {k:<22}: {v}")
    print(f"{'─'*72}\n")

    if not results:
        print("No results.")
        return

    # ── Step 3: Rank & display ────────────────────────────────────────────
    df = pd.DataFrame(results)
    if "Flag" not in df:
        df["Flag"] = ""
    df["Flag"] = df["Flag"].fillna("")

    # Collapse multiple share classes (FOX/FOXA, GOOG/GOOGL) → keep largest mkt cap
    df["_key"] = df["_cik"].where(df["_cik"] != "", df["Company"])
    before = len(df)
    df = (df.sort_values("Mkt Cap $B", ascending=False)
            .drop_duplicates(subset="_key").reset_index(drop=True))
    if before != len(df):
        print(f"  Collapsed {before - len(df)} duplicate share-class listings\n")

    df["ROC Rank"]   = df["_roc_raw"].rank(ascending=False, method="min").astype(int)
    df["EY Rank"]    = df["_ey_raw"].rank(ascending=False, method="min").astype(int)
    df["Magic Rank"] = df["ROC Rank"] + df["EY Rank"]
    df = df.sort_values("Magic Rank").reset_index(drop=True)
    df.index += 1

    df["ROC"]            = df["_roc_raw"].map(lambda x: f"{x*100:.1f}%")
    df["Earnings Yield"] = df["_ey_raw"].map(lambda x: f"{x*100:.1f}%")

    save_cols = [
        "Ticker", "Company", "Sector", "Mkt Cap $B",
        "EBIT $M", "EV $B", "Tang Cap $M",
        "ROC", "ROC Rank", "Earnings Yield", "EY Rank", "Magic Rank", "Flag", "_source",
    ]
    df[save_cols].to_csv("magic_formula_results.csv", index_label="Overall Rank")
    print("Full results → magic_formula_results.csv\n")

    _print_tables(df, args.top)


def _checkpoint_save(results: list) -> None:
    if not results:
        return
    pd.DataFrame(results).to_csv("magic_formula_checkpoint.csv", index=False)


def _print_tables(df: pd.DataFrame, n: int = 30) -> None:
    top30 = df.head(n)
    W = 118

    def _table(sub_df, cols):
        return tabulate(sub_df[cols], headers="keys", tablefmt="rounded_outline",
                        showindex=False, numalign="right", stralign="left")

    disp = ["Ticker", "Company", "Sector", "Mkt Cap $B",
            "ROC", "ROC Rank", "Earnings Yield", "EY Rank", "Magic Rank", "Flag"]

    print("=" * W)
    print(f"  TOP {n} MAGIC FORMULA STOCKS  (from top-3000 US stocks by market cap)")
    print("  Market Cap > $1B | US-listed | Excl. Financials, Utilities, REITs")
    print("=" * W)
    print(tabulate(top30[disp], headers="keys", tablefmt="rounded_outline",
                   showindex=True, numalign="right", stralign="left"))

    print(f"\n\n{'='*W}")
    print(f"  INDIVIDUAL METRIC RATINGS — Top {n}  |  Sorted by ROC  (business quality)")
    print(f"{'='*W}")
    print(_table(
        top30.sort_values("ROC Rank"),
        ["Ticker", "Company", "ROC", "ROC Rank", "Earnings Yield", "EY Rank", "Magic Rank"],
    ))

    print(f"\n\n{'='*W}")
    print(f"  INDIVIDUAL METRIC RATINGS — Top {n}  |  Sorted by Earnings Yield  (cheapness)")
    print(f"{'='*W}")
    print(_table(
        top30.sort_values("EY Rank"),
        ["Ticker", "Company", "Earnings Yield", "EY Rank", "ROC", "ROC Rank", "Magic Rank"],
    ))

    print(f"\n\nMedian ROC (top {n}):            {top30['_roc_raw'].median()*100:.1f}%")
    print(f"Median Earnings Yield (top {n}): {top30['_ey_raw'].median()*100:.1f}%")
    print(f"Total companies screened:       {len(df)}")


if __name__ == "__main__":
    main()
