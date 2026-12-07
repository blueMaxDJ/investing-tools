"""Aswath Damodaran's public data: industry averages, the US ticker → industry
list and the monthly implied equity risk premium (pages.stern.nyu.edu/~adamodar).

The files are downloaded on first use and cached outside the repo
(~/.cache/investing-tools/damodaran, or $DAMODARAN_CACHE). They are never
committed: the data is his. Nothing about you is sent; these are plain
downloads of public files.

Industry files are updated once a year (January), the risk premium monthly.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

BASE = "https://pages.stern.nyu.edu/~adamodar/pc"
FILES = {                       # name → (url, refresh after days)
    "margin.xls": (f"{BASE}/datasets/margin.xls", 60),
    "capex.xls": (f"{BASE}/datasets/capex.xls", 60),
    "wacc.xls": (f"{BASE}/datasets/wacc.xls", 60),
    "ERPbymonth.xlsx": (f"{BASE}/implprem/ERPbymonth.xlsx", 20),
    "indname.xlsx": (f"{BASE}/datasets/indname.xlsx", 180),
}
CACHE = Path(os.environ.get("DAMODARAN_CACHE",
                            Path.home() / ".cache/investing-tools/damodaran"))
MARGINAL_TAX = 0.25             # US federal + state, what Damodaran uses for the long run

# Industries where operating income and reinvestment don't describe the business
# (debt is raw material, not financing). The model refuses them.
FINANCIALS = re.compile(r"^(Bank|Banks|Insurance|Reinsurance|Brokerage|Financial Svcs|Investments & Asset)",
                        re.I)


def _download(name: str) -> Path:
    url, days = FILES[name]
    path = CACHE / name
    fresh = path.exists() and time.time() - path.stat().st_mtime < days * 86400
    if fresh or os.environ.get("VALUATION_OFFLINE"):
        if not path.exists():
            raise SystemExit(f"{name} isn't cached and VALUATION_OFFLINE is set")
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (investing-tools)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    except Exception as e:                                   # noqa: BLE001
        if path.exists():                                     # keep using the old copy
            print(f"note: couldn't refresh {name} ({type(e).__name__}); using the cached copy")
        else:
            raise SystemExit(f"Couldn't download {url}: {e}")
    return path


def _table(path: Path, sheet: str):
    """A Damodaran sheet as a DataFrame, with the 'Industry Name' row as header."""
    import pandas as pd
    raw = pd.read_excel(path, sheet_name=sheet, header=None)
    hr = raw.index[raw[0].astype(str).str.strip() == "Industry Name"][0]
    df = raw.iloc[hr + 1:].copy()
    df.columns = [" ".join(str(c).split()) for c in raw.iloc[hr]]
    df = df[df["Industry Name"].notna()]
    return df.set_index(df["Industry Name"].astype(str).str.strip())


def _col(df, start: str) -> str:
    """The column whose header starts with `start` (headers change slightly between years)."""
    for c in df.columns:
        if c.lower().startswith(start.lower()):
            return c
    raise SystemExit(f"Damodaran's file layout changed: no column '{start}…'")


def _cell_after(path: Path, sheet: str, label: str) -> tuple[float, str]:
    """A labelled number near the top of a sheet, e.g. 'Long Term Treasury bond rate ='."""
    import pandas as pd
    raw = pd.read_excel(path, sheet_name=sheet, header=None, nrows=20)
    for _, row in raw.iterrows():
        if str(row[0]).strip().lower().startswith(label.lower()):
            return float(next(v for v in row.iloc[1:] if isinstance(v, (int, float)) and v == v)), ""
    raise SystemExit(f"Damodaran's file layout changed: no '{label}' in {path.name}")


def rates() -> dict:
    """Latest risk-free rate and implied equity risk premium (same month, same row)."""
    import pandas as pd
    path = _download("ERPbymonth.xlsx")
    raw = pd.read_excel(path, sheet_name="Historical ERP", header=None)
    hr = raw.index[raw[0].astype(str).str.strip().str.lower() == "start of month"][0]
    df = raw.iloc[hr + 1:].copy()
    df.columns = [" ".join(str(c).split()) for c in raw.iloc[hr]]
    erp_col = _col(df, "ERP (T12 m with sustainable")      # the one he headlines on his site
    rf_col = _col(df, "T.Bond Rate")
    df = df[pd.to_numeric(df[erp_col], errors="coerce").notna()]
    last = df.iloc[-1]
    return {"riskfree": float(last[rf_col]), "erp": float(last[erp_col]),
            "as_of": pd.Timestamp(last.iloc[0]).date().isoformat(),
            "source": "Damodaran's implied ERP by month"}


def industries() -> dict[str, dict]:
    """Per industry (US): operating margin, sales / invested capital, beta, debt mix,
    pre-tax cost of debt spread over the Treasury rate."""
    m = _table(_download("margin.xls"), "Industry Averages")
    c = _table(_download("capex.xls"), "Industry Averages")
    wpath = _download("wacc.xls")
    w = _table(wpath, "Industry Averages")
    rf_then, _ = _cell_after(wpath, "Industry Averages", "Long Term Treasury bond rate")
    mcol = _col(m, "Pre-tax Unadjusted Operating Margin")
    ccol = _col(c, "Sales/ Invested Capital")
    out = {}
    for name in w.index:
        if name in out:
            continue

        def num(df, col, key=name):
            try:
                v = float(df.loc[key, col]) if key in df.index else None
            except (TypeError, ValueError):
                v = None
            return v if v is not None and v == v else None
        out[name] = {
            "firms": int(num(w, _col(w, "Number of Firms")) or 0),
            "margin": num(m, mcol),
            "sales_to_capital": num(c, ccol),
            "beta": num(w, _col(w, "Beta")),
            "equity_weight": num(w, _col(w, "E/(D+E)")),
            "debt_spread": max((num(w, _col(w, "Cost of Debt")) or rf_then) - rf_then, 0.0),
        }
    return out


def ticker_industries() -> dict[str, str]:
    """US ticker → Damodaran industry, from his company list (cached as a small JSON)."""
    small = CACHE / "us_tickers.json"
    src = _download("indname.xlsx")
    if small.exists() and small.stat().st_mtime >= src.stat().st_mtime:
        return json.loads(small.read_text())
    import pandas as pd
    df = pd.read_excel(src, sheet_name="By company name", header=0)
    tick, ind, country = (_col(df, "Exchange:Ticker"), _col(df, "Industry Group"),
                          _col(df, "Country"))
    df = df[df[country] == "United States"]
    out = {norm_ticker(str(t).split(":")[-1]): str(i) for t, i in zip(df[tick], df[ind])}
    small.write_text(json.dumps(out, sort_keys=True))
    return out


def norm_ticker(t: str) -> str:
    """BRK.B, BRK-B and BRK/B are the same company."""
    return re.sub(r"[.\-/]", ".", t.strip().upper())


def base_rates() -> dict:
    """Everything the model needs, in one dict (also what the tests fake)."""
    return {"rates": rates(), "industries": industries()}


def cost_of_capital(ind: dict, rf: float, erp: float, beta: float | None = None) -> float:
    """Today's cost of capital for an industry: Damodaran's industry beta and debt mix,
    re-priced with this month's Treasury rate and risk premium."""
    b = beta if beta is not None else ind["beta"]
    e = ind["equity_weight"] if ind.get("equity_weight") is not None else 0.8
    ke = rf + b * erp
    kd = (rf + (ind.get("debt_spread") or 0.01)) * (1 - MARGINAL_TAX)
    return e * ke + (1 - e) * kd
