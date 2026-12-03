#!/usr/bin/env python3
"""
Portfolio tracker: one view of every account, re-priced daily.

    python portfolio/tracker.py sync  statement1.pdf 401k.csv roth.xlsx ...
    python portfolio/tracker.py update            # daily: re-price, health check, dashboard, notify
    python portfolio/tracker.py open              # open the dashboard
    python portfolio/tracker.py accounts          # list accounts (to rename / set types)

`sync` replaces your holdings with what the statements say (run it after you
trade, with ALL your statements). `--merge` updates only the accounts in the
files given and keeps the others.

Your data lives outside the repo, in $PORTFOLIO_HOME
(default ~/.local/share/investing-tools/portfolio). Only ticker symbols are
sent to Yahoo Finance for prices.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "strategy"))
sys.path.insert(0, str(HERE))
import rebalance as rb  # noqa: E402
import market  # noqa: E402

HOME = Path(os.environ.get("PORTFOLIO_HOME",
                           Path.home() / ".local/share/investing-tools/portfolio"))
CURRENT = HOME / "current.json"
HISTORY = HOME / "history.csv"
CONFIG = HOME / "config.yaml"
INFO_CACHE = HOME / "cache" / "info.json"
DASHBOARD = HOME / "dashboard.html"

DEFAULT_CONFIG = """\
# Portfolio tracker settings. This file is private and stays on this computer.

# Rename accounts or fix their tax type. Keys are the account labels shown by
# `tracker.py accounts`. Types: taxable, tax_deferred (401k / traditional IRA),
# roth, hsa.
#   "Fidelity|401(K) PLAN …1234": {name: "Fidelity 401k (work)", type: tax_deferred}
accounts: {}

# Funds with no market ticker (common in 401k plans: collective trusts) can
# follow a ticker that tracks the same index. Key: symbol or description.
#   "VANGUARD TARGET RETIREMENT 2050 TRUST": VFIFX
#   "SP 500 INDEX FUND CL R": VOO
proxies: {}

# Target allocation to compare against (default: the repo's strategy/targets.yaml)
targets: null

