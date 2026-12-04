#!/usr/bin/env python3
"""
Portfolio → strategy alignment planner
======================================

Reads brokerage position statements (CSV, XLSX/XLS, PDF), classifies every
holding into the sleeves defined in quant_strategy_plan.md, checks the rules
(single-stock cap, sector cap, drift bands, leveraged ETFs) and writes a
tax-aware plan to move the portfolio towards the target allocation.

Usage
-----
    python rebalance.py statement1.csv statement2.xlsx statement3.pdf
    python rebalance.py statement.csv --add-cash 20000
    python rebalance.py statement.csv --mode full          # ignore taxes
    python rebalance.py statement.csv --refresh-prices     # re-price via Yahoo

Outputs (in ./output/ next to this script, or --out-dir):
    plan_<date>.md      full report
    trades_<date>.csv   trade list

Privacy: by default nothing leaves your machine. --refresh-prices and --lookup
send the list of ticker symbols (only symbols, no quantities) to Yahoo Finance.

This is a planning aid, not financial advice.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_TARGETS = HERE / "targets.yaml"
DEFAULT_MF = HERE.parent / "magic_formula" / "magic_formula_results.csv"

TARGET_SLEEVES = ["us_core", "intl_core", "bonds", "value_quality",
                  "momentum", "trend", "options"]
NON_TARGET_SLEEVES = ["cash", "leveraged", "unaligned_stock", "other_fund"]
SLEEVE_LABEL = {
    "us_core": "US stock index",
    "intl_core": "International stock index",
    "bonds": "Bonds",
    "value_quality": "Value + quality (Magic Formula)",
    "momentum": "Momentum",
    "trend": "Trend following",
    "options": "Options (cash for puts)",
    "cash": "Cash",
    "leveraged": "Leveraged / inverse ETFs",
    "unaligned_stock": "Single stocks (not in strategy)",
    "other_fund": "Other funds (not in strategy)",
}

# ── built-in ticker knowledge ─────────────────────────────────────────────────
# A value may be a sleeve name or a {sleeve: fraction} split for blended funds.
KNOWN: dict[str, str | dict[str, float]] = {}

def _reg(sleeve, tickers):
    for t in tickers.split():
        KNOWN[t] = sleeve

_reg("us_core", "VTI VOO SPY IVV ITOT SCHB SCHX SPLG VV SCHK IWB IWV VONE VTHR "
                "QQQ QQQM VUG VTV SCHG SCHD IWF IWD RSP DIA MGK MGC VOOG VOOV "
                "IJH IJR VO VB VXF SCHA SCHM MDY IWM IWR SPTM VIG DGRO FXAIX FSKAX "
                "SWPPX SWTSX VFIAX VTSAX VFINX FZROX FNILX "
                # small / mid / extended-market index funds (mostly 401k menus)
                "VSMAX VIMAX VEXAX VSIAX VSGAX VTSMX VIGAX VVIAX VLCAX FSMAX FSMDX "
                "FSSNX FZIPX FZIMX FSKTX SWSSX SWMCX VSTCX")
_reg("intl_core", "VXUS IXUS VEA VWO IEFA IEMG EFA EEM SCHF SPDW VEU ACWX SCHE "
                  "VSS SCZ FZILX FTIHX VTIAX VTMGX VEMAX SWISX IXUS EWJ EWG EWU INDA "
                  "MCHI FXI EWZ EWC EWA FSPSX FSGGX FTIPX VTSNX VFWAX VTMNX VGTSX "
                  "SWISX VDIPX FPADX VEMRX")
_reg("bonds", "BND AGG IEF TLT GOVT VGIT VGLT SCHZ IUSB BNDX VGSH SCHO SCHR SPTL "
              "SPTI EDV ZROZ TIP SCHP VTIP STIP LQD VCIT VCSH MUB VTEB IGSB IGIB "
              "SHY BSV BIV BLV VBTLX FXNAX SWAGX FBND JPST MINT VBIRX VBILX VBLAX "
              "FUAMX FIPDX VTABX VAIPX VTAPX FNBGX FSHBX")
_reg("value_quality", "QVAL IVAL VLUE QUAL AVUV AVDV DFSV DFAT VFVA VFQY COWZ "
                      "RPV SPHQ SYLD DEEP JQUA AVLV")
_reg("momentum", "MTUM QMOM IMOM SPMO JMOM VFMO PDP XMMO")
_reg("trend", "DBMF KMLM CTA WTMF FMF AQMIX ASFYX RSBT HFND")
_reg("cash", "VUSXX VMFXX VMRXX SPAXX FDRXX FZFXX SPRXX SWVXX SNVXX SNOXX TTTXX "
             "BIL SGOV SHV USFR TFLO CASH CORE")
_reg("leveraged", "TQQQ SQQQ UPRO SPXU SPXL SPXS SSO SDS SH PSQ QLD QID SOXL SOXS "
                  "TECL TECS FAS FAZ TNA TZA ERX ERY LABU LABD TMF TMV UVXY SVXY "
                  "NUGT DUST UDOW SDOW URTY SRTY NVDL NVDX TSLL TSLQ CONL MSTU "
                  "FNGU FNGD BITX UCO SCO BOIL KOLD YINN YANG")
# US stock ETFs with an options overlay: monthly buffer funds and covered-call income funds.
# Their market exposure is US large-cap, so they count toward the US index sleeve.
# New money goes to plain index funds, never to these (they cap upside).
OVERLAY = set(f"{p}{m}" for p in ("P", "B", "U", "E")
              for m in ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                        "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))
OVERLAY |= set("BUFR BUFD BALT JEPI JEPQ QYLD XYLD RYLD SPYI QQQI DIVO SVOL "
               "GPIX GPIQ BALI QDTE XDTE ISPY JPEI KNG".split())
_reg("us_core", " ".join(sorted(OVERLAY)))
# Sector, thematic and alternative-income funds: real funds, but no sleeve in the
# strategy. Listed so the report says so plainly instead of asking for an override.
OTHER_FUNDS = set(
    "AMLP MLPA MLPX EMLP AMZA AGIX ARKK ARKW ARKG ARKQ BOTZ ROBO AIQ CHAT SMH SOXX "
    "XLK XLF XLE XLV XLY XLP XLI XLB XLU XLRE XLC VGT VHT VDE VNQ IBB XBI KRE GDX GLD "
    "IAU SLV USO UNG BITO IBIT FBTC ETHA GBTC MAIN ARCC PDI PTY UTG".split())
for _t in OTHER_FUNDS:
    KNOWN[_t] = "other_fund"
KNOWN["VT"] = {"us_core": 0.62, "intl_core": 0.38}
KNOWN["VTWAX"] = {"us_core": 0.62, "intl_core": 0.38}
KNOWN["ACWI"] = {"us_core": 0.63, "intl_core": 0.37}
KNOWN["AOR"] = {"us_core": 0.36, "intl_core": 0.24, "bonds": 0.40}
KNOWN["AOA"] = {"us_core": 0.48, "intl_core": 0.32, "bonds": 0.20}
KNOWN["NTSX"] = {"us_core": 0.60, "bonds": 0.40}          # internally 1.5× levered
KNOWN["RSSB"] = {"us_core": 0.33, "intl_core": 0.17, "bonds": 0.50}  # internally 2×

# Share classes of the same company (combined for the single-stock cap)
SAME_COMPANY = {"GOOG": "GOOGL", "BRK-A": "BRK-B", "BRK.A": "BRK-B", "BRK.B": "BRK-B",
                "FOX": "FOXA", "NWS": "NWSA", "UA": "UAA", "LEN-B": "LEN",
                "HEI-A": "HEI", "BF-A": "BF-B", "LBRDA": "LBRDK", "ZG": "Z"}
company = lambda sym: SAME_COMPANY.get(sym, sym)

FUND_WORDS = re.compile(r"\b(ETF|FUND|TRUST|INDEX|ISHARES|VANGUARD|SPDR|PORTFOLIO|"
                        r"INVESCO|SCHWAB|FIDELITY|PROSHARES|DIREXION)\b", re.I)
CASH_WORDS = re.compile(r"money market|cash & cash|cash and cash|core position|"
                        r"sweep|bank deposit|fdic", re.I)
OPTION_RE = re.compile(r"(\b(PUT|CALL)\b)|(^-?[A-Z]{1,6}\s*\d{6}[CP]\d{3,8}$)", re.I)
TAX_ADV_RE = re.compile(r"\b(IRA|ROTH|401\s?\(?K\)?|403\s?\(?B\)?|HSA|SEP|SIMPLE|457)\b", re.I)
TOTAL_RE = re.compile(r"^(account\s+)?(grand\s+)?totals?\b|^total\b", re.I)

# ── header synonyms (after normalisation) ────────────────────────────────────
COLS = {
    "symbol":   {"symbol", "ticker", "symbol/cusip", "security symbol", "sym",
                 "symbol cusip", "ticker symbol"},
    "desc":     {"description", "security description", "name", "security name",
                 "security", "holding", "investment name", "investment"},
    "qty":      {"quantity", "qty", "shares", "units", "quantity/units",
                 "shares/units", "share quantity", "quantity held"},
    "price":    {"last price", "price", "current price", "last", "market price",
                 "closing price", "last price/close", "price per share"},
    "value":    {"value", "market value", "current value", "mkt value", "total value",
                 "ending value", "ending market value", "marketvalue", "mkt val",
                 "market value total"},
    "cost":     {"cost basis", "total cost", "cost basis total", "cost",
                 "total cost basis", "adjusted cost basis", "cost basis adj"},
    "cost_ps":  {"price paid", "average cost", "avg cost", "avg cost/share",
                 "cost/share", "unit cost", "average cost basis", "cost per share",
                 "avg price", "average price", "average cost/share", "avg unit cost"},
    "gain":     {"total gain", "gain/loss", "unrealized gain/loss", "gain loss",
                 "total gain/loss", "unrealized gain", "gain/loss dollar",
                 "unrealized g/l", "total gain/loss dollar"},
}


def _norm(s) -> str:
    s = str(s or "").lower().replace("%", " pct").replace("$", " ")
    s = re.sub(r"[()*:#\n\r]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _num(s) -> float | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return None if (isinstance(s, float) and math.isnan(s)) else float(s)
    t = str(s).strip()
    if t.lower() in ("", "--", "-", "n/a", "na", "nan", "none", "—"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = re.sub(r"[,$%()\s]", "", t)
    if t.endswith("-"):
        neg, t = True, t[:-1]
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def _mask(label: str) -> str:
    """Tidy an account label and keep only the last 4 digits of long numbers."""
    label = re.sub(r"^(positions|holdings|balances)\s+(for|in)\s+(account\s+)?", "",
                   label.strip(), flags=re.I)
    label = re.split(r"\s+as of\b", label, flags=re.I)[0]
    return re.sub(r"\d{5,}", lambda m: "…" + m.group()[-4:], label).strip()


# ── data model ────────────────────────────────────────────────────────────────

@dataclass
class Holding:
    account: str
    tax_advantaged: bool
    symbol: str
    desc: str
    qty: float | None
    price: float | None
    value: float
    cost: float | None             # total cost basis
    sleeve: str = ""
    split: dict = field(default_factory=dict)   # sleeve → fraction (blended funds)
    sector: str = "Unknown"
    notes: list = field(default_factory=list)
    is_fund: bool = False          # statement lists it under a funds section

    @property
    def gain(self) -> float | None:
        return None if self.cost is None else self.value - self.cost

    def gain_on(self, amount: float) -> float | None:
        """Estimated realized gain for selling `amount` dollars (average cost)."""
        if self.cost is None or self.value <= 0:
            return None
        return amount * (1 - self.cost / self.value)


@dataclass
class Statement:
    path: Path
    account: str
    tax_advantaged: bool
    holdings: list
    stated_total: float | None
    as_of: str
    as_of_is_file_date: bool
    parsed_total: float = 0.0     # frozen at parse time (before any re-pricing)

    def __post_init__(self):
        self.parsed_total = sum(h.value for h in self.holdings)

    @property
    def reconciled(self) -> bool | None:
        if self.stated_total is None:
            return None
        return abs(self.parsed_total - self.stated_total) <= 1.0


# ── file → rows ───────────────────────────────────────────────────────────────

def _rows_from_file(path: Path) -> tuple[list[list[str]], str]:
    """Return (rows, all_text) for CSV / Excel / PDF."""
    ext = path.suffix.lower()
    rows: list[list[str]] = []
    if ext in (".csv", ".txt"):
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            rows = [list(r) for r in csv.reader(f)]
    elif ext in (".xlsx", ".xlsm", ".xls"):
        sheets = pd.read_excel(path, header=None, sheet_name=None, dtype=object)
        for df in sheets.values():
            rows += [["" if pd.isna(c) else str(c) for c in r] for r in df.values.tolist()]
            rows.append([])
    elif ext == ".pdf":
        import pdfplumber
        grid, aligned, lines = [], [], []
        clean = lambda t: [[(c or "").replace("\n", " ").strip() for c in r]
                           for r in t if any((c or "").strip() for c in r)]
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                for t in page.extract_tables() or []:            # ruled tables
                    grid += clean(t) + [[]]
                for t in page.extract_tables({"vertical_strategy": "text",
                                              "horizontal_strategy": "text"}) or []:
                    aligned += clean(t) + [[]]                    # whitespace-aligned
                for line in (page.extract_text() or "").splitlines():
                    lines.append(re.split(r"\s{2,}|\t", line.strip()))
        # Prefer whichever extraction actually contains a positions header.
        has_hdr = lambda rs: any(_header_map(r) for r in rs)
        rows = grid if has_hdr(grid) else aligned if has_hdr(aligned) else lines
        # Text lines carry account names / dates / totals → prepend for metadata
        # (they sit above the table, so they never mix with position rows).
        if rows is not lines:
            meta = [l for l in lines if not _header_map(l)][:15]
            rows = meta + [[]] + rows
    else:
        raise ValueError(f"Unsupported file type: {path.name}")
    text = "\n".join(" ".join(str(c) for c in r) for r in rows)
    return rows, text


def _header_map(row: list[str]) -> dict[str, int] | None:
    found: dict[str, int] = {}
    for i, cell in enumerate(row):
        n = _norm(cell)
        for role, names in COLS.items():
            if role not in found and n in names:
                found[role] = i
                break
    if "symbol" in found and "value" in found and ("qty" in found or "desc" in found):
        return found
    return None


def _find_stated_total(rows: list[list[str]]) -> float | None:
    """Look for an account-summary 'Net/Total Account Value' column."""
    pat = re.compile(r"(net|total) account value|account value|total account|"
                     r"total portfolio value|net worth", re.I)
    for i, r in enumerate(rows[:-1]):
        for j, cell in enumerate(r):
            if pat.search(str(cell)):
                below = rows[i + 1]
                if j < len(below):
                    v = _num(below[j])
                    if v is not None:
                        return v
                # value in the same row, to the right
                for c in r[j + 1:]:
                    v = _num(c)
                    if v is not None:
                        return v
    return None


def _find_account(rows: list[list[str]], fallback: str) -> str:
    pat = re.compile(r"(brokerage|individual|joint|\bira\b|roth|401|403|hsa|trust|"
                     r"rollover|custodial|taxable)", re.I)
    for r in rows[:40]:
        for c in r:
            c = str(c).strip()
            if 3 < len(c) < 60 and pat.search(c) and not _header_map(r):
                return _mask(c)
    return _mask(fallback)


def _find_date(text: str, path: Path) -> tuple[str, bool]:
    pats = [r"Generated at ([A-Z][a-z]{2,8}\.? \d{1,2},? \d{4})",
            r"[Aa]s of[:\s]+([A-Z][a-z]{2,8}\.? \d{1,2},? \d{4})",
            r"[Aa]s of[:\s]+(\d{1,2}/\d{1,2}/\d{2,4})",
            r"[Dd]ate[:\s]+(\d{1,2}/\d{1,2}/\d{2,4})",
            r"(\d{4}-\d{2}-\d{2})"]
    for p in pats:
        m = re.search(p, text)
        if m:
            d = pd.to_datetime(m.group(1).replace(".", ""), errors="coerce")
            if pd.notna(d):
                return d.date().isoformat(), False
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat(), True


# ── Morgan Stanley / E*TRADE "Client Statement" PDFs ─────────────────────────
# Positions are text lines, not a table:
#   SAMPLE INDUSTRIES INC (SMPL) 40.000 25.000 1,200.00 1,000.00 (200.00) — —
#   EXAMPLE CORP CL A (EXA) Purchases 100.000 $50.000 $3,000.00 $5,000.00 $2,000.00
#   Reinvestments 2.000 80.00 100.00 20.00
#   Total 102.000 3,080.00 5,100.00 2,020.00 50.00 0.98
_N = r"(?:\(?\$?-?[\d,]*\.?\d+\)?|—|--)"
MS_HDR = re.compile(r"Security Description\s+Quantity\s+Share Price\s+Total Cost\s+Market Value", re.I)
MS_POS = re.compile(rf"^(?P<name>.+?)\s\((?P<sym>[A-Z][A-Z0-9.\-]{{0,9}})\)\s+"
                    rf"(?:(?P<kind>Purchases)\s+)?(?P<nums>{_N}(?:\s+{_N})*)\s*$")
MS_LOT = re.compile(rf"^(?P<kind>Purchases|Reinvestments|Total)\s+(?P<nums>{_N}(?:\s+{_N})*)\s*$")
MS_ACCT = re.compile(r"Account (?:Summary|Detail)\s+(\d{3}-\d{6}-\d{3})")
MS_TYPE = re.compile(r"([A-Za-z\-]+(?: [A-Za-z\-()]+){0,3} Account)\b")
MS_CASH = re.compile(rf"^CASH, BDP, AND MMFs\s+[\d.]+%\s+(?P<v>{_N})")
MS_TOTAL = re.compile(rf"^TOTAL VALUE\s+100(?:\.00)?%\s+{_N}\s+(?P<v>{_N})")
MS_DATE = re.compile(r"Ending Total Value \(as of (\d{1,2}/\d{1,2}/\d{2,4})\)")


def _parse_ms_pdf(path: Path) -> list[Statement] | None:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        pages = [p.extract_text() or "" for p in pdf.pages]
    text = "\n".join(pages)
    if not MS_HDR.search(text):
        return None
    m = MS_DATE.search(text)
    d = pd.to_datetime(m.group(1), format="%m/%d/%y", errors="coerce") if m else None
    as_of, is_file_date = (d.date().isoformat(), False) if d is not None and pd.notna(d) \
        else _find_date(text, path)

    accts: dict[str, dict] = {}      # account number → {label, holdings, total}
    cur = None
    pending = None                   # (name, sym, price, nums) waiting for its "Total" line
    in_funds = False                 # inside an ETF / mutual-fund section

    def flush():                     # a "Purchases" lot that never got a "Total" line
        nonlocal pending
        if pending and cur is not None and len(pending[3]) >= 4:
            name, sym, _, n = pending
            cur["holdings"].append(Holding(cur["label"], False, sym, name,
                                           n[0], n[1], n[3], n[2], is_fund=in_funds))
        pending = None

    for line in text.splitlines():
        line = line.strip()
        if re.fullmatch(r"(COMMON |PREFERRED )?STOCKS", line):
            flush(); in_funds = False
            continue
        if re.fullmatch(r"(EXCHANGE-TRADED.*FUNDS|MUTUAL FUNDS.*|CLOSED-END FUNDS)", line):
            flush(); in_funds = True
            continue
        am = MS_ACCT.search(line)
        if am:
            num = am.group(1)
            if num not in accts:
                kind = next((t.group(1) for t in MS_TYPE.finditer(text[:text.find(num)])
                             if re.search(r"brokerage|ira|roth|401|retirement|trust|joint|"
                                          r"individual|custodial", t.group(1), re.I)),
                            "Brokerage Account")
                kind = re.sub(r"^(Statement|Client)\s+", "", kind)
                ira = re.search(re.escape(kind) + r"(?:.*\n){1,3}?\s*((?:Roth|Traditional|Rollover|SEP|"
                                r"SIMPLE|Inherited|Beneficiary)\s+IRA)\b", text)
                if ira:                              # "Self-Directed Retirement Account / Roth IRA"
                    kind = ira.group(1)
                last4 = re.sub(r"\D", "", num)[-4:]
                accts[num] = {"label": f"{kind} …{last4}",
                              "holdings": [], "total": None}
            cur = accts[num]
            continue
        if cur is None:
            continue
        if (cm := MS_CASH.match(line)):
            flush()
            v = _num(cm.group("v"))
            if v:
                cur["holdings"].append(Holding(cur["label"], False, "CASH",
                                               "Cash, bank deposits, money market", None, None, v, None))
            continue
        if (tm := MS_TOTAL.match(line)):
            flush()
            cur["total"] = _num(tm.group("v"))
            continue
        if (pm := MS_POS.match(line)):
            flush()
            n = [_num(x) for x in pm.group("nums").split()]
            name, sym = pm.group("name").strip(), pm.group("sym")
            if pm.group("kind"):                     # multi-lot: wait for "Total"
                pending = (name, sym, n[1] if len(n) > 1 else None, n)
            elif len(n) >= 4:                        # qty price cost value [gain …]
                cur["holdings"].append(Holding(cur["label"], False, sym, name,
                                               n[0], n[1], n[3], n[2], is_fund=in_funds))
                pending = None
            continue
        if (lm := MS_LOT.match(line)) and pending:
            if lm.group("kind") == "Total":
                n = [_num(x) for x in lm.group("nums").split()]
                name, sym, price, _ = pending
                if len(n) >= 3:                      # qty cost value [gain income yield]
                    cur["holdings"].append(Holding(cur["label"], False, sym, name,
                                                   n[0], price, n[2], n[1], is_fund=in_funds))
                pending = None
            continue
        if pending and line.startswith(("Rating:", "Next Dividend", "Asset Class")):
            flush()

    flush()
    out = []
    for a in accts.values():
        if a["holdings"]:
            tax = bool(TAX_ADV_RE.search(a["label"]))
            for h in a["holdings"]:
                h.tax_advantaged = tax
            out.append(Statement(path, a["label"], tax, a["holdings"], a["total"],
                                 as_of, is_file_date))
    return out


# Fidelity "Investment Report" PDF (one report can hold several accounts). Example
# (fake numbers):
#   Account # 123-456789
#   JANE Q SAMPLE - ROLLOVER IRA
#   FIDELITY ZERO TOTAL MARKET INDEX $9,000.00 400.000 $25.0000 $10,000.00 $8,000.00 $2,000.00 $90.00
#   (FZROX) 0.900%
#   Total Holdings $10,000.00 ...
_D = r"\$?-?[\d,]+\.\d{2}"
FID_HDR = re.compile(r"INVESTMENT REPORT[\s\S]{0,400}?Fidelity|Fidelity[\s\S]*INVESTMENT REPORT")
FID_ACCT = re.compile(r"^Account #\s*([A-Z0-9][A-Z0-9\-]{5,})$")
FID_POS = re.compile(rf"^(?P<name>[A-Z0-9][A-Z0-9 .,&'/\-]*?)\s+(?P<beg>{_D}|-|--|unavailable)\s+"
                     rf"(?P<qty>-?[\d,]+\.\d{{3}})\s+\$?(?P<px>[\d,]+\.\d{{2,5}})\s+"
                     rf"(?P<end>{_D})(?P<rest>.*)$")
FID_SYM = re.compile(r"\(([A-Z][A-Z0-9.]{0,9})\)")
FID_TOTAL = re.compile(rf"^Total Holdings\s+(?P<v>{_D})")
FID_DATE = re.compile(r"^[A-Z][a-z]+ \d{1,2}, \d{4} - ([A-Z][a-z]+ \d{1,2}, \d{4})$", re.M)
CORE_MMF = {"SPAXX", "FDRXX", "FZFXX", "SPRXX", "FCASH", "VMFXX", "SWVXX"}
_UPPER = {"IRA", "TOD", "HSA", "SEP", "JTWROS", "UTMA", "UGMA", "401K", "403B"}


def _title(s: str) -> str:
    return " ".join(w if w.upper() in _UPPER and w == w.upper() else w.capitalize()
                    for w in s.split())


def _pdf_text(path: Path) -> str:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def _parse_fidelity_report(path: Path, text: str) -> list[Statement] | None:
    if not (FID_HDR.search(text[:3000]) and re.search(r"^Account #", text, re.M)):
        return None
    m = FID_DATE.search(text)
    d = pd.to_datetime(m.group(1), format="%B %d, %Y", errors="coerce") if m else None
    as_of, is_file_date = (d.date().isoformat(), False) if d is not None and pd.notna(d) \
        else _find_date(text, path)

    accts: dict[str, dict] = {}
    cur, in_hold, in_funds, want_label, pending = None, False, False, False, None

    def finish(sym):
        nonlocal pending
        name, n, rest = pending
        pending = None
        toks = rest.split()
        nums = [_num(t) for t in toks]
        cost = nums[0] if len(re.findall(rf"{_D}|not applicable|-|--|unknown", rest)) >= 3 else None
        if sym in CORE_MMF:
            cur["holdings"].append(Holding(cur["label"], False, "CASH", f"{name} ({sym})",
                                           None, None, n["end"], None))
        else:
            cur["holdings"].append(Holding(cur["label"], False, sym, name, n["qty"], n["px"],
                                           n["end"], cost, is_fund=in_funds))

    for raw in text.splitlines():
        line = raw.strip()
        if (am := FID_ACCT.match(line)):
            num = am.group(1)
            last4 = re.sub(r"\D", "", num)[-4:]
            if num not in accts:
                accts[num] = {"label": f"Account …{last4}", "holdings": [], "total": None,
                              "last4": last4}
            cur, want_label, in_hold, pending = accts[num], True, False, None
            continue
        if cur is None:
            continue
        if want_label and " - " in line:            # "OWNER NAME - ROLLOVER IRA"
            kind = _title(" ".join(line.split(" - ")[1:]).replace(" - ", " "))
            cur["label"] = f"{kind} …{cur['last4']}"
            want_label = False
            continue
        if line == "Holdings":
            in_hold = True
            continue
        if line in ("Activity", "Account Summary") or line.startswith("Estimated Cash Flow"):
            in_hold, pending = False, None
            continue
        if not in_hold:
            continue
        if re.match(r"^(Mutual Funds|Exchange Traded Products|Exchange Traded Funds)$", line):
            in_funds = True
            continue
        if re.match(r"^(Stocks|Core Account|Bonds|Other)$", line):
            in_funds = False
            continue
        if (tm := FID_TOTAL.match(line)):
            cur["total"] = _num(tm.group("v"))
            continue
        if pending and (sm := FID_SYM.search(line)):
            extra = line[:sm.start()].strip()
            if extra and not re.search(r"\d", extra):
                pending = (f"{pending[0]} {extra}", pending[1], pending[2])
            finish(sm.group(1))
            continue
        if (pm := FID_POS.match(line)) and not line.startswith("Total"):
            n = {k: _num(pm.group(k)) for k in ("qty", "px", "end")}
            name = pm.group("name").strip()
            if (sm := FID_SYM.search(name)):        # symbol on the same line
                pending = (name[:sm.start()].strip(), n, pm.group("rest"))
                finish(sm.group(1))
            else:
                pending = (name, n, pm.group("rest"))
            continue

    out = []
    for a in accts.values():
        if a["holdings"]:
            tax = bool(TAX_ADV_RE.search(a["label"]))
            for h in a["holdings"]:
                h.account, h.tax_advantaged = a["label"], tax
            out.append(Statement(path, a["label"], tax, a["holdings"], a["total"],
                                 as_of, is_file_date))
    return out or None


# Gusto (Guideline) 401(k) quarterly statement. Fund table, fake numbers:
#   FUND START BOUGHT SOLD INCOME ACTIVITY END
#   VTSAX
#   $1,000.00 $1,200.00
#   Vanguard Total Stock $150.00 -$5.00 $10.00 $45.00
#   10.000 shares 11.000 shares
#   Market Index Fund Admiral Shares
#   Total $1,000.00 ... $1,200.00
GUSTO_HDR = re.compile(r"^FUND START BOUGHT SOLD INCOME ACTIVITY END$", re.M)
GUSTO_TICK = re.compile(r"^([A-Z]{3,6})(?:\s+(\$.*))?$")
_AMT = r"-?\$[\d,]+\.\d\d"


def _parse_gusto_pdf(path: Path, text: str) -> list[Statement] | None:
    if not (re.search(r"gusto|guideline", text, re.I) and GUSTO_HDR.search(text)):
        return None
    m = re.search(r"ACCOUNT BALANCE AS OF (\d{4}-\d{2}-\d{2})", text)
    if m:
        as_of, is_file_date = m.group(1), False
    elif (q := re.search(r"Quarterly Statement Q([1-4]) (\d{4})", text)):
        as_of = (pd.Timestamp(int(q.group(2)), 3 * int(q.group(1)), 1)
                 + pd.offsets.MonthEnd(0)).date().isoformat()
        is_file_date = False
    else:
        as_of, is_file_date = _find_date(text, path)
    acct = re.search(r"ACCOUNT PARTICIPANT DATE RANGE PLAN\s*\n\s*(\S+)", text)
    last4 = re.sub(r"\D", "", acct.group(1))[-4:] if acct else ""
    label = f"401(k) Plan …{last4}" if last4 else "401(k) Plan"

    body = text[GUSTO_HDR.search(text).end():]
    blocks, total = [], None
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("Total "):
            amts = re.findall(_AMT, line)
            total = _num(amts[-1]) if amts else None
            break
        if (tm := GUSTO_TICK.match(line)):
            blocks.append({"sym": tm.group(1), "lines": [tm.group(2) or ""]})
        elif blocks:
            blocks[-1]["lines"].append(line)

    holdings = []
    for b in blocks:
        value = next((_num(a[1]) for a in (re.findall(_AMT, l) for l in b["lines"])
                      if len(a) == 2), None)
        shares = re.findall(r"([\d,]+\.\d+) shares", " ".join(b["lines"]))
        qty = _num(shares[-1]) if shares else None
        name = " ".join(re.sub(rf"{_AMT}|[\d,]+\.\d+ shares|\s-\s|^-\s", " ", l).strip()
                        for l in b["lines"] if re.search(r"[a-z]", l))
        name = re.sub(r"\s+", " ", name).strip() or b["sym"]
        if value is None:
            continue
        if b["sym"] in CORE_MMF:
            holdings.append(Holding(label, True, "CASH", f"{name} ({b['sym']})",
                                    None, None, value, None))
        else:
            holdings.append(Holding(label, True, b["sym"], name, qty,
                                    round(value / qty, 4) if qty else None, value, None,
                                    is_fund=True))
    if not holdings:
        return None
    return [Statement(path, label, True, holdings, total, as_of, is_file_date)]


def parse_statement(path: Path) -> list[Statement]:
    if path.suffix.lower() == ".pdf":
        ms = _parse_ms_pdf(path)
        if ms is not None:
            return ms
        text = _pdf_text(path)
        for parser in (_parse_fidelity_report, _parse_gusto_pdf):
            got = parser(path, text)
            if got is not None:
                return got
    rows, text = _rows_from_file(path)
    as_of, is_file_date = _find_date(text, path)
    default_account = _find_account(rows, path.stem)
    stated_total_summary = _find_stated_total(rows)

    statements: list[Statement] = []
    cur: dict | None = None
    last_header_key = None
    seen: set = set()

    def _close():
        if cur and cur["holdings"]:
            stated = cur["total"] if cur["total"] is not None else (
                stated_total_summary if len(statements) == 0 else None)
            statements.append(Statement(
                path, cur["account"], bool(TAX_ADV_RE.search(cur["account"])),
                cur["holdings"], stated, as_of, is_file_date))

    for i, row in enumerate(rows):
        hmap = _header_map(row)
        if hmap:
            key = tuple(sorted(hmap.items()))
            if cur is not None and key == last_header_key:
                continue                      # repeated header (PDF page break)
            _close()
            # account label: nearest account-looking text above this header
            acct = default_account
            for back in rows[max(0, i - 6):i][::-1]:
                lab = next((str(c) for c in back if TAX_ADV_RE.search(str(c)) or
                            re.search(r"brokerage|individual|joint|account\s*[#:]",
                                      str(c), re.I)), None)
                if lab and len(lab) < 60:
                    acct = _mask(lab.strip())
                    break
            cur = {"map": hmap, "account": acct, "holdings": [], "total": None}
            last_header_key = key
            continue
        if cur is None or not any(str(c).strip() for c in row):
            continue

        m = cur["map"]
        g = lambda role: row[m[role]] if role in m and m[role] < len(row) else ""
        sym = str(g("symbol")).strip().upper()
        desc = str(g("desc")).strip()
        qty, price, value = _num(g("qty")), _num(g("price")), _num(g("value"))
        if value is None and qty is not None and price is not None:
            value = qty * price
        if value is None:
            continue
        if TOTAL_RE.match(sym) or TOTAL_RE.match(desc):
            cur["total"] = value
            continue
        if not sym and not desc:
            continue
        # skip exact duplicates (PDF text fallback repeating table rows)
        dkey = (sym, desc, round(value, 2), qty)
        if dkey in seen:
            continue
        seen.add(dkey)

        cost = _num(g("cost"))
        if cost is None and qty is not None and _num(g("cost_ps")) is not None:
            cost = qty * _num(g("cost_ps"))
        if cost is None and _num(g("gain")) is not None:
            cost = value - _num(g("gain"))
        is_cash = sym == "CASH" or bool(CASH_WORDS.search(desc)) or \
            bool(CASH_WORDS.search(sym)) or (not sym and "cash" in desc.lower())
        if is_cash and (not sym or sym not in KNOWN and not re.fullmatch(r"[A-Z]{1,5}\**", sym)):
            sym = "CASH"
        sym = sym.rstrip("*")          # Fidelity marks core money market as SPAXX**
        if sym == "CASH" or (is_cash and KNOWN.get(sym) in (None, "cash")):
            cost = None
        cur["holdings"].append(Holding(
            cur["account"], False, sym or desc[:12].upper(), desc, qty, price,
            value, cost))
    _close()

    for s in statements:
        for h in s.holdings:
            h.tax_advantaged = s.tax_advantaged
    return statements


# ── classification ───────────────────────────────────────────────────────────

def load_mf(path: Path, top_n: int):
    if not path or not path.exists():
        return None, {}, {}
    df = pd.read_csv(path)
    sectors = dict(zip(df["Ticker"], df["Sector"]))
    flags = dict(zip(df["Ticker"], df.get("Flag", pd.Series([""] * len(df))).fillna("")))
    top = df.sort_values("Overall Rank").head(top_n)
    top = top[top.get("Flag", pd.Series([""] * len(top))).fillna("") == ""]
    return top, sectors, flags


def classify(holdings, cfg, mf_top, mf_sectors, mf_flags, lookup_info):
    overrides = {k.upper(): v for k, v in (cfg.get("overrides") or {}).items()}
    mf_set = set(mf_top["Ticker"]) if mf_top is not None else set()
    for h in holdings:
        s, d = h.symbol, h.desc
        info = lookup_info.get(s, {})
        if s in mf_sectors:
            h.sector = mf_sectors[s]
        elif info.get("sector"):
            h.sector = info["sector"]

        if s in overrides:
            h.sleeve = overrides[s]
        elif s == "CASH" or KNOWN.get(s) == "cash" or (
                CASH_WORDS.search(d) and s not in KNOWN):
            h.sleeve = "cash"
        elif OPTION_RE.search(s) or OPTION_RE.search(d):
            h.sleeve = "options"
            h.notes.append("option contract. Confirm cash is set aside for any short puts")
        elif s in KNOWN:
            k = KNOWN[s]
            if isinstance(k, dict):
                h.split = k
                h.sleeve = max(k, key=k.get)
                if s in ("NTSX", "RSSB"):
                    h.notes.append("fund uses internal leverage (capital-efficient)")
            else:
                h.sleeve = k
            if h.sleeve == "leveraged":
                h.notes.append("leveraged/inverse ETF: volatility drag; strategy says "
                               "don't hold long-term")
        elif info.get("quoteType") in ("ETF", "MUTUALFUND"):
            h.sleeve = _sleeve_from_category(info.get("category") or "")
            if h.sleeve == "other_fund":
                h.notes.append(f"fund category '{info.get('category')}' not mapped. "
                               f"Add an override in targets.yaml")
        elif (FUND_WORDS.search(d) or h.is_fund) and not info.get("quoteType"):
            h.sleeve = "other_fund"
            h.notes.append("looks like a fund. Add an override in targets.yaml, "
                           "or run with --lookup")
        else:
            # single stock
            if s in mf_set:
                h.sleeve = "value_quality"
            else:
                h.sleeve = "unaligned_stock"
                if mf_flags.get(s):
                    h.notes.append(f"Magic Formula flag {mf_flags[s]}. Check by hand")
            country = info.get("country")
            if country and country not in ("United States",):
                h.notes.append(f"foreign company ({country})")
            if h.sector in ("Real Estate", "Financial Services", "Utilities"):
                h.notes.append(f"{h.sector}: excluded by the Magic Formula screen")
        if not h.split:
            h.split = {h.sleeve: 1.0}


def _sleeve_from_category(cat: str) -> str:
    c = cat.lower()
    if "leveraged" in c or "inverse" in c:
        return "leveraged"
    if "money market" in c or "ultrashort" in c:
        return "cash"
    if "trend" in c or "managed futures" in c:
        return "trend"
    if any(w in c for w in ("bond", "treasury", "government", "inflation", "muni",
                            "corporate", "short-term", "intermediate", "long-term")):
        return "bonds"
    if any(w in c for w in ("foreign", "emerging", "world", "global", "europe",
                            "japan", "china", "india", "pacific", "latin", "diversified em")):
        return "intl_core"
    if any(w in c for w in ("large", "mid-cap", "small", "blend", "growth", "value")):
        return "us_core"
    return "other_fund"


# ── network (opt-in) ─────────────────────────────────────────────────────────

def lookup(symbols: list[str]) -> dict:
    import yfinance as yf
    out = {}
    for s in symbols:
        try:
            i = yf.Ticker(s.replace(".", "-")).info or {}
            out[s] = {k: i.get(k) for k in ("quoteType", "category", "sector", "country")}
        except Exception:
            pass
    return out


def refresh_prices(holdings) -> str:
    import yfinance as yf
    syms = sorted({h.symbol for h in holdings
                   if h.sleeve not in ("cash", "options") and h.qty})
    if not syms:
        return ""
    data = yf.download([s.replace(".", "-") for s in syms], period="5d",
                       progress=False, auto_adjust=False)["Close"]
    if isinstance(data, pd.Series):
        data = data.to_frame(syms[0])
    last = data.ffill().iloc[-1]
    for h in holdings:
        p = last.get(h.symbol.replace(".", "-"))
        if h.qty and p is not None and pd.notna(p):
            h.price, h.value = float(p), float(p) * h.qty
    return data.index[-1].date().isoformat()


# ── planning ─────────────────────────────────────────────────────────────────

@dataclass
class Trade:
    action: str
    account: str
    symbol: str
    sleeve: str
    amount: float
    shares: float | None
    est_gain: float | None
    reason: str


def sleeve_totals(holdings, extra: dict | None = None) -> dict[str, float]:
    t = {s: 0.0 for s in TARGET_SLEEVES + NON_TARGET_SLEEVES}
    for h in holdings:
        for sl, frac in h.split.items():
            t[sl] = t.get(sl, 0.0) + h.value * frac
    for k, v in (extra or {}).items():
        t[k] = t.get(k, 0.0) + v
    return t


def build_plan(holdings, cfg, mf_top, mode: str, add_cash: float):
    R = cfg["rules"]
    w = {k: float(v) for k, v in cfg["weights"].items() if k in TARGET_SLEEVES}
    wsum = sum(w.values())
    w = {k: v / wsum for k, v in w.items()}

    total = sum(h.value for h in holdings) + add_cash
    buffer = R["cash_buffer_pct"] / 100 * total
    investable = total - buffer
    target = {k: w.get(k, 0.0) * investable for k in TARGET_SLEEVES}
    cap = R["single_stock_cap_pct"] / 100 * total
    budget = float(R.get("annual_gain_budget", 30000))

    sells: list[Trade] = []
    held_for_tax: list[tuple[Holding, str]] = []
    trim_schedule: list[tuple] = []   # (holding, wanted, this_year, remaining, years)
    candidates: list[tuple] = []      # (priority, -size, holding, wanted, reason)
    sold = {}  # id(h) → dollars sold

    def sell(h: Holding, amt: float, reason: str):
        amt = min(amt, h.value - sold.get(id(h), 0.0))
        if amt <= 1:
            return
        sold[id(h)] = sold.get(id(h), 0.0) + amt
        sh = None
        if h.price and h.qty:
            sh = h.qty if amt >= h.value - 1 else round(amt / h.price, 4)
        sells.append(Trade("SELL", h.account, h.symbol, h.sleeve, amt, sh,
                           None if h.tax_advantaged else h.gain_on(amt), reason))

    is_stock = lambda h: h.sleeve in ("value_quality", "unaligned_stock")
    out_of_plan = ("leveraged", "unaligned_stock", "other_fund")
    co_value: dict[str, float] = {}
    co_largest: dict[str, Holding] = {}
    for h in holdings:
        if is_stock(h):
            k = company(h.symbol)
            co_value[k] = co_value.get(k, 0.0) + h.value
            if k not in co_largest or h.value > co_largest[k].value:
                co_largest[k] = h
    def over_cap(h):   # company excess, charged to its largest position only
        k = company(h.symbol)
        if co_largest.get(k) is not h:
            return 0.0
        return min(h.value, max(0.0, co_value[k] - cap))

    for h in holdings:
        if h.value <= 0 or h.sleeve in ("cash", "options"):
            continue
        g = h.gain
        free = h.tax_advantaged or mode == "full"
        if h.sleeve in out_of_plan:
            if free:
                sell(h, h.value, "not part of strategy" +
                     (" (tax-advantaged account: no tax)" if h.tax_advantaged else ""))
            elif g is not None and g <= 0:
                sell(h, h.value, "not part of strategy; sale harvests a tax loss")
            elif h.sleeve == "leveraged" and R.get("sell_leveraged_now", False):
                sell(h, h.value, "leveraged ETF: sell_leveraged_now is on")
            elif h.sleeve == "leveraged":
                candidates.append((0, -h.value, h, h.value, "leveraged ETF"))
            elif is_stock(h) and over_cap(h) > 1:
                candidates.append((1, -over_cap(h), h, over_cap(h),
                                   f"over {R['single_stock_cap_pct']}% cap"))
            else:
                held_for_tax.append((h, "unrealized gain. Hold; direct new money "
                                        "elsewhere" if g else "cost basis unknown. Hold"))
        elif is_stock(h) and over_cap(h) > 1:          # value_quality over cap
            excess = over_cap(h)
            if free:
                sell(h, excess, f"over {R['single_stock_cap_pct']}% cap")
            else:
                candidates.append((1, -excess, h, excess,
                                   f"over {R['single_stock_cap_pct']}% cap"))

    # Tax-aware: spend a yearly realized-gain budget (topped up by harvested
    # losses) on the riskiest positions first: leveraged ETFs, then the
    # largest over-cap stocks.
    harvested = -sum(t.est_gain for t in sells if t.est_gain and t.est_gain < 0)
    left = budget + harvested
    for _, _, h, wanted, why in sorted(candidates, key=lambda c: (c[0], c[1])):
        ratio = h.gain_on(1.0)          # realized gain per $1 sold
        if ratio is None:
            held_for_tax.append((h, f"{why}; cost basis unknown. Decide manually"))
            continue
        amt = wanted if ratio <= 0 else min(wanted, max(0.0, left) / ratio)
        if amt > 1:
            sell(h, amt, f"{why}: " + ("full" if amt >= wanted - 1 else
                                       "partial, limited by yearly gain budget"))
            left -= amt * max(ratio, 0)
        rest = wanted - amt
        if rest > 1:
            trim_schedule.append((h, wanted, amt, rest, None))
            held_for_tax.append((h, f"{why}: remainder sold in later years"))

    # Full mode also trims overweight target sleeves back to target.
    if mode == "full":
        cur = sleeve_totals(holdings)
        for h in holdings:  # subtract already planned sells
            if id(h) in sold:
                for sl, f in h.split.items():
                    cur[sl] -= sold[id(h)] * f
        for sl in TARGET_SLEEVES:
            over = cur[sl] - target[sl]
            if over > 1 and sl != "options":
                members = [h for h in holdings if h.split.get(sl) and h.value > sold.get(id(h), 0)]
                tot = sum((h.value - sold.get(id(h), 0)) * h.split[sl] for h in members)
                for h in members:
                    share = (h.value - sold.get(id(h), 0)) * h.split[sl] / tot
                    sell(h, over * share / h.split[sl], f"{SLEEVE_LABEL[sl]} overweight")

    proceeds = sum(t.amount for t in sells)
    cash_now = sleeve_totals(holdings)["cash"]
    deployable = max(0.0, cash_now + add_cash + proceeds - buffer)

    # current sleeve values after sells
    after = sleeve_totals(holdings)
    for h in holdings:
        if id(h) in sold:
            for sl, f in h.split.items():
                after[sl] -= sold[id(h)] * f
    shortfall = {sl: max(0.0, target[sl] - after[sl]) for sl in TARGET_SLEEVES}
    need = sum(shortfall.values())
    scale = min(1.0, deployable / need) if need > 0 else 0.0
    alloc = {sl: shortfall[sl] * scale for sl in TARGET_SLEEVES}

    buys: list[Trade] = []
    funds = cfg.get("funds", {})
    price_of = {h.symbol: h.price for h in holdings if h.price}
    acct_default = max({h.account for h in holdings},
                       key=lambda a: sum(h.value for h in holdings if h.account == a))

    def buy(sym, sleeve, amt, reason):
        if amt < 1:
            return
        p = price_of.get(sym)
        sh = math.floor(amt / p) if p else None
        buys.append(Trade("BUY", acct_default, sym, sleeve, amt, sh, None, reason))

    for sl in TARGET_SLEEVES:
        amt = alloc[sl]
        if amt < 1:
            continue
        if sl == "options":
            buys.append(Trade("RESERVE", acct_default, "CASH", sl, amt, None, None,
                              "keep as cash to secure cash-secured puts "
                              "(see options_framework.md)"))
            continue
        if sl == "value_quality":
            if mf_top is not None and len(mf_top):
                n = int(cfg["rules"].get("mf_picks", 20))
                per_name = target[sl] / n
                held = {}
                for h in holdings:
                    if h.sleeve == "value_quality":
                        held[h.symbol] = held.get(h.symbol, 0) + h.value - sold.get(id(h), 0)
                left = amt
                for _, r in mf_top.iterrows():
                    if left < 1:
                        break
                    t = r["Ticker"]
                    gap = per_name - held.get(t, 0.0)
                    if gap <= 1:
                        continue
                    if sum(1 for b in buys if b.sleeve == sl) + \
                            sum(1 for v in held.values() if v > 1) >= n and t not in held:
                        break
                    x = min(gap, left)
                    buy(t, sl, x, f"Magic Formula rank #{int(r['Overall Rank'])}")
                    left -= x
                if left >= 1:
                    buy(funds.get("value_quality_fallback", "QVAL"), sl, left,
                        "remaining value sleeve → value ETF")
            else:
                buy(funds.get("value_quality_fallback", "QVAL"), sl, amt,
                    "no Magic Formula results found → value ETF")
            continue
        existing = [h for h in holdings if h.sleeve == sl and h.symbol != "CASH"
                    and h.symbol not in OVERLAY and len(h.split) == 1]
        sym = max(existing, key=lambda h: h.value).symbol if existing else funds.get(sl)
        buy(sym, sl, amt, f"fill {SLEEVE_LABEL[sl]}")

    # projected allocation
    proj = dict(after)
    proj["cash"] = cash_now + add_cash + proceeds
    for b in buys:
        if b.action == "BUY":
            proj[b.sleeve] += b.amount
            proj["cash"] -= b.amount
        else:  # RESERVE: move from cash to options sleeve
            proj["options"] += b.amount
            proj["cash"] -= b.amount

    return {
        "total": total, "target": target, "weights": w, "cap": cap,
        "sells": sells, "buys": buys, "held_for_tax": held_for_tax,
        "trim_schedule": trim_schedule, "projected": proj, "budget": budget,
        "deployable": deployable, "fully_funded": scale >= 0.999,
    }


# ── checks ───────────────────────────────────────────────────────────────────

def rule_checks(holdings, cfg, total):
    R = cfg["rules"]
    out = []
    # single-stock cap (aggregate the same ticker across accounts)
    by_sym: dict[str, float] = {}
    for h in holdings:
        if h.sleeve in ("value_quality", "unaligned_stock"):
            by_sym[company(h.symbol)] = by_sym.get(company(h.symbol), 0) + h.value
    for s, v in sorted(by_sym.items(), key=lambda kv: -kv[1]):
        if v / total * 100 > R["single_stock_cap_pct"]:
            alias = [a for a, b in SAME_COMPANY.items() if b == s and
                     any(h.symbol == a for h in holdings)]
            name = s + (f" (incl. {', '.join(alias)})" if alias else "")
            out.append(f"**{name}** is {v / total:.1%} of the portfolio "
                       f"(cap {R['single_stock_cap_pct']}%)")
    # sector cap within stock-picking sleeves
    stock_total = sum(by_sym.values())
    if stock_total > 0:
        sec: dict[str, float] = {}
        for h in holdings:
            if h.sleeve in ("value_quality", "unaligned_stock"):
                sec[h.sector] = sec.get(h.sector, 0) + h.value
        for s, v in sorted(sec.items(), key=lambda kv: -kv[1]):
            if v / stock_total * 100 > R["sector_cap_pct"] and s != "Unknown":
                out.append(f"Sector **{s}** is {v / stock_total:.0%} of your single "
                           f"stocks (cap {R['sector_cap_pct']}%)")
        unk = sec.get("Unknown", 0)
        if unk / stock_total > 0.25:
            out.append(f"{unk / stock_total:.0%} of single-stock value has unknown "
                       f"sector. Run with `--lookup` for a full sector check")
    for h in holdings:
        if h.sleeve == "leveraged":
            out.append(f"**{h.symbol}** is a leveraged/inverse ETF "
                       f"(${h.value:,.0f}). Volatility drag erodes it over time")
        if h.sleeve == "other_fund" and h.symbol in OTHER_FUNDS:
            out.append(f"**{h.symbol}** ({h.desc[:40]}) is a sector/thematic/income fund "
                       f"with no sleeve in the strategy")
        elif h.sleeve == "other_fund":
            out.append(f"**{h.symbol}** ({h.desc[:40]}) is an unmapped fund. "
                       f"Add it to `overrides` in targets.yaml")
    return out


# ── report ───────────────────────────────────────────────────────────────────

def _m(x):
    return "n/a" if x is None else (f"-${-x:,.0f}" if x < 0 else f"${x:,.0f}")


def write_report(statements, holdings, plan, checks, cfg, args, price_date, out_dir):
    today = date.today().isoformat()
    total = plan["total"]
    R = cfg["rules"]
    cur = sleeve_totals(holdings)
    L = []
    L.append(f"# Portfolio Alignment Plan: {today}\n")
    L.append(f"Mode: **{args.mode}**  ·  New cash added: **{_m(args.add_cash)}**  ·  "
             f"Portfolio value: **{_m(total)}**\n")
    L.append("> Planning aid based on `quant_strategy_plan.md`. Not financial advice. "
             "Check every trade before placing it.\n")

    L.append("## 1. Statements read\n")
    L.append("| File | Account | Prices as of | Positions | Parsed total | "
             "Statement total | Reconciled |")
    L.append("|---|---|---|---|---|---|---|")
    stale = []
    for s in statements:
        rec = {True: "✅", False: "❌ **mismatch**", None: "⚠️ no total found"}[s.reconciled]
        asof = s.as_of + (" (file date)" if s.as_of_is_file_date else "")
        L.append(f"| {s.path.name} | {s.account}{' (tax-advantaged)' if s.tax_advantaged else ''}"
                 f" | {asof} | {len(s.holdings)} | {_m(s.parsed_total)} | "
                 f"{_m(s.stated_total)} | {rec} |")
        age = (date.today() - date.fromisoformat(s.as_of)).days
        if age > 14 and not price_date:
            stale.append((s.path.name, age))
    L.append("")
    if any(s.reconciled is False for s in statements):
        L.append("> ❌ At least one statement did not reconcile: the positions read do "
                 "not add up to the statement's total. **Do not trust this plan for that "
                 "account.** Export it as CSV from your broker and re-run.\n")
    if price_date:
        L.append(f"> Prices refreshed from Yahoo Finance as of **{price_date}**.\n")
    for name, age in stale:
        L.append(f"> ⚠️ `{name}` prices are **{age} days old**. Re-export, or run with "
                 f"`--refresh-prices`.\n")

    L.append("## 2. Current vs target allocation\n")
    L.append("| Sleeve | Current | Current % | Target % | Drift | Status |")
    L.append("|---|---|---|---|---|---|")
    for sl in TARGET_SLEEVES + NON_TARGET_SLEEVES:
        c = cur.get(sl, 0)
        tw = plan["weights"].get(sl, 0) * (1 - R["cash_buffer_pct"] / 100) * 100
        if sl == "cash":
            tw = R["cash_buffer_pct"]
        if c == 0 and tw == 0:
            continue
        cp = c / total * 100
        d = cp - tw
        status = "⚠️ outside band" if abs(d) > R["drift_band_pp"] else "ok"
        if sl in ("leveraged", "unaligned_stock", "other_fund") and c > 0:
            status = "not in strategy"
        L.append(f"| {SLEEVE_LABEL[sl]} | {_m(c)} | {cp:.1f}% | {tw:.1f}% | "
                 f"{d:+.1f} pp | {status} |")
    L.append("")

    L.append("## 3. Rule checks\n")
    L += [f"- {c}" for c in checks] or ["- All rule checks passed."]
    L.append("")

    L.append("## 4. This year's trades\n")
    if args.mode == "tax-aware":
        L.append("Tax-aware order: (1) use cash and new money, (2) sell losing "
                 "positions that aren't part of the strategy (harvests tax losses), "
                 "(3) spend a yearly realized-gain budget "
                 f"(**{_m(plan['budget'])}** + harvested losses) on leveraged ETFs "
                 "first, then the largest over-cap stocks. Other profitable positions "
                 "outside the strategy are **held**, not sold.\n")
    sells, buys = plan["sells"], plan["buys"]
    if sells:
        L.append("### Sells\n")
        L.append("| Account | Symbol | Shares | Amount | Est. realized gain | Reason |")
        L.append("|---|---|---|---|---|---|")
        for t in sells:
            sh = "" if t.shares is None else f"{t.shares:,.4g}"
            L.append(f"| {t.account} | {t.symbol} | {sh} | {_m(t.amount)} | "
                     f"{_m(t.est_gain)} | {t.reason} |")
        g = [t.est_gain for t in sells if t.est_gain is not None]
        L.append(f"\n**Estimated net realized gain from sells: {_m(sum(g))}** "
                 f"(taxable accounts only; cost basis from statement, average-cost "
                 f"method).\n")
    if buys:
        L.append("### Buys\n")
        L.append("| Symbol | Sleeve | Amount | Approx. shares | Reason |")
        L.append("|---|---|---|---|---|")
        for t in buys:
            sh = "" if t.shares is None else f"{t.shares:,}"
            L.append(f"| {t.symbol} | {SLEEVE_LABEL[t.sleeve]} | {_m(t.amount)} | "
                     f"{sh} | {t.reason} |")
        L.append("")
        if not plan["fully_funded"]:
            L.append(f"> Cash available ({_m(plan['deployable'])}) isn't enough to "
                     f"reach every target this year. Buys are scaled proportionally. "
                     f"Add new contributions with `--add-cash` and re-run.\n")
    if not sells and not buys:
        L.append("No trades needed.\n")

    L.append("## 5. Projected allocation after these trades\n")
    L.append("| Sleeve | Projected | Projected % | Target % |")
    L.append("|---|---|---|---|")
    for sl in TARGET_SLEEVES + NON_TARGET_SLEEVES:
        p = plan["projected"].get(sl, 0)
        tw = plan["weights"].get(sl, 0) * (1 - R["cash_buffer_pct"] / 100) * 100
        if sl == "cash":
            tw = R["cash_buffer_pct"]
        if abs(p) < 1 and tw == 0:
            continue
        L.append(f"| {SLEEVE_LABEL[sl]} | {_m(p)} | {p / total * 100:.1f}% | {tw:.1f}% |")
    L.append("")

    if plan["held_for_tax"] or plan["trim_schedule"]:
        L.append("## 6. Multi-year transition (held to limit taxes)\n")
        if plan["trim_schedule"]:
            L.append(f"Yearly realized-gain budget: **{_m(plan['budget'])}** "
                     f"(change with `--gain-budget` or `annual_gain_budget` in "
                     f"targets.yaml). Re-run this tool each year; it picks up where "
                     f"it left off.\n")
            L.append("| Symbol | To reduce | Sold this year | Remaining | "
                     "Est. gain on remaining | ≈ Done by |")
            L.append("|---|---|---|---|---|---|")
            cum, b = 0.0, plan["budget"]
            for h, want, now, rest, _ in plan["trim_schedule"]:
                g = max(0.0, h.gain_on(rest) or 0.0)
                cum += g     # same priority order, so rows share one budget in sequence
                done = f"year {1 + math.ceil(cum / b)}" if b > 0 else "n/a"
                L.append(f"| {h.symbol} | {_m(want)} | {_m(now)} | {_m(rest)} | "
                         f"{_m(g)} | {done} |")
            yrs = 1 + math.ceil(cum / b) if b > 0 else None
            L.append(f"| **Total** | | | | **{_m(cum)}** | **≈ {yrs} years** |")
            L.append(f"\nAt {_m(b)} of gains per year (plus harvested losses, which "
                     f"shorten this), finishing the transition takes about **{yrs} "
                     f"years** of re-running this plan. Raise the budget to go faster; "
                     f"new contributions (`--add-cash`) speed up the buys but not the "
                     f"trims.\n")
        if plan["held_for_tax"]:
            L.append("| Account | Symbol | Value | Unrealized gain | Why held |")
            L.append("|---|---|---|---|---|")
            for h, why in sorted(plan["held_for_tax"], key=lambda x: -x[0].value):
                L.append(f"| {h.account} | {h.symbol} | {_m(h.value)} | {_m(h.gain)} | {why} |")
            L.append("")
        L.append("Ways to shrink these over time without large tax bills: sell in "
                 "lower-income years, offset with harvested losses, donate "
                 "appreciated shares instead of cash, or hold them as a fixed "
                 "\"legacy\" sleeve and direct all new money to the strategy.\n")

    L.append("## 7. Holdings and classification\n")
    L.append("| Account | Symbol | Value | % | Sleeve | Sector | Notes |")
    L.append("|---|---|---|---|---|---|---|")
    for h in sorted(holdings, key=lambda h: -h.value):
        sl = ", ".join(f"{SLEEVE_LABEL[k]} {v:.0%}" for k, v in h.split.items()) \
            if len(h.split) > 1 else SLEEVE_LABEL.get(h.sleeve, h.sleeve)
        L.append(f"| {h.account} | {h.symbol} | {_m(h.value)} | {h.value / total:.1%} | "
                 f"{sl} | {h.sector} | {'; '.join(h.notes)} |")
    L.append("")

    L.append("## 8. Assumptions and limits\n")
    L.append("- Statements do not include **purchase dates**, so the plan can't tell "
             "short-term from long-term gains. Check lot dates at your broker before "
             "selling; waiting past 1 year can cut the tax rate substantially.")
    L.append("- Realized gains are estimated with average cost. Choosing specific "
             "high-cost lots at your broker can reduce them.")
    L.append("- Watch the **wash-sale rule**: if you sell at a loss, don't buy the same "
             "or a substantially identical security within 30 days.")
    L.append("- Single stocks count toward the Magic Formula sleeve only if they rank "
             f"in the top {R['mf_top_n']} of the latest screen without a ONE-OFF? flag.")
    L.append("- Buy amounts for stocks not already held are in dollars. Check prices "
             "before ordering.")
    L.append("")

    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / f"plan_{today}.md"
    md.write_text("\n".join(L))
    tr = out_dir / f"trades_{today}.csv"
    pd.DataFrame([t.__dict__ for t in plan["sells"] + plan["buys"]],
                 columns=["action", "account", "symbol", "sleeve", "amount", "shares",
                          "est_gain", "reason"]).to_csv(tr, index=False)
    return md, tr


# ── main ─────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Build a plan to align brokerage holdings with quant_strategy_plan.md",
        epilog="Privacy: --refresh-prices and --lookup send ticker symbols (no "
               "quantities or account info) to Yahoo Finance. Everything else is local.")
    ap.add_argument("files", nargs="+", type=Path, help="CSV / XLSX / XLS / PDF statements")
    ap.add_argument("--targets", type=Path, default=DEFAULT_TARGETS)
    ap.add_argument("--mf-results", type=Path, default=DEFAULT_MF,
                    help="Magic Formula results CSV (default: ../magic_formula/...)")
    ap.add_argument("--mode", choices=["tax-aware", "full"], default="tax-aware",
                    help="tax-aware (default) limits realized gains; full rebalances "
                         "straight to target")
    ap.add_argument("--add-cash", type=float, default=0.0,
                    help="new money you plan to contribute")
    ap.add_argument("--gain-budget", type=float, default=None,
                    help="max net realized capital gain per year in tax-aware mode "
                         "(default from targets.yaml)")
    ap.add_argument("--refresh-prices", action="store_true",
                    help="re-price holdings with current Yahoo prices (network)")
    ap.add_argument("--lookup", action="store_true",
                    help="look up unknown tickers' type/sector/country on Yahoo (network)")
    ap.add_argument("--out-dir", type=Path, default=HERE / "output")
    args = ap.parse_args(argv)

    cfg = yaml.safe_load(args.targets.read_text())
    if args.gain_budget is not None:
        cfg["rules"]["annual_gain_budget"] = args.gain_budget
    statements: list[Statement] = []
    for f in args.files:
        try:
            got = parse_statement(f)
        except Exception as e:
            print(f"✗ {f.name}: could not read ({e})")
            continue
        if not got:
            print(f"✗ {f.name}: no positions table found. Try exporting as CSV")
        statements += got
    if not statements:
        sys.exit(1)
    holdings = [h for s in statements for h in s.holdings]

    mf_top, mf_sec, mf_flags = load_mf(args.mf_results, int(cfg["rules"]["mf_top_n"]))
    info = {}
    if args.lookup:
        unknown = [h.symbol for h in holdings if h.symbol not in KNOWN
                   and h.symbol not in mf_sec and h.symbol != "CASH"
                   and not OPTION_RE.search(h.symbol)]
        print(f"Looking up {len(unknown)} tickers on Yahoo …")
        info = lookup(unknown)
    classify(holdings, cfg, mf_top, mf_sec, mf_flags, info)

    price_date = ""
    if args.refresh_prices:
        print("Refreshing prices from Yahoo …")
        price_date = refresh_prices(holdings)

    plan = build_plan(holdings, cfg, mf_top, args.mode, args.add_cash)
    checks = rule_checks(holdings, cfg, plan["total"])
    md, tr = write_report(statements, holdings, plan, checks, cfg, args, price_date,
                          args.out_dir)

    # terminal summary
    print(f"\nRead {len(statements)} account(s), {len(holdings)} positions, "
          f"total {_m(plan['total'])}")
    for s in statements:
        mark = {True: "reconciled ✓", False: "DOES NOT RECONCILE ✗",
                None: "no statement total to check"}[s.reconciled]
        print(f"  {s.account:<35} {_m(s.parsed_total):>14}   {mark}   (as of {s.as_of})")
    cur = sleeve_totals(holdings)
    print(f"\n  {'Sleeve':<34}{'Now':>8}{'Target':>9}{'After':>9}")
    for sl in TARGET_SLEEVES + NON_TARGET_SLEEVES:
        c, p = cur.get(sl, 0) / plan["total"] * 100, plan["projected"].get(sl, 0) / plan["total"] * 100
        tw = plan["weights"].get(sl, 0) * (100 - cfg["rules"]["cash_buffer_pct"])
        if sl == "cash":
            tw = cfg["rules"]["cash_buffer_pct"]
        if c or tw or abs(p) > 0.05:
            print(f"  {SLEEVE_LABEL[sl]:<34}{c:>7.1f}%{tw:>8.1f}%{p:>8.1f}%")
    g = [t.est_gain for t in plan["sells"] if t.est_gain is not None]
    print(f"\n  Rule issues: {len(checks)}   Sells: {len(plan['sells'])}   "
          f"Buys: {len(plan['buys'])}   Est. realized gain: {_m(sum(g) if g else 0)}")
    print(f"\n  Report → {md}\n  Trades → {tr}")


if __name__ == "__main__":
    main()
