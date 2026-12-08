#!/usr/bin/env python3
"""
Portfolio tracker: one view of every account, re-priced daily.

    python portfolio/tracker.py sync  statement1.pdf 401k.csv roth.xlsx ...
    python portfolio/tracker.py update            # daily: re-price, health check, dashboard, notify
    python portfolio/tracker.py open              # open the dashboard
    python portfolio/tracker.py accounts          # list accounts (to rename / set types)
    python portfolio/tracker.py telegram-setup    # daily Telegram message from your own bot
    python portfolio/tracker.py email-setup       # or a daily email (asks for an app password)
    python portfolio/tracker.py notify-test       # send today's email / message now
    python portfolio/tracker.py remote-setup ...  # keep the data in a private GitHub repo,
                                                  # encrypted; GitHub runs the daily job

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

# Daily notification (email / Telegram). Set up email with:  tracker.py email-setup
notify: {}

# Top finance news in the daily email (0 = off)
news: 5

# Analyst price targets for your largest single stocks in the daily email (0 = off)
analysts: 10
"""

ACCOUNT_TYPES = ("taxable", "tax_deferred", "roth", "hsa")
TYPE_LABEL = {"taxable": "Taxable", "tax_deferred": "Tax-deferred (401k / IRA)",
              "roth": "Roth (tax-free)", "hsa": "HSA"}