# Daily notification: none for now. Email / Telegram can be added here later.
notify: {}
"""

ACCOUNT_TYPES = ("taxable", "tax_deferred", "roth", "hsa")
TYPE_LABEL = {"taxable": "Taxable", "tax_deferred": "Tax-deferred (401k / IRA)",
              "roth": "Roth (tax-free)", "hsa": "HSA"}
INSTITUTIONS = [
    ("E*TRADE", r"e\*trade"), ("Morgan Stanley", r"morgan stanley"),
    ("Fidelity", r"fidelity|netbenefits"), ("Schwab", r"schwab"),
    ("Vanguard", r"vanguard"), ("Empower", r"empower"), ("Merrill", r"merrill"),
    ("Robinhood", r"robinhood"), ("Interactive Brokers", r"interactive brokers"),
    ("T. Rowe Price", r"t\. ?rowe"), ("Principal", r"principal financial"),
    ("TIAA", r"\btiaa\b"), ("J.P. Morgan", r"j\.?p\.? ?morgan|\bchase\b"),
    ("Wealthfront", r"wealthfront"), ("Betterment", r"betterment"),
    ("SoFi", r"\bsofi\b"), ("Webull", r"webull"), ("Ally", r"\bally invest"),
]
TICKER_RE = re.compile(r"[A-Z][A-Z0-9.\-]{0,9}")


# ── config / storage ─────────────────────────────────────────────────────────

def load_config() -> dict:
    HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(HOME, 0o700)                       # private: only you can read it
    if not CONFIG.exists():
        CONFIG.write_text(DEFAULT_CONFIG)
        os.chmod(CONFIG, 0o600)
    cfg = yaml.safe_load(CONFIG.read_text()) or {}
    for k in ("accounts", "proxies", "notify"):
        cfg[k] = cfg.get(k) or {}
    return cfg


def load_current() -> dict | None:
    return json.loads(CURRENT.read_text()) if CURRENT.exists() else None


def _write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str))
    tmp.replace(path)
    os.chmod(path, 0o600)


# ── sync: statements → snapshot ──────────────────────────────────────────────

def _head_text(path: Path) -> str:
    """First page / first rows of a statement, to recognise the institution."""
    try:
        if path.suffix.lower() == ".pdf":
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                return pdf.pages[0].extract_text() or ""
        rows, _ = rb._rows_from_file(path)
        return "\n".join(" ".join(map(str, r)) for r in rows[:15])
    except Exception:
        return ""


def institution(path: Path) -> str:
    text = _head_text(path) + " " + path.name
    for name, pat in INSTITUTIONS:
        if re.search(pat, text, re.I):
            return "E*TRADE" if name == "Morgan Stanley" and re.search(r"e\*trade", text, re.I) \
                else name
    return "Unknown"


def account_type(label: str) -> str:
    if re.search(r"\broth\b", label, re.I):
        return "roth"
    if re.search(r"\bhsa\b", label, re.I):
        return "hsa"
    if rb.TAX_ADV_RE.search(label):
        return "tax_deferred"
    return "taxable"


def sync(files: list[Path], merge: bool = False) -> dict:
    cfg = load_config()
    accounts: dict[str, dict] = {}
    report = []
    for f in files:
        try:
            stmts = rb.parse_statement(f)
        except Exception as e:
            report.append((f.name, None, f"could not read: {e}"))
            continue
        if not stmts:
            report.append((f.name, None, "no positions table found (try a CSV export)"))
            continue
        inst = institution(f)
        for s in stmts:
            key = f"{inst}|{s.account}"
            if key in accounts:                   # same account in two files: keep newer
                if accounts[key]["as_of"] >= s.as_of:
                    continue
            accounts[key] = {
                "key": key, "label": s.account, "institution": inst,
                "type": account_type(s.account), "as_of": s.as_of,
                "as_of_is_file_date": s.as_of_is_file_date, "file": f.name,
                "reconciled": s.reconciled, "parsed_total": s.parsed_total,
                "stated_total": s.stated_total,
                "holdings": [asdict(h) for h in s.holdings],
            }
            report.append((f.name, key, s.reconciled))
    if not accounts:
        raise SystemExit("No accounts read. Nothing changed.")

    # sleeves (same classification as the rebalancer) for strategy drift
    mf = _mf_path()
    targets = yaml.safe_load(_targets_path(cfg).read_text())
    mf_top, mf_sec, mf_flags = rb.load_mf(mf, int(targets["rules"]["mf_top_n"]))
    holdings = []
    for a in accounts.values():
        for h in a["holdings"]:
            holdings.append(rb.Holding(**{k: v for k, v in h.items()
                                          if k in rb.Holding.__dataclass_fields__}))
    rb.classify(holdings, {"overrides": targets.get("overrides") or {}},
                mf_top, mf_sec, mf_flags, {})
    it = iter(holdings)
    for a in accounts.values():
        a["holdings"] = [asdict(next(it)) for _ in a["holdings"]]

    prev = load_current()
    if merge and prev:
        keep = {k: v for k, v in prev["accounts"].items() if k not in accounts}
        accounts = keep | accounts
    snap = {"synced_at": datetime.now().isoformat(timespec="seconds"),
            "accounts": accounts}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    _write_json(HOME / "snapshots" / f"{stamp}.json", snap)
    _write_json(CURRENT, snap)

    print(f"\nSynced {len(accounts)} account(s) → {CURRENT}")
    for name, key, rec in report:
        mark = {True: "✓ reconciled", False: "✗ DOES NOT RECONCILE", None: "? no total to check"}
        print(f"  {name:<38} {key or '':<52} {mark.get(rec, rec)}")
    return snap


def _targets_path(cfg) -> Path:
    return Path(cfg.get("targets") or REPO / "strategy" / "targets.yaml").expanduser()


def _mf_path() -> Path | None:
    for p in (REPO / "magic_formula" / "magic_formula_results.csv", REPO / "data" / "mf_ranks.csv"):
        if p.exists():
            return p
    return None


# ── update: re-price, history, health, dashboard ─────────────────────────────

def _priceable(h) -> bool:
    return (h["symbol"] != "CASH" and h["sleeve"] not in ("cash", "options")
            and bool(h.get("qty")) and bool(TICKER_RE.fullmatch(h["symbol"])))


def _proxy_for(h, proxies: dict) -> str | None:
    return proxies.get(h["symbol"]) or proxies.get(h["desc"]) or \
        next((v for k, v in proxies.items() if k.lower() in h["desc"].lower()), None)


def price_positions(snap: dict, cfg: dict, prices: pd.DataFrame | None = None):
    """Return (positions, prices, unpriced). Each position = holding + live value."""
    accts = snap["accounts"]
    proxies = cfg["proxies"]
    syms = {h["symbol"] for a in accts.values() for h in a["holdings"] if _priceable(h)}
    syms |= {p for a in accts.values() for h in a["holdings"]
             if (p := _proxy_for(h, proxies))}
    if prices is None:
        prices = market.price_history(sorted(syms | {"SPY"}), "1y")
    last = prices.ffill().iloc[-1] if len(prices) else pd.Series(dtype=float)
    prev = prices.ffill().iloc[-2] if len(prices) > 1 else last
    splits = prices.attrs.get("splits", {})

    positions, unpriced = [], []
    for a in accts.values():
        for h in a["holdings"]:
            p = dict(h, account=a["key"], account_name=_acct_name(a, cfg),
                     account_type=_acct_type(a, cfg), institution=a["institution"])
            s = h["symbol"]
            if _priceable(h) and pd.notna(last.get(s)):
                # stock splits since the statement date multiply the share count
                f = math.prod(r for d, r in splits.get(s, {}).items() if d > a["as_of"])
                p["qty"] = h["qty"] * f
                if f != 1:
                    p["note"] = f"{f:g}-for-1 split since statement ({h['qty']:g} → {p['qty']:g} sh)"
                p["price_now"] = float(last[s])
                p["value_now"] = p["qty"] * p["price_now"]
                p["day_change"] = p["qty"] * (float(last[s]) - float(prev[s]))
                p["priced"] = "market"
                # sanity: market price on the statement date should match the statement
                on = prices[s][:pd.Timestamp(a["as_of"])].dropna()
                if h.get("price") and len(on) and on.index[-1] >= pd.Timestamp(a["as_of"]) - pd.Timedelta(days=5):
                    gap = float(on.iloc[-1]) * f / h["price"] - 1
                    if abs(gap) > 0.25:
                        p["mismatch"] = gap
            elif (px := _proxy_for(h, proxies)) and px in prices:
                col = prices[px].ffill()
                base = col[:pd.Timestamp(a["as_of"])]
                base = float(base.iloc[-1]) if len(base) else float(col.iloc[0])
                p["value_now"] = h["value"] * float(col.iloc[-1]) / base
                p["day_change"] = h["value"] * (float(col.iloc[-1]) - float(col.iloc[-2])) / base \
                    if len(col) > 1 else 0.0
                p["priced"] = f"proxy {px}"
            else:
                p["value_now"] = h["value"]
                p["day_change"] = 0.0
                p["priced"] = "statement"
                if h["sleeve"] not in ("cash",) and h["symbol"] != "CASH":
                    unpriced.append(p)
            positions.append(p)
    return positions, prices, unpriced


def _acct_name(a, cfg):
    o = cfg["accounts"].get(a["key"]) or cfg["accounts"].get(a["label"]) or {}
    return o.get("name") or (f"{a['institution']} · {a['label']}"
                             if a["institution"] != "Unknown" else a["label"])


def _acct_type(a, cfg):
    o = cfg["accounts"].get(a["key"]) or cfg["accounts"].get(a["label"]) or {}
    t = o.get("type") or a["type"]
    return t if t in ACCOUNT_TYPES else "taxable"


def holdings_series(positions, prices: pd.DataFrame) -> pd.Series:
    """Value of today's holdings over the past year (quantities held constant)."""
    if prices.empty:
        return pd.Series(dtype=float)
    px = prices.ffill().bfill()
    total = pd.Series(0.0, index=px.index)
    for p in positions:
        if p["priced"] == "market":
            total += p["qty"] * px[p["symbol"]]
        elif p["priced"].startswith("proxy"):
            col = px[p["priced"].split()[1]]
            total += p["value_now"] * col / col.iloc[-1]
        else:
            total += p["value_now"]
    return total


