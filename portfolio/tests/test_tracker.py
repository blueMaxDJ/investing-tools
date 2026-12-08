#!/usr/bin/env python3
"""Offline tests for the portfolio tracker (synthetic statements + fake prices).

    python portfolio/tests/test_tracker.py
"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp()
os.environ["PORTFOLIO_HOME"] = TMP          # never touch real data
os.environ["PORTFOLIO_OFFLINE"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import tracker  # noqa: E402

FX = HERE.parent.parent / "strategy" / "tests" / "fixtures"
FILES = [FX / f for f in ("etrade_like.csv", "schwab_like.xlsx", "fidelity_like.pdf",
                          "morgan_stanley_like.pdf")]


def fake_prices(symbols, up=0.10):
    idx = pd.bdate_range(end=pd.Timestamp("2026-12-01"), periods=252)
    rng = np.random.default_rng(0)
    cols = {}
    for s in symbols:
        r = rng.normal(up / 252, 0.01, len(idx))
        cols[s] = 100 * np.exp(np.cumsum(r))
    return pd.DataFrame(cols, index=idx)


def test_sync_and_update():
    snap = tracker.sync(FILES)
    assert len(snap["accounts"]) == 4
    types = {a["type"] for a in snap["accounts"].values()}
    assert types == {"taxable", "roth"}, types
    assert all(a["reconciled"] for a in snap["accounts"].values())
    assert oct(os.stat(TMP).st_mode & 0o777) == "0o700"

    prices = fake_prices(["AAPL", "INTC", "VOO", "VTI", "VXUS", "BND", "TQQQ", "MTUM",
                          "DBMF", "SMPL", "ABUF", "SPY"])
    prices["AAPL"] = 350.0                                   # flat → AAPL value = 100 × 350
    rep = tracker.update(notify=False, prices=prices)
    pos = {(p["account"], p["symbol"]): p for p in rep["positions"]}
    aapl = next(p for (a, s), p in pos.items() if s == "AAPL")
    assert abs(aapl["value"] - 35000) < 0.01 and aapl["priced"] == "market"
    exa = next(p for (a, s), p in pos.items() if s == "EXA")   # unknown ticker
    assert exa["priced"] == "statement" and exa["value"] == 5100
    voo = next(c for c in rep["top"] if c["symbol"] == "VOO")  # combined across accounts
    assert len(voo["accounts"]) == 2
    assert rep["risk"]["vol"] > 0 and "beta" in rep["risk"]
    assert any("not priced daily" in c["title"] for c in rep["checks"])
    assert 0 <= rep["score"] <= 100
    html = (Path(TMP) / "dashboard.html").read_text()
    assert "<script>" in html and "AAPL" in html and "https://" not in html.split("<script>")[0]
    hist = pd.read_csv(Path(TMP) / "history.csv")
    assert len(hist) == 1 and abs(hist.total[0] - rep["total"]) < 0.01


def test_merge_keeps_other_accounts_and_proxy():
    tracker.sync(FILES)
    snap = tracker.sync([FILES[0]], merge=True)
    assert len(snap["accounts"]) == 4                         # others kept
    snap = tracker.sync([FILES[0]])
    assert len(snap["accounts"]) == 1                         # full replace by default
    # a 401k-style fund with no ticker follows its proxy
    cfg = tracker.CONFIG.read_text().replace("proxies: {}", 'proxies: {"ZZZF": VOO}')
    tracker.CONFIG.write_text(cfg)
    tracker.sync([FILES[1]])
    prices = fake_prices(["VXUS", "MTUM", "VOO", "SPY"])
    prices.loc[prices.index[-1], "VOO"] = prices["VOO"].iloc[-2] * 1.10   # +10% today
    rep = tracker.update(notify=False, prices=prices)
    z = next(p for p in rep["positions"] if p["symbol"] == "ZZZF")
    assert z["priced"] == "proxy VOO" and z["value"] > 2000 and z["day_change"] > 0


def test_split_after_statement_and_price_mismatch():
    tracker.sync([FX / "etrade_like.csv"])                  # as of 2026-11-20: AAPL 100 sh @ $200
    prices = fake_prices(["AAPL", "INTC", "VOO", "BND", "TQQQ", "SPY"])
    prices["AAPL"] = 50.0      # 4-for-1 split on Nov 24; like Yahoo, history is split-adjusted
    prices["INTC"] = 5.0                                      # far from the statement's $20
    prices.attrs["splits"] = {"AAPL": {"2026-11-24": 4.0, "2026-01-05": 2.0}}
    rep = tracker.update(notify=False, prices=prices)
    aapl = next(p for p in rep["positions"] if p["symbol"] == "AAPL")
    assert aapl["qty"] == 400 and abs(aapl["value"] - 20000) < 0.01, aapl   # old split ignored
    assert "split" in aapl["note"]
    titles = " ".join(c["title"] for c in rep["checks"])
    assert "stock split" in titles and "don't match the statement" in titles, titles
    detail = next(c["detail"] for c in rep["checks"] if "don't match" in c["title"])
    assert "INTC" in detail and "AAPL" not in detail, detail


def test_short_names_and_plan():
    snap = tracker.sync(FILES + [FX / "fidelity_report_like.pdf", FX / "gusto_401k_like.pdf"])
    names = tracker.account_names(snap["accounts"], tracker.load_config())
    assert set(names.values()) >= {"Fidelity Rollover IRA", "Gusto 401(k)", "Schwab Roth IRA",
                                   "Fidelity Individual …5678",      # same short name twice:
                                   "Fidelity Individual …8777"}, names  # last digits added
    assert tracker.short_name("E*TRADE", "Self-Directed Brokerage Account …1234") == "E*TRADE Brokerage"
    assert tracker.short_name("E*TRADE", "Roth IRA …1234") == "E*TRADE Roth IRA"
    syms = ["AAPL", "INTC", "VOO", "VTI", "VXUS", "BND", "TQQQ", "MTUM", "DBMF", "SMPL",
            "ABUF", "SPY", "FZROX", "VTSAX", "VTMGX", "EXA"]
    rep = tracker.update(notify=False, prices=fake_prices(syms))
    P = rep["plan"]
    assert P["accounts"] and P["buy_total"] > 0
    for a in P["accounts"]:
        for r in a["actions"]:
            assert r["amount"] >= 50, r
            if "401(k)" in a["name"] and r["action"] == "BUY":      # plan menu only
                assert r["symbol"] in ("VTSAX", "VTMGX"), r
    taxable_buys = {r["symbol"] for a in P["accounts"] if a["type"] == "taxable"
                    for r in a["actions"] if r["action"] == "BUY"}
    assert "BND" not in taxable_buys or not any(               # bonds go to an IRA when it can
        a["type"] == "tax_deferred" and any(r["symbol"] == "FZROX" for r in a["actions"])
        for a in P["accounts"]), P
    html = (Path(TMP) / "dashboard.html").read_text()
    assert "Recommendations" in html and '"plan"' in html


def test_email_setup_and_send(monkeypatch=None):
    import io
    import smtplib
    sent = {}

    class FakeSMTP:                                   # records instead of sending
        def __init__(self, host, port, timeout=None): sent["server"] = (host, port)
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): sent["tls"] = True
        def login(self, u, p): sent["login"] = (u, p)
        def send_message(self, m): sent["msg"] = m

    real, smtplib.SMTP = smtplib.SMTP, FakeSMTP
    real_stdin, sys.stdin = sys.stdin, io.StringIO("abcd efgh ijkl mnop\n")
    try:
        tracker.sync(FILES)
        tracker.update(notify=False, prices=fake_prices(["AAPL", "VOO", "VTI", "VXUS", "SPY"]))
        tracker.email_setup("me@example.com", None or "me@example.com", "smtp.gmail.com", 587,
                            password_stdin=True)
    finally:
        smtplib.SMTP, sys.stdin = real, real_stdin
    assert sent["server"] == ("smtp.gmail.com", 587) and sent["tls"]
    assert sent["login"] == ("me@example.com", "abcdefghijklmnop")     # spaces removed
    secret = Path(TMP) / "secrets" / "smtp_password"
    assert oct(secret.stat().st_mode & 0o777) == "0o600"
    cfg = tracker.CONFIG.read_text()
    assert "abcdefgh" not in cfg and "password_file" in cfg            # secret not in config
    assert "# Rename accounts" in cfg                                  # comments kept
    msg = sent["msg"]
    assert msg["Subject"].startswith("Portfolio $") and "health" in msg["Subject"]
    parts = {p.get_content_type() for p in msg.walk()}
    assert {"text/plain", "text/html"} <= parts
    assert any(p.get_filename() and p.get_filename().endswith(".html") for p in msg.walk())
    body = next(p for p in msg.walk() if p.get_content_type() == "text/html"
                and not p.get_filename()).get_content()
    assert "<script" not in body and "Accounts" in body


def test_telegram_setup_and_send():
    import io
    import notify
    calls = []

    def fake(token, method, files=None, **kw):              # stands in for the Telegram API
        calls.append((method, kw, files))
        if method == "getMe":
            return {"username": "sample_portfolio_bot"}
        if method == "getUpdates":
            return [{"update_id": 7, "message": {"chat": {"id": 4242, "type": "private",
                                                          "first_name": "Jane"}}}]
        return {}

    tracker.CONFIG.write_text(tracker.DEFAULT_CONFIG)       # no email left over from other tests
    real, notify.tg_call = notify.tg_call, fake
    real_stdin, sys.stdin = sys.stdin, io.StringIO("123456:" + "A" * 35 + "\n")
    try:
        tracker.sync(FILES)
        tracker.update(notify=False, prices=fake_prices(["AAPL", "VOO", "VTI", "VXUS", "SPY"]))
        tracker.telegram_setup(token_stdin=True, wait=5)
    finally:
        notify.tg_call, sys.stdin = real, real_stdin
    secret = Path(TMP) / "secrets" / "telegram_token"
    assert oct(secret.stat().st_mode & 0o777) == "0o600"
    cfg = tracker.load_config()["notify"]["telegram"]
    assert cfg["chat_id"] == "4242" and "AAAA" not in tracker.CONFIG.read_text()
    msgs = [kw for m, kw, _ in calls if m == "sendMessage"]
    assert msgs and all(k["chat_id"] == "4242" and len(k["text"]) <= 4096 for k in msgs)
    assert "Portfolio" in msgs[0]["text"] and msgs[0]["parse_mode"] == "HTML"
    assert any(m == "sendDocument" and f for m, _, f in calls)          # dashboard attached
    assert "email" not in tracker.load_config()["notify"]
    long = notify._split("\n\n".join(["x" * 1500] * 7))
    assert len(long) > 1 and all(len(c) <= 4096 for c in long)


def test_account_types():
    assert tracker.account_type("Roth IRA ...4321") == "roth"
    assert tracker.account_type("401(K) PLAN") == "tax_deferred"
    assert tracker.account_type("Rollover IRA") == "tax_deferred"
    assert tracker.account_type("HSA Brokerage") == "hsa"
    assert tracker.account_type("Individual Brokerage") == "taxable"


def test_vault_and_inbox():
    """Encrypted repo round trip: pack/unpack, only changed files rewritten,
    an inbox upload (merge) applied and deleted, wrong key rejected."""
    import json
    import vault
    tracker.CONFIG.write_text(tracker.DEFAULT_CONFIG)
    tracker.sync(FILES)
    priv, pub = vault.new_keypair()
    repo = Path(tempfile.mkdtemp())
    first = vault.pack(Path(TMP), repo / "data", priv)
    assert "current.json" in first and "config.yaml" in first
    assert not any(n.startswith("secrets") or n.endswith(".html") for n in first)
    for enc in (repo / "data").rglob("*.enc"):        # nothing readable in the repo
        assert b"holdings" not in enc.read_bytes()
    assert vault.pack(Path(TMP), repo / "data", priv) == []      # unchanged → no rewrite

    home2 = Path(tempfile.mkdtemp())
    vault.unpack(repo / "data", home2, priv)
    assert (home2 / "current.json").read_text() == tracker.CURRENT.read_text()

    before = tracker.load_current()["accounts"]
    one = {k: v for k, v in list(before.items())[:1]}
    k = next(iter(one))
    one[k] = dict(one[k], holdings=one[k]["holdings"][:1])
    inbox = repo / "inbox"
    inbox.mkdir()
    (inbox / "1.json.enc").write_bytes(tracker.seal_accounts(one, True, pub))
    keyf = repo / "key.pem"
    keyf.write_bytes(priv)
    assert tracker.apply_inbox(inbox, keyf) == 1 and not list(inbox.glob("*.enc"))
    after = tracker.load_current()["accounts"]
    assert set(after) == set(before) and len(after[k]["holdings"]) == 1

    other, _ = vault.new_keypair()
    try:
        vault.decrypt(other, vault.encrypt(pub, b"x"))
        raise AssertionError("wrong key decrypted")
    except ValueError:
        pass
    env = json.loads(vault.encrypt(pub, b"hello"))
    assert env["alg"] == vault.ALG and vault.decrypt(priv, json.dumps(env).encode()) == b"hello"


def test_remote_setup_rerun_keeps_repo_history_and_local_edits():
    """Re-running remote-setup on an existing repo (stale local copy): pulls first,
    keeps the job's newer history, keeps local config edits and the edited workflow,
    and refuses to run without the existing key. GitHub is faked with a bare repo."""
    import subprocess
    import vault
    tmp = Path(tempfile.mkdtemp())
    bare = tmp / "bare.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    fakebin = tmp / "bin"
    fakebin.mkdir()
    (fakebin / "gh").write_text(f"""#!/bin/sh