INSTITUTIONS = [
    ("Gusto", r"gusto"), ("Guideline", r"guideline"),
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


def read_statements(files: list[Path]) -> tuple[dict, list]:
    """Statements → {account key: account}. Reads files only; writes nothing
    (the web page uses this to build what it sends to the private repo)."""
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
    return accounts, report


def sync(files: list[Path], merge: bool = False) -> dict:
    accounts, report = read_statements(files)
    if not accounts:
        raise SystemExit("No accounts read. Nothing changed.")
    snap = save_snapshot(accounts, merge)
    print(f"\nSynced {len(snap['accounts'])} account(s) → {CURRENT}")
    for name, key, rec in report:
        mark = {True: "✓ reconciled", False: "✗ DOES NOT RECONCILE", None: "? no total to check"}
        print(f"  {name:<38} {key or '':<52} {mark.get(rec, rec)}")
    return snap


def save_snapshot(accounts: dict, merge: bool = False) -> dict:
    cfg = load_config()
    classify(accounts, cfg)
    prev = load_current()
    if merge and prev:
        keep = {k: v for k, v in prev["accounts"].items() if k not in accounts}
        accounts = keep | accounts
    snap = {"synced_at": datetime.now().isoformat(timespec="seconds"),
            "accounts": accounts}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    _write_json(HOME / "snapshots" / f"{stamp}.json", snap)
    _write_json(CURRENT, snap)
    return snap


def classify(accounts: dict, cfg: dict):
    """Assign strategy sleeves (same rules as the rebalancer), in place."""
    targets = yaml.safe_load(_targets_path(cfg).read_text())
    mf_top, mf_sec, mf_flags = rb.load_mf(_mf_path(), int(targets["rules"]["mf_top_n"]))
    holdings = []
    for a in accounts.values():
        for h in a["holdings"]:
            holdings.append(rb.Holding(**{k: v for k, v in h.items()
                                          if k in rb.Holding.__dataclass_fields__
                                          and k not in ("sleeve", "split", "notes")}))
    rb.classify(holdings, {"overrides": targets.get("overrides") or {}},
                mf_top, mf_sec, mf_flags, {})
    it = iter(holdings)
    for a in accounts.values():
        a["holdings"] = [asdict(next(it)) for _ in a["holdings"]]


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
    names = account_names(accts, cfg)
    for a in accts.values():
        for h in a["holdings"]:
            p = dict(h, account=a["key"], account_name=names[a["key"]],
                     account_id=(m.group() if (m := re.search(r"…\w+$", a["label"])) else ""),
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


KINDS = [(r"\broth\b.*\b40[13]", "Roth 401(k)"), (r"\broth\b", "Roth IRA"),
         (r"rollover", "Rollover IRA"), (r"\bsep\b", "SEP IRA"), (r"\bsimple\b", "SIMPLE IRA"),
         (r"inherited|beneficiary", "Inherited IRA"), (r"\b401", "401(k)"), (r"\b403", "403(b)"),
         (r"\b457", "457(b)"), (r"\bhsa\b|health savings", "HSA"), (r"traditional|\bira\b", "IRA"),
         (r"joint", "Joint"), (r"trust", "Trust"), (r"custodial|utma|ugma", "Custodial"),
         (r"individual", "Individual"), (r"brokerage|margin|cash account|trading", "Brokerage")]


def short_name(institution: str, label: str) -> str:
    """'E*TRADE', 'Self-Directed Brokerage Account …1234' → 'E*TRADE Brokerage'."""
    kind = next((k for pat, k in KINDS if re.search(pat, label, re.I)),
                re.sub(r"\s*…\w+$", "", label).strip())
    return f"{institution} {kind}" if institution != "Unknown" else kind


def account_names(accts: dict, cfg: dict) -> dict[str, str]:
    """Short display name per account key; config.yaml names win; clashes get …1234."""
    auto = {k: short_name(a["institution"], a["label"]) for k, a in accts.items()}
    out = {}
    for k, a in accts.items():
        o = cfg["accounts"].get(k) or cfg["accounts"].get(a["label"]) or {}
        name = auto[k]
        if list(auto.values()).count(name) > 1 and (m := re.search(r"…\w+$", a["label"])):
            name = f"{name} {m.group()}"
        out[k] = o.get("name") or name
    return out


def _acct_name(a, cfg):
    return account_names({a["key"]: a}, cfg)[a["key"]]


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


def update(notify: bool = True, prices: pd.DataFrame | None = None,
           strict: bool = False) -> dict:
    """strict (GitHub job): fail instead of reporting stale statement values when no
    market prices came back, and fail when a configured notification wasn't sent,
    so the failed run (and GitHub's failure email) tells you."""
    import health
    import dashboard
    cfg = load_config()
    snap = load_current()
    if not snap:
        raise SystemExit("No holdings yet. Run:  tracker.py sync <statements…>")
    classify(snap["accounts"], cfg)          # pick up rule / fund-list changes
    positions, prices, unpriced = price_positions(snap, cfg, prices)
    if strict and not any(p["priced"] == "market" for p in positions):
        raise SystemExit("No market prices came back (Yahoo Finance unreachable?)")
    day = prices.index[-1].date().isoformat() if len(prices) else date.today().isoformat()
    hist = append_history(day, positions)
    series = holdings_series(positions, prices)
    targets = yaml.safe_load(_targets_path(cfg).read_text())
    info = market.info(sorted({p["symbol"] for p in positions if p["priced"] == "market"}),
                       INFO_CACHE)
    rep = health.analyze(snap, positions, unpriced, series, prices.get("SPY"), info,
                         targets, day)
    import advice
    rep["plan"] = advice.recommend(positions, targets, _mf_path())
    n_news = cfg.get("news", 5)                 # config.yaml: `news: 0` turns it off
    if notify and n_news:
        import news
        try:
            rep["news"] = news.top_news(positions, info, HOME / "cache", int(n_news))
        except Exception as e:                   # noqa: BLE001  news must never stop the email
            print(f"news: skipped ({type(e).__name__})")
    n_an = cfg.get("analysts", 10)               # config.yaml: `analysts: 0` turns it off
    if notify and n_an:
        import analysts
        try:
            rep["analysts"] = analysts.targets(positions, info, int(n_an))
        except Exception as e:                   # noqa: BLE001
            print(f"analysts: skipped ({type(e).__name__})")
    DASHBOARD.write_text(dashboard.render(rep, hist))
    os.chmod(DASHBOARD, 0o600)
    _write_json(HOME / "reports" / f"{day}.json", rep)
    text = health.summary_text(rep)
    print(text)
    print(f"\nDashboard → {DASHBOARD}")
    if notify:
        import notify as nt
        if not nt.send(cfg["notify"], text, DASHBOARD, rep) and strict:
            raise SystemExit("The notification could not be sent")
    return rep


# ── notifications ────────────────────────────────────────────────────────────

SECRETS = HOME / "secrets"


def _save_notify(section: str, value: dict):
    """Write notify.<section> into config.yaml, keeping the rest of the file (and comments)."""
    cfg = load_config()
    notify = dict(cfg["notify"]) | {section: value}
    block = yaml.safe_dump({"notify": notify}, sort_keys=False, default_flow_style=False)
    text = CONFIG.read_text()
    m = re.search(r"^notify:.*?(?=^\S|\Z)", text, re.M | re.S)
    text = (text[:m.start()] + block + text[m.end():]) if m else text.rstrip() + "\n\n" + block
    CONFIG.write_text(text)
    os.chmod(CONFIG, 0o600)


def _write_secret(name: str, value: str) -> Path:
    SECRETS.mkdir(parents=True, exist_ok=True)
    os.chmod(SECRETS, 0o700)
    path = SECRETS / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value.strip() + "\n")
    os.chmod(path, 0o600)
    return path


def email_setup(user=None, to=None, host=None, port=None, password_stdin=False):
    import getpass
    import notify as nt
    user = user or input("Your email address (sends the email): ").strip()
    to = to or input(f"Send the daily email to [{user}]: ").strip() or user
    dom = user.split("@")[-1].lower()
    guess = nt.SMTP_HOSTS.get(dom)
    if not host and not guess:
        mx = _mx(dom)
        if "google" in mx:
            guess = ("smtp.gmail.com", 587)                 # Google Workspace
        elif "outlook" in mx:
            guess = ("smtp.office365.com", 587)             # Microsoft 365
    host = host or (guess[0] if guess else input("SMTP server (e.g. smtp.gmail.com): ").strip())
    port = int(port or (guess[1] if guess else 587))
    if "gmail" in host:
        print("\nGmail / Google Workspace needs an *app password* (not your normal password):\n"
              "  1. Turn on 2-Step Verification for this Google account.\n"
              "  2. Create one at https://myaccount.google.com/apppasswords (name it 'portfolio').\n"
              "  3. Paste the 16 letters below (spaces are fine). It is stored only in\n"
              f"     {SECRETS / 'smtp_password'} (readable only by you).\n")
    pw = sys.stdin.readline() if password_stdin else getpass.getpass("App password: ")
    pw = pw.replace(" ", "").strip()
    if not pw:
        raise SystemExit("No password given. Nothing changed.")
    path = _write_secret("smtp_password", pw)
    _save_notify("email", {"smtp_host": host, "smtp_port": port, "user": user, "to": to,
                           "password_file": str(path), "attach_dashboard": True})
    print(f"Saved email settings to {CONFIG}")
    notify_test()


def telegram_setup(token: str | None = None, token_stdin: bool = False, wait: int = 180):
    import getpass
    import time
    import notify as nt
    print("Telegram setup\n"
          "  1. In Telegram, open @BotFather, send /newbot, pick a name and a username\n"
          "     ending in 'bot'. BotFather replies with a token like 123456789:AAF...\n"
          "  2. Paste the token below. It is stored only in\n"
          f"     {SECRETS / 'telegram_token'} (readable only by you).\n")
    token = (token or (sys.stdin.readline() if token_stdin else
                       getpass.getpass("Bot token: "))).strip()
    if not re.fullmatch(r"\d+:[\w-]{30,}", token):
        raise SystemExit("That doesn't look like a bot token (digits:letters). Nothing changed.")
    me = nt.tg_call(token, "getMe")
    print(f"\nConnected to your bot @{me['username']}.\n"
          f"  3. Now open https://t.me/{me['username']} in Telegram and press Start "
          f"(or send it any message).\nWaiting up to {wait // 60} minutes …")
    chat, offset, end = None, None, time.time() + wait
    while time.time() < end and chat is None:
        ups = nt.tg_call(token, "getUpdates", timeout=25,
                         **({"offset": offset} if offset else {}))
        for u in ups:
            offset = u["update_id"] + 1
            msg = u.get("message") or u.get("edited_message") or {}
            if msg.get("chat", {}).get("type") == "private":
                chat = msg["chat"]
    if chat is None:
        raise SystemExit("No message reached the bot. Run telegram-setup again and press Start.")
    nt.tg_call(token, "getUpdates", offset=offset, timeout=0)      # mark messages as read
    path = _write_secret("telegram_token", token)
    _save_notify("telegram", {"bot_token_file": str(path), "chat_id": str(chat["id"]),
                              "attach_dashboard": True})
    print(f"Found your chat ({chat.get('first_name', '')}). Saved settings to {CONFIG}")
    notify_test()


def _mx(domain: str) -> str:
    """Mail-server names for a domain (to recognise Google Workspace / Microsoft 365)."""
    import subprocess
    try:
        out = subprocess.run(["dig", "+short", "MX", domain], capture_output=True,
                             text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.lower()


def notify_test():
    """Send the notification for the latest report right now."""
    import health
    import notify as nt
    cfg = load_config()
    if not cfg["notify"]:
        raise SystemExit("No notification configured. Run: tracker.py telegram-setup")
    reports = sorted((HOME / "reports").glob("*.json"))
    rep = json.loads(reports[-1].read_text()) if reports else update(notify=False)
    if not nt.send(cfg["notify"], health.summary_text(rep), DASHBOARD, rep):
        raise SystemExit(1)


# ── private GitHub repo (encrypted) ──────────────────────────────────────────
# Your data can live in a PRIVATE repo, encrypted, where a scheduled GitHub
# Actions job re-prices it and sends the daily email / Telegram message.
# See portfolio/remote/README.md.

KEY = SECRETS / "data_key.pem"
REMOTE_TEMPLATE = Path(__file__).resolve().parent / "remote"
TOOLS_REPO = "blueMaxDJ/investing-tools"


def seal_accounts(accounts: dict, merge: bool, pub_pem: bytes) -> bytes:
    """What the web page and `remote-send` put in the repo's inbox/."""
    import vault
    msg = {"v": 1, "mode": "merge" if merge else "replace",
           "sent_at": datetime.now().isoformat(timespec="seconds"), "accounts": accounts}
    return vault.encrypt(pub_pem, json.dumps(msg, default=str).encode())


def apply_inbox(inbox: Path, key: Path) -> int:
    """Decrypt inbox/*.enc (oldest first) into current.json, then delete them."""
    import vault
    files = sorted(inbox.glob("*.enc")) if inbox.exists() else []
    for f in files:
        msg = json.loads(vault.decrypt(key.read_bytes(), f.read_bytes()))
        accts = msg.get("accounts")
        if msg.get("v") != 1 or not isinstance(accts, dict) or not accts or not all(
                isinstance(a, dict) and isinstance(a.get("holdings"), list)
                for a in accts.values()):
            raise SystemExit(f"{f.name}: not a holdings upload")
        save_snapshot(accts, merge=msg.get("mode") == "merge")
        f.unlink()
    return len(files)


def _gh(*args, input=None, check=True) -> str:
    import subprocess
    r = subprocess.run(["gh", *args], input=input, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"gh {args[0]} {args[1] if len(args) > 1 else ''}: "
                         f"{r.stderr.strip()[:300]}")
    return r.stdout


def _ensure_key() -> bytes:
    import vault
    if not KEY.exists():
        priv, _ = vault.new_keypair()
        _write_secret(KEY.name, priv.decode())
        print(f"Created the encryption key {KEY} (readable only by you).\n"
              "  Back it up now (e.g. in your password manager). GitHub secrets can't be\n"
              "  read back, so this file is the only copy you can get at.")
    return KEY.read_bytes()


def remote_setup(repo: str, tools_ref: str, out: Path, create: bool = False):
    """Build the private repo (workflow + encrypted copy of your data) in OUT.
    With create=True also create it on GitHub (private), or update it if it exists,
    and set its secrets. Safe to run again: an existing repo is pulled first, its
    newer history is kept, and your edited workflow is not overwritten."""
    import subprocess
    import vault
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise SystemExit("--repo must look like OWNER/NAME")
    if not re.fullmatch(r"[0-9a-f]{40}|v[\w.-]+", tools_ref):
        raise SystemExit("--tools-ref must be a full commit SHA or a tag (pinned code)")
    git = lambda *a: subprocess.run(["git", "-C", str(out), *a], check=True,  # noqa: E731
                                    capture_output=True, text=True).stdout
    exists = False
    if create:
        r = subprocess.run(["gh", "repo", "view", repo, "--json", "visibility", "-q",
                            ".visibility"], capture_output=True, text=True)
        exists = r.returncode == 0
        if exists and r.stdout.strip() != "PRIVATE":
            raise SystemExit(f"{repo} exists and is NOT private. Stopping.")
        if exists and not KEY.exists():
            raise SystemExit(f"{repo} already exists, but there is no key at {KEY}.\n"
                             "Restore it from your backup (password manager) into that file "
                             "first; a new key could not read the existing data.")
    priv = _ensure_key()
    if exists:
        if not (out / ".git").exists():
            if out.exists() and any(out.iterdir()):
                raise SystemExit(f"{out} exists but is not a copy of {repo}. Move it away.")
            _gh("repo", "clone", repo, str(out), "--", "-q")
        _gh("auth", "setup-git")
        try:
            git("pull", "-q", "--ff-only", "origin", "main")
        except subprocess.CalledProcessError:
            raise SystemExit(f"Couldn't update {out} from {repo} (local changes?). "
                             f"Move that folder away and run this again.")
        pub = out / "public_key.pem"
        if pub.exists() and pub.read_bytes().strip() != vault.public_from_private(priv).strip():
            raise SystemExit(f"Your key at {KEY} is not the key of {repo}. "
                             "Restore the right one from your backup.")
        _take_newer_from_repo(out / "data", priv)
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    wf_path = out / ".github/workflows/daily.yml"
    if not wf_path.exists():                     # never overwrite your edited schedule
        wf = (REMOTE_TEMPLATE / "daily.yml").read_text()
        wf = wf.replace("__TOOLS_REPO__", TOOLS_REPO).replace("__TOOLS_REF__", tools_ref)
        wf_path.parent.mkdir(parents=True, exist_ok=True)
        wf_path.write_text(wf)
    else:
        print(f"Kept the existing workflow {wf_path.name} (edit TOOLS_REF there to upgrade)")
    (out / "README.md").write_text((REMOTE_TEMPLATE / "README.md").read_text())
    (out / "public_key.pem").write_bytes(vault.public_from_private(priv))
    (out / "inbox").mkdir(exist_ok=True)
    (out / "inbox/.gitkeep").touch()
    vault.pack(HOME, out / "data", priv)
    if not (out / ".git").exists():
        git("init", "-q", "-b", "main")
    me = subprocess.run(["git", "-C", str(Path(__file__).parent), "config", "user.email"],
                        capture_output=True, text=True).stdout.strip()
    name = subprocess.run(["git", "-C", str(Path(__file__).parent), "config", "user.name"],
                          capture_output=True, text=True).stdout.strip()
    # commits in the private repo need a name; fall back if git has none configured
    git("config", "user.email", me or "portfolio@localhost")
    git("config", "user.name", name or "portfolio")
    git("add", "-A")
    if git("status", "--porcelain").strip():
        git("commit", "-q", "-m", "Portfolio data (encrypted)")
    print(f"Private repo prepared in {out}")
    if not create:
        print(f"Next: tracker.py remote-setup --repo {repo} --tools-ref {tools_ref} --create")
        return
    if exists:
        git("push", "-q", "origin", "HEAD:main")
    else:
        _gh("repo", "create", repo, "--private", "--source", str(out), "--push",
            "--description", "Portfolio data (encrypted)")
    if _gh("repo", "view", repo, "--json", "visibility", "-q", ".visibility").strip() \
            != "PRIVATE":
        raise SystemExit(f"{repo} is not private!")
    _gh("secret", "set", "DATA_KEY", "-R", repo, input=priv.decode())
    cfg = load_config()["notify"]
    import notify as nt
    for chan, field, secret in (("email", "password", "SMTP_PASSWORD"),
                                ("telegram", "bot_token", "TELEGRAM_TOKEN")):
        if chan in cfg and (val := nt._secret(cfg[chan], field)):
            _gh("secret", "set", secret, "-R", repo, input=val)
            print(f"  Set secret {secret} (for {chan})")
    print(f"  Set secret DATA_KEY\nDone: https://github.com/{repo}  (private)\n"
          f"Run it now:  gh workflow run daily.yml -R {repo}")


def _take_newer_from_repo(data_dir: Path, priv: bytes):
    """Before re-uploading, copy what the repo has that is newer than this computer:
    history, reports and snapshots written by the daily job always come from the repo;
    current.json if the repo's sync is newer; config.yaml only if this computer still
    has the untouched default (your local edits win otherwise)."""
    import vault
    for enc in sorted(data_dir.rglob("*.enc")) if data_dir.exists() else []:
        rel = enc.relative_to(data_dir).as_posix()[:-4]
        local = HOME / rel
        theirs = vault.decrypt(priv, enc.read_bytes())
        if rel == "config.yaml":
            if local.exists() and local.read_text() != DEFAULT_CONFIG:
                continue
        elif rel == "current.json" and local.exists():
            try:
                if json.loads(local.read_text())["synced_at"] >= \
                        json.loads(theirs)["synced_at"]:
                    continue
            except (KeyError, ValueError):
                pass
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(theirs)
        os.chmod(local, 0o600)


def remote_send(files: list[Path], merge: bool, repo: str):
    """Read statements here and upload the holdings, encrypted, to the repo's inbox."""
    import base64
    accounts, report = read_statements(files)
    if not accounts:
        raise SystemExit("No accounts read. Nothing sent.")
    classify(accounts, load_config())
    pub = base64.b64decode(json.loads(_gh("api", f"repos/{repo}/contents/public_key.pem"))
                           ["content"])
    blob = seal_accounts(accounts, merge, pub)
    name = f"inbox/{datetime.now():%Y%m%d-%H%M%S}-cli.json.enc"
    _gh("api", "-X", "PUT", f"repos/{repo}/contents/{name}", "--input", "-",
        input=json.dumps({"message": "Holdings upload (encrypted)",
                          "content": base64.b64encode(blob).decode()}))
    print(f"Sent {len(accounts)} account(s), encrypted. The repo's job runs now:\n"
          f"  https://github.com/{repo}/actions")


def remote_pull(repo: str):
    """Download and decrypt the repo's data into $PORTFOLIO_HOME (replaces local
    history/reports with the repo's), then rebuild the local dashboard."""
    import shutil
    import tempfile
    import dashboard
    import vault
    if not KEY.exists():
        raise SystemExit(f"No key at {KEY}.")
    tmp = Path(tempfile.mkdtemp(prefix="portfolio-"))
    try:
        _gh("repo", "clone", repo, str(tmp / "r"), "--", "-q", "--depth", "1")
        n = vault.unpack(tmp / "r" / "data", HOME, KEY.read_bytes())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    reports = sorted((HOME / "reports").glob("*.json"))
    if reports and HISTORY.exists():
        DASHBOARD.write_text(dashboard.render(json.loads(reports[-1].read_text()),
                                              pd.read_csv(HISTORY)))
        os.chmod(DASHBOARD, 0o600)
    print(f"Pulled {n} file(s) from {repo}. Open with: tracker.py open")


def remote_kick(repo: str, slot: str | None = None, now: datetime | None = None) -> str:
    """Backup for GitHub's unreliable schedule: if this morning's (am) or afternoon's (pm)
    email hasn't gone out yet, start the job now. The job itself skips an email that was
    already sent, so running this too often is harmless."""
    from zoneinfo import ZoneInfo
    now = now or datetime.now(ZoneInfo("America/Los_Angeles"))
    if now.weekday() >= 5 and not slot:
        return "weekend: nothing to do"
    slot = slot or ("am" if now.hour < 12 else "pm" if (now.hour, now.minute) >= (13, 15) else "")
    if not slot:
        return "between the two emails: nothing to do"
    key = f"{now.date().isoformat()} {slot}"
    try:
        sent = _gh("api", f"repos/{repo}/contents/state/sent.txt",
                   "-H", "Accept: application/vnd.github.raw", check=False)
    except Exception:                                    # noqa: BLE001
        sent = ""
    if key in sent.splitlines():
        msg = f"{key}: already sent"
    else:
        _gh("workflow", "run", "daily.yml", "-R", repo, "-f", f"slot={slot}")
        msg = f"{key}: not sent yet, started the job on GitHub"
    print(msg)
    return msg


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quiet", action="store_true",
                    help="print nothing about your holdings (for GitHub Actions logs)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="read ALL your statements and replace holdings")
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument("--merge", action="store_true",
                   help="only update the accounts in these files; keep the others")
    u = sub.add_parser("update", help="daily: re-price, health check, dashboard, notify")
    u.add_argument("--no-notify", action="store_true")
    u.add_argument("--strict", action="store_true",
                   help="fail if no market prices came back or a notification failed")
    sub.add_parser("open", help="open the dashboard in your browser")
    sub.add_parser("accounts", help="list accounts with their type")
    e = sub.add_parser("email-setup", help="set up the daily email (asks for an app password)")
    e.add_argument("--user"); e.add_argument("--to")
    e.add_argument("--smtp-host"); e.add_argument("--smtp-port", type=int)
    e.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    t = sub.add_parser("telegram-setup", help="set up the daily Telegram message")
    t.add_argument("--token-stdin", action="store_true", help="read the bot token from stdin")
    sub.add_parser("notify-test", help="send the latest report by email / Telegram now")
    i = sub.add_parser("inbox", help="(GitHub job) apply encrypted uploads from DIR")
    i.add_argument("dir", type=Path)
    i.add_argument("--key", type=Path, required=True)
    r = sub.add_parser("remote-setup", help="move your data to a private, encrypted GitHub repo")
    r.add_argument("--repo", required=True, help="OWNER/NAME of the PRIVATE repo")
    r.add_argument("--tools-ref", required=True,
                   help="commit SHA or tag of investing-tools the job runs (pinned)")
    r.add_argument("--dir", type=Path, default=HOME / "remote-repo")
    r.add_argument("--create", action="store_true",
                   help="also create the repo on GitHub and set its secrets (uses gh)")
    rs = sub.add_parser("remote-send", help="read statements, upload holdings (encrypted)")
    rs.add_argument("files", nargs="+", type=Path)
    rs.add_argument("--repo", required=True)
    rs.add_argument("--merge", action="store_true")
    rp = sub.add_parser("remote-pull", help="download + decrypt the repo's data to here")
    rp.add_argument("--repo", required=True)
    rk = sub.add_parser("remote-kick", help="start the GitHub job if today's email hasn't gone out")
    rk.add_argument("--repo", required=True)
    rk.add_argument("--slot", choices=["am", "pm"], help="default: from the time of day")
    args = ap.parse_args(argv)
    if not args.quiet:
        return _run(args)
    import contextlib
    import io
    import traceback
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            _run(args)
    except SystemExit as e:
        if e.code not in (None, 0):
            print("Stopped:", e.code if isinstance(e.code, int) else
                  "see the message by running locally", file=sys.stderr)
        raise SystemExit(1 if e.code else 0)
    except Exception as e:                # don't print the message: it may hold values
        print(f"{type(e).__name__} (details hidden in --quiet mode) at:", file=sys.stderr)
        for fr in traceback.extract_tb(e.__traceback__)[-6:]:
            print(f"  {Path(fr.filename).name}:{fr.lineno} in {fr.name}", file=sys.stderr)
        raise SystemExit(1)


def _run(args):

    if args.cmd == "sync":
        sync(args.files, args.merge)
        update(notify=False)
    elif args.cmd == "update":
        update(notify=not args.no_notify, strict=args.strict)
    elif args.cmd == "open":
        import webbrowser
        if not DASHBOARD.exists():
            raise SystemExit("No dashboard yet. Run sync first.")
        webbrowser.open(DASHBOARD.as_uri())
    elif args.cmd == "accounts":
        cfg = load_config()
        snap = load_current() or {"accounts": {}}
        names = account_names(snap["accounts"], cfg)
        for a in snap["accounts"].values():
            tot = sum(h["value"] for h in a["holdings"])
            print(f"  {names[a['key']]:<24} {_acct_type(a, cfg):<13} as of {a['as_of']}  "
                  f"${tot:>12,.0f}   key: {a['key']}")
        print(f"\nRename or change types in {CONFIG}")
    elif args.cmd == "email-setup":
        email_setup(args.user, args.to, args.smtp_host, args.smtp_port, args.password_stdin)
    elif args.cmd == "telegram-setup":
        telegram_setup(token_stdin=args.token_stdin)
    elif args.cmd == "notify-test":
        notify_test()
    elif args.cmd == "inbox":
        if apply_inbox(args.dir, args.key):
            print("Applied new holdings")
    elif args.cmd == "remote-setup":
        remote_setup(args.repo, args.tools_ref, args.dir, args.create)
    elif args.cmd == "remote-send":
        remote_send(args.files, args.merge, args.repo)
    elif args.cmd == "remote-pull":
        remote_pull(args.repo)
    elif args.cmd == "remote-kick":
        remote_kick(args.repo, args.slot)


if __name__ == "__main__":
    main()