def append_history(day: str, positions):
    rows = pd.read_csv(HISTORY) if HISTORY.exists() else pd.DataFrame()
    row = {"date": day, "total": round(sum(p["value_now"] for p in positions), 2)}
    for t in ACCOUNT_TYPES:
        row[t] = round(sum(p["value_now"] for p in positions if p["account_type"] == t), 2)
    rows = rows[rows.get("date", pd.Series(dtype=str)) != day] if len(rows) else rows
    rows = pd.concat([rows, pd.DataFrame([row])], ignore_index=True).sort_values("date")
    rows.to_csv(HISTORY, index=False)
    os.chmod(HISTORY, 0o600)
    return rows


def update(notify: bool = True, prices: pd.DataFrame | None = None) -> dict:
    import health
    import dashboard
    cfg = load_config()
    snap = load_current()
    if not snap:
        raise SystemExit("No holdings yet. Run:  tracker.py sync <statements…>")
    positions, prices, unpriced = price_positions(snap, cfg, prices)
    day = prices.index[-1].date().isoformat() if len(prices) else date.today().isoformat()
    hist = append_history(day, positions)
    series = holdings_series(positions, prices)
    targets = yaml.safe_load(_targets_path(cfg).read_text())
    info = market.info(sorted({p["symbol"] for p in positions if p["priced"] == "market"}),
                       INFO_CACHE)
    rep = health.analyze(snap, positions, unpriced, series, prices.get("SPY"), info,
                         targets, day)
    DASHBOARD.write_text(dashboard.render(rep, hist))
    os.chmod(DASHBOARD, 0o600)
    _write_json(HOME / "reports" / f"{day}.json", rep)
    text = health.summary_text(rep)
    print(text)
    print(f"\nDashboard → {DASHBOARD}")
    if notify:
        import notify as nt
        nt.send(cfg["notify"], text, DASHBOARD)
    return rep


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="read ALL your statements and replace holdings")
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument("--merge", action="store_true",
                   help="only update the accounts in these files; keep the others")
    u = sub.add_parser("update", help="daily: re-price, health check, dashboard, notify")
    u.add_argument("--no-notify", action="store_true")
    sub.add_parser("open", help="open the dashboard in your browser")
    sub.add_parser("accounts", help="list accounts with their type")
    args = ap.parse_args(argv)

    if args.cmd == "sync":
        sync(args.files, args.merge)
        update(notify=False)
    elif args.cmd == "update":
        update(notify=not args.no_notify)
    elif args.cmd == "open":
        import webbrowser
        if not DASHBOARD.exists():
            raise SystemExit("No dashboard yet. Run sync first.")
        webbrowser.open(DASHBOARD.as_uri())
    elif args.cmd == "accounts":
        cfg = load_config()
        snap = load_current() or {"accounts": {}}
        for a in snap["accounts"].values():
            tot = sum(h["value"] for h in a["holdings"])
            print(f"  {a['key']:<55} {_acct_type(a, cfg):<13} as of {a['as_of']}  "
                  f"${tot:,.0f}")
        print(f"\nRename or change types in {CONFIG}")


if __name__ == "__main__":
    main()