case "$1 $2" in
  "repo view") echo PRIVATE ;;
  "repo clone") git clone -q {bare} "$4" ;;
  *) cat >/dev/null 2>&1 || true ;;
esac
""")
    os.chmod(fakebin / "gh", 0o755)
    os.environ["PATH"] = f"{fakebin}:{os.environ['PATH']}"
    g = lambda d, *a: subprocess.run(["git", "-C", str(d), *a], check=True,  # noqa: E731
                                     capture_output=True, text=True).stdout
    sha = "a" * 40

    tracker.CONFIG.write_text(tracker.DEFAULT_CONFIG)
    tracker.sync(FILES)
    out = tmp / "local-copy"
    tracker.remote_setup("me/data", sha, out, create=False)
    g(out, "remote", "add", "origin", str(bare))
    g(out, "push", "-q", "origin", "main")

    # the daily job adds history in the repo; the user edits the schedule on GitHub
    job = tmp / "job"
    subprocess.run(["git", "clone", "-q", str(bare), str(job)], check=True)
    for d in (job,):
        g(d, "config", "user.email", "t@example.com"); g(d, "config", "user.name", "t")
    priv = tracker.KEY.read_bytes()
    runner = tmp / "runner"
    vault.unpack(job / "data", runner, priv)
    with open(runner / "history.csv", "a") as f:
        f.write("2099-01-02,1,1,0,0,0\n")
    vault.pack(runner, job / "data", priv)
    wf = job / ".github/workflows/daily.yml"
    wf.write_text(wf.read_text() + "# my edit\n")
    g(job, "commit", "-qam", "job")
    g(job, "push", "-q")

    # user renames an account locally and re-runs setup from the stale copy
    tracker.CONFIG.write_text(tracker.DEFAULT_CONFIG.replace("accounts: {}",
                                                             'accounts: {"x": {name: "Mine"}}'))
    tracker.remote_setup("me/data", sha, out, create=True)
    check = tmp / "check"
    subprocess.run(["git", "clone", "-q", str(bare), str(check)], check=True)
    vault.unpack(check / "data", tmp / "final", priv)
    assert "2099-01-02" in (tmp / "final/history.csv").read_text()       # job's history kept
    assert 'name: "Mine"' in (tmp / "final/config.yaml").read_text()      # local edit kept
    assert "# my edit" in (check / ".github/workflows/daily.yml").read_text()

    # a computer without the key must not create a new one for an existing repo
    saved = tracker.KEY.read_bytes()
    tracker.KEY.unlink()
    try:
        tracker.remote_setup("me/data", sha, tmp / "other", create=True)
        raise AssertionError("ran without the key")
    except SystemExit as e:
        assert "no key" in str(e.code)
    finally:
        tracker.KEY.write_bytes(saved)


def test_strict_update_fails_without_prices():
    tracker.CONFIG.write_text(tracker.DEFAULT_CONFIG)
    tracker.sync(FILES)
    try:
        tracker.update(notify=False, prices=pd.DataFrame(), strict=True)
        raise AssertionError("strict update succeeded with no prices")
    except SystemExit as e:
        assert "No market prices" in str(e.code)


def test_env_secret_wins():
    import notify
    os.environ["PORTFOLIO_SMTP_PASSWORD"] = "from-env"
    try:
        assert notify._secret({"password_file": "/nonexistent"}, "password") == "from-env"
    finally:
        del os.environ["PORTFOLIO_SMTP_PASSWORD"]
    assert notify._secret({"password": "x"}, "password") == "x"


def test_news_ranking():
    import json
    import re
    import health
    import news
    import notify
    now = 1_800_000_000.0
    cache = Path(TMP) / "newscache"
    cache.mkdir(exist_ok=True)
    # VTI holds AAPL (6%) and XYZ (1%); you also own AAPL directly
    (cache / "fund_holdings.json").write_text(json.dumps({
        "VTI": {"top": {"AAPL": 0.06, "XYZ": 0.01}, "names": {"AAPL": "Apple Inc", "XYZ": "Xyz Corp"},
                "_t": now}, "AAPL": {"top": {}, "_t": now}}))
    pos = [{"symbol": "VTI", "priced": "market", "value_now": 60_000},
           {"symbol": "AAPL", "priced": "market", "value_now": 40_000}]
    info = {"VTI": {"quoteType": "ETF"}, "AAPL": {"quoteType": "EQUITY", "shortName": "Apple Inc."}}

    def item(uid, title, pub="Reuters", hours=2, rel=(), q="stock market"):
        return {"uuid": uid, "title": title, "publisher": pub, "link": f"https://x/{uid}",
                "providerPublishTime": now - hours * 3600, "relatedTickers": list(rel), "_q": q}

    items = [
        item("a1", "Apple beats earnings estimates, raises guidance", rel=["AAPL"], q="AAPL"),
        item("a2", "Apple beats earnings estimates and raises its guidance", pub="CNBC", rel=["AAPL"], q="AAPL"),
        item("a3", "3 Apple stocks to buy now?", pub="Motley Fool", rel=["AAPL"], q="AAPL"),
        item("a4", "Apple faces EU antitrust probe", rel=["AAPL"], q="AAPL"),
        item("a5", "Apple CEO to step down, report says", rel=["AAPL"], q="AAPL"),
        item("s1", "SailPoint earnings spotlight", rel=["SAIL", "AAPL"], q="AAPL"),
        item("f1", "Fed signals rate cut as inflation cools", q="Federal Reserve"),
        item("f2", "Stock market today: Dow, S&P 500 slide", rel=["^GSPC", "AAPL"], q="AAPL"),
        item("i1", "Oracle shares plunge 12% after weak cloud guidance", rel=["ORCL"]),
        item("old", "Fed hikes rates", hours=80),
        item("sent", "Treasury yields jump to record", q="Treasury yields"),
    ]
    (cache / "news_seen.json").write_text(json.dumps({"last_run": now - 6 * 3600,
                                                     "seen": {"sent": now - 6 * 3600}}))
    top = news.top_news(pos, info, cache, 5, items=items, now=now)
    ids = [n["uuid"] for n in top]
    assert len(top) == 5 and "old" not in ids and "sent" not in ids   # too old / already sent
    assert "a3" not in ids                                            # fluff
    assert not ({"a1", "a2"} <= set(ids))                             # same story merged
    assert sum(n["key"] == "AAPL" for n in top) == 2                  # max 2 per company
    assert "f1" in ids and "f2" in ids and "s1" not in ids            # market news; side mention
    f2 = next(n for n in top if n["uuid"] == "f2")
    assert f2["kind"] == "market"                                     # roundup = market-wide
    aapl = next(n for n in top if n["key"] == "AAPL")
    assert aapl["why"].startswith("Your AAPL: 43.6% of portfolio (40.0% direct, 3.6% via VTI")
    assert [n["kind"] for n in top] == ["holding"] * 2 + ["market"] * 2 + ["idea"]
    assert next(n for n in top if n["kind"] == "idea")["uuid"] == "i1"   # Oracle: not owned
    seen = json.loads((cache / "news_seen.json").read_text())
    assert set(ids) <= set(seen["seen"]) and seen["last_run"] == now
    # next run: what was sent is not repeated
    again = news.top_news(pos, info, cache, 5, items=items, now=now + 60)
    assert again and not set(ids) & {n["uuid"] for n in again}
    assert re.search(news._mention("ON", "ON Semiconductor Corp"), "ON Semi beats estimates")
    assert not re.search(news._mention("ON", None), "Stocks slide on jobs data")  # exact ticker
    tracker.sync(FILES)
    rep = tracker.update(notify=False, prices=fake_prices(["AAPL", "VOO", "VTI", "VXUS", "SPY"]))
    assert "news" not in rep                                          # only fetched when sending
    html_ = notify.email_html(dict(rep, news=top))
    assert "Top news" in health.summary_text(dict(rep, news=top))
    assert "https://x/a4" in notify.telegram_html(dict(rep, news=top))
    assert "Top news" in html_ and "https://x/a4" in html_ and "New ideas" in html_


def test_workflow_time_gate():
    """The "when" job: each cron → morning / afternoon email in Pacific time (PST or PDT),
    later attempts skipped once that email went out (state/sent.txt), manual runs always."""
    import re
    import subprocess
    wf = (HERE.parent / "remote" / "daily.yml").read_text()
    body = re.search(r"      - id: check\n.*?        run: \|\n(.*?)\n\n", wf, re.S).group(1)
    script = "\n".join(line[10:] for line in body.splitlines())
    crons = re.findall(r'cron: "([^"]+)"', wf)
    d = Path(tempfile.mkdtemp())
    (d / "curl").write_text('#!/bin/sh\nprintf "%s" "$FAKE_SENT"\n')
    (d / "curl").chmod(0o755)

    def gate(off, cron="", slot="", sent=""):
        (d / "date").write_text(f'#!/bin/sh\ncase "$*" in *%z*) echo {off};; *) echo 2026-12-07;; esac\n')
        (d / "date").chmod(0o755)
        out = d / "out"
        out.write_text("")
        r = subprocess.run(["bash", "-e", "-c", script], capture_output=True, text=True,
                           env={"PATH": f"{d}:/usr/bin:/bin", "CRON": cron, "SLOT": slot, "FAKE_SENT": sent,
                                "GH_TOKEN": "x", "GITHUB_API_URL": "https://api", "GITHUB_REPOSITORY": "me/data",
                                "GITHUB_OUTPUT": str(out)})
        assert r.returncode == 0, r.stderr
        kv = dict(line.split("=", 1) for line in out.read_text().splitlines())
        return kv["run"], kv["slot"]

    want = {"-0800": {"25 14": "am", "25 15": "am", "25 16": "am",
                      "15 21": "pm", "55 21": "pm", "15 22": "pm", "55 22": "pm"},
            "-0700": {"25 13": "am", "25 14": "am", "25 15": "am",
                      "15 20": "pm", "55 20": "pm", "15 21": "pm", "55 21": "pm"}}
    for off, slots in want.items():
        for cron in crons:
            hm = " ".join(cron.split()[:2])
            run, slot = gate(off, cron)
            if hm in slots:
                assert (run, slot) == ("true", f"2026-12-07 {slots[hm]}"), (off, cron, run, slot)
                # once that email went out, later attempts don't send it again
                assert gate(off, cron, sent=f"2026-12-06 am\n2026-12-07 {slots[hm]}\n")[0] == "false"
            else:
                assert run == "false", (off, cron)
    assert gate("-0800", "15 21 * * 1-5", sent="2026-12-07 am\n") == ("true", "2026-12-07 pm")
    assert gate("-0800", slot="am") == ("true", "2026-12-07 am")         # backup trigger
    assert gate("-0800", slot="am", sent="2026-12-07 am")[0] == "false"
    assert gate("-0800") == ("true", "")                                   # upload / manual run
    assert "git add -A data inbox state" in wf and "state/sent.txt" in wf


def test_analyst_targets():
    import analysts
    import health
    import notify
    pos = [{"symbol": "AAA", "priced": "market", "value_now": 5000, "price_now": 100.0},
           {"symbol": "AAA", "priced": "market", "value_now": 7000, "price_now": 100.0},   # 2nd account
           {"symbol": "BBB", "priced": "market", "value_now": 9000, "price_now": 50.0},
           {"symbol": "VTI", "priced": "market", "value_now": 90000, "price_now": 300.0},  # a fund
           {"symbol": "NOT", "priced": "market", "value_now": 100, "price_now": 10.0}]
    info = {"AAA": {"quoteType": "EQUITY"}, "BBB": {"quoteType": "EQUITY"},
            "VTI": {"quoteType": "ETF"}, "NOT": {"quoteType": "EQUITY"}}
    rows = [{"firm": "New Firm", "target": 0.0, "prior": 0.0, "date": "2026-11-25"},   # no target
            {"firm": "Firm A", "target": 960.0, "prior": 960.0, "date": "2026-11-10"},  # before 8:1 split
            {"firm": "Firm B", "target": 110.0, "prior": 100.0, "date": "2026-11-01"}]
    x = analysts.latest_change(rows, {"2026-11-20": 8.0}, 90, 140)
    assert x["firm"] == "Firm A" and x["target"] == 120.0 and x["split_adjusted"] and x["kept"]
    x = analysts.latest_change(rows, {}, 90, 140)                      # unadjusted 960: bad data
    assert x["firm"] == "Firm B" and x["prior"] == 100.0 and not x["kept"]
    fake = {"AAA": {"low": 90.0, "median": 120.0, "high": 140.0, "analysts": 30,
                    "latest": {"firm": "Firm A", "target": 120.0, "prior": 120.0, "date": "2026-08-01",
                               "kept": True}},
            "BBB": {"low": 55.0, "median": 60.0, "high": 70.0, "analysts": 5, "latest": None}}
    out = analysts.targets(pos, info, n=2, fetch=lambda s: fake.get(s))
    assert [t["symbol"] for t in out] == ["AAA", "BBB"]              # funds out; top 2 by value (12k, 9k)
    assert abs(out[0]["upside"] - 0.20) < 1e-9 and out[1]["where"] == "below the lowest target"
    assert analysts.targets(pos, info) == []                          # offline: no network in tests
    rep = tracker.update(notify=False, prices=fake_prices(["AAPL", "VOO", "VTI", "VXUS", "SPY"]))
    assert "analysts" not in rep                                      # only fetched when sending
    rep = dict(rep, day="2026-12-04", analysts=out)
    h = notify.email_html(rep)
    assert "Analyst price targets" in h and "$120" in h and "(kept)" in h and "Aug 1, 2026" in h
    assert "over 90 days ago" in h                                    # stale latest change flagged
    assert "AAA" in notify.telegram_html(rep) and "Analyst targets" in health.summary_text(rep)


def test_remote_kick():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    calls = []

    def fake_gh(*a, **k):
        calls.append(a)
        return "2026-12-06 pm\n2026-12-07 am\n" if a[0] == "api" else ""
    real, tracker._gh = tracker._gh, fake_gh
    LA = ZoneInfo("America/Los_Angeles")
    try:
        assert tracker.remote_kick("me/d", now=datetime(2026, 12, 7, 7, 15, tzinfo=LA)).endswith("already sent")
        assert not [c for c in calls if c[0] == "workflow"]
        assert "started" in tracker.remote_kick("me/d", now=datetime(2026, 12, 7, 13, 45, tzinfo=LA))
        assert calls[-1] == ("workflow", "run", "daily.yml", "-R", "me/d", "-f", "slot=pm")
        assert "nothing" in tracker.remote_kick("me/d", now=datetime(2026, 12, 7, 12, 0, tzinfo=LA))
        assert "nothing" in tracker.remote_kick("me/d", now=datetime(2026, 12, 7, 13, 10, tzinfo=LA))
        assert "weekend" in tracker.remote_kick("me/d", now=datetime(2026, 12, 5, 7, 15, tzinfo=LA))
    finally:
        tracker._gh = real


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL {name}: {type(e).__name__}: {e}")
    sys.exit(1 if fails else 0)
