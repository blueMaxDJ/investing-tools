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


def test_account_types():
    assert tracker.account_type("Roth IRA ...4321") == "roth"
    assert tracker.account_type("401(K) PLAN") == "tax_deferred"
    assert tracker.account_type("Rollover IRA") == "tax_deferred"
    assert tracker.account_type("HSA Brokerage") == "hsa"
    assert tracker.account_type("Individual Brokerage") == "taxable"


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
