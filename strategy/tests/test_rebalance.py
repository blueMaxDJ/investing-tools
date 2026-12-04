#!/usr/bin/env python3
"""Tests for rebalance.py using synthetic fixtures. Run:  python tests/test_rebalance.py"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import rebalance as rb  # noqa: E402

FX = HERE / "fixtures"
if not all((FX / f).exists() for f in
           ("etrade_like.csv", "schwab_like.xlsx", "fidelity_like.pdf",
            "morgan_stanley_like.pdf")):
    subprocess.run([sys.executable, str(HERE / "make_fixtures.py")], check=True,
                   capture_output=True)


def by_sym(holdings):
    return {h.symbol: h for h in holdings}


def test_etrade_csv():
    [s] = rb.parse_statement(FX / "etrade_like.csv")
    assert s.reconciled, (s.parsed_total, s.stated_total)
    assert s.account == "Individual Brokerage -9999" and not s.tax_advantaged
    assert s.as_of == "2026-11-20"
    h = by_sym(s.holdings)
    assert "TOTAL" not in h and "CASH" in h
    assert abs(h["AAPL"].cost - 5000) < 0.01           # qty × price paid


def test_reconcile_survives_repricing():
    [s] = rb.parse_statement(FX / "etrade_like.csv")
    s.holdings[0].value *= 1.5          # what --refresh-prices does
    assert s.reconciled


def test_schwab_xlsx():
    [s] = rb.parse_statement(FX / "schwab_like.xlsx")
    assert s.reconciled, (s.parsed_total, s.stated_total)
    assert s.tax_advantaged, s.account
    assert s.as_of == "2026-11-21"
    h = by_sym(s.holdings)
    assert h["ZZZF"].cost == 2100                      # (100) parsed as negative gain
    assert "CASH" in h


def test_fidelity_pdf():
    [s] = rb.parse_statement(FX / "fidelity_like.pdf")
    assert s.reconciled, (s.parsed_total, s.stated_total)
    assert "12345678" not in s.account                 # account number masked
    assert s.as_of == "2026-11-25"
    assert len(s.holdings) == 4, [h.symbol for h in s.holdings]


def _classified():
    sts = []
    for f in ("etrade_like.csv", "schwab_like.xlsx", "fidelity_like.pdf",
            "morgan_stanley_like.pdf"):
        sts += rb.parse_statement(FX / f)
    hs = [h for s in sts for h in s.holdings]
    cfg = rb.yaml.safe_load(rb.DEFAULT_TARGETS.read_text())
    rb.classify(hs, cfg, None, {}, {}, {})
    return hs, cfg


def test_morgan_stanley_pdf():
    [s] = rb.parse_statement(FX / "morgan_stanley_like.pdf")
    assert s.reconciled, (s.parsed_total, s.stated_total)
    assert s.account == "Self-Directed Brokerage Account …6789", s.account
    assert "SAMPLE" not in s.account and not s.tax_advantaged
    assert s.as_of == "2026-10-31"
    h = by_sym(s.holdings)
    assert set(h) == {"CASH", "EXA", "SMPL", "VOO", "ABUF"}, set(h)
    exa = h["EXA"]                                   # Purchases + Reinvestments → Total
    assert (exa.qty, exa.price, exa.value, exa.cost) == (102, 50, 5100, 3080)
    assert (h["VOO"].value, h["VOO"].cost) == (6000, 5000)   # lot without a Total line
    assert h["ABUF"].is_fund and not h["SMPL"].is_fund
    rb.classify(s.holdings, {"overrides": {}}, None, {}, {}, {})
    assert h["ABUF"].sleeve == "other_fund" and h["SMPL"].sleeve == "unaligned_stock"
    assert h["VOO"].sleeve == "us_core" and h["CASH"].sleeve == "cash"


def test_etrade_roth_ira_label():
    [s] = rb.parse_statement(FX / "morgan_stanley_roth_like.pdf")
    assert s.account == "Roth IRA …1987" and s.tax_advantaged, s.account
    assert s.reconciled and s.as_of == "2026-11-30"


def test_fidelity_investment_report_many_accounts():
    ss = {s.account: s for s in rb.parse_statement(FX / "fidelity_report_like.pdf")}
    assert set(ss) == {"Rollover IRA …2333", "Individual TOD …8777"}, set(ss)
    ira, ind = ss["Rollover IRA …2333"], ss["Individual TOD …8777"]
    assert ira.tax_advantaged and not ind.tax_advantaged
    assert ira.reconciled and ind.reconciled and ira.as_of == "2026-11-30"
    h = by_sym(ira.holdings)
    assert set(h) == {"CASH", "FZROX"} and h["CASH"].value == 100
    z = h["FZROX"]
    assert (z.qty, z.price, z.value, z.cost, z.is_fund) == (400, 25, 10000, 8000, True)
    e = by_sym(ind.holdings)["EXA"]
    assert (e.qty, e.value, e.cost, e.is_fund) == (60, 3000, 2400, False)


def test_gusto_401k():
    [s] = rb.parse_statement(FX / "gusto_401k_like.pdf")
    assert s.account == "401(k) Plan …2345" and s.tax_advantaged
    assert s.reconciled and s.as_of == "2026-09-30", (s.parsed_total, s.stated_total)
    h = by_sym(s.holdings)
    assert set(h) == {"VTSAX", "VTMGX", "CASH"}
    assert (h["VTSAX"].qty, h["VTSAX"].value, h["VTSAX"].price) == (50, 10000, 200)
    assert "Total Stock Market Index" in h["VTSAX"].desc and "$" not in h["VTSAX"].desc
    assert h["CASH"].value == 0.10


def test_overlay_funds_never_receive_new_money():
    H = rb.Holding
    hs = [H("A", False, "QQQI", "NASDAQ-100 HIGH INC ETF", 100, 50, 5000, 5000),
          H("A", False, "VOO", "VANGUARD S&P 500 ETF", 1, 600, 600, 600),
          H("A", False, "CASH", "cash", None, None, 50000, None),
          H("A", False, "MLPA", "GLOBAL X MLP ETF", 10, 50, 500, 400)]
    cfg = {"overrides": {}, "funds": {"us_core": "VTI"},
           "weights": {"us_core": 100}, "rules": {"single_stock_cap_pct": 5,
           "cash_buffer_pct": 1, "annual_gain_budget": 0, "mf_picks": 20}}
    rb.classify(hs, cfg, None, {}, {}, {})
    assert hs[0].sleeve == "us_core" and hs[3].sleeve == "other_fund"
    plan = rb.build_plan(hs, cfg, None, "tax-aware", 0)
    assert [b.symbol for b in plan["buys"]] == ["VOO"], plan["buys"]


def test_classification():
    hs, _ = _classified()
    h = by_sym(hs)
    expect = {"VOO": "us_core", "VTI": "us_core", "VXUS": "intl_core", "BND": "bonds",
              "MTUM": "momentum", "DBMF": "trend", "TQQQ": "leveraged",
              "VMFXX": "cash", "SPAXX": "cash", "CASH": "cash",
              "AAPL": "unaligned_stock", "INTC": "unaligned_stock",
              "ZZZF": "other_fund", "-XYZ261218P95": "options"}
    for s, sl in expect.items():
        assert h[s].sleeve == sl, (s, h[s].sleeve, sl)


def test_tax_aware_plan():
    hs, cfg = _classified()
    plan = rb.build_plan(hs, cfg, None, "tax-aware", 0)
    sells = {t.symbol: t for t in plan["sells"]}
    assert "INTC" in sells and sells["INTC"].est_gain < 0         # loss harvested
    assert "ZZZF" in sells and sells["ZZZF"].est_gain is None      # in Roth → no tax
    # budget covers leveraged TQQQ ($2k gain) fully, then AAPL's over-cap excess
    assert sells["TQQQ"].amount == 5000
    net = sum(t.est_gain for t in plan["sells"] if t.est_gain is not None)
    assert net <= 30000 + 1

    # tiny budget: gain stays within budget + harvested losses, remainder scheduled
    cfg["rules"]["annual_gain_budget"] = 0
    plan = rb.build_plan(hs, cfg, None, "tax-aware", 0)
    gains = [t.est_gain for t in plan["sells"] if t.est_gain is not None]
    harvested = -sum(g for g in gains if g < 0)
    assert sum(g for g in gains if g > 0) <= 0 + harvested + 1
    assert any(h.symbol == "AAPL" for h, *_ in plan["trim_schedule"])
    # buys never exceed available money
    spent = sum(t.amount for t in plan["buys"])
    assert spent <= plan["deployable"] + 1


def test_full_mode_hits_targets():
    hs, cfg = _classified()
    plan = rb.build_plan(hs, cfg, None, "full", 0)
    for sl in rb.TARGET_SLEEVES:
        got = plan["projected"][sl] / plan["total"]
        want = plan["target"][sl] / plan["total"]
        assert abs(got - want) < 0.01, (sl, got, want)
    assert plan["projected"]["unaligned_stock"] < 1


def test_share_classes_combined_for_cap():
    mk = lambda s, v: rb.Holding("A", False, s, "", 1, v, v, v / 2, sleeve="unaligned_stock",
                                 split={"unaligned_stock": 1.0})
    hs = [mk("GOOGL", 8000), mk("GOOG", 4000), mk("XOM", 88000)]
    cfg = rb.yaml.safe_load(rb.DEFAULT_TARGETS.read_text())
    checks = " ".join(rb.rule_checks(hs, cfg, 100000))
    assert "GOOGL (incl. GOOG)** is 12.0%" in checks, checks
    plan = rb.build_plan(hs, cfg, None, "tax-aware", 0)
    want = {h.symbol: w for h, w, *_ in plan["trim_schedule"]}
    trims = {t.symbol: t.amount for t in plan["sells"]}
    assert abs(want.get("GOOGL", trims.get("GOOGL", 0)) - 7000) < 1   # 12k − 5k cap
    assert "GOOG" not in want and "GOOG" not in trims


def test_end_to_end_cli():
    with tempfile.TemporaryDirectory() as d:
        rb.main([str(FX / "etrade_like.csv"), str(FX / "schwab_like.xlsx"),
                 str(FX / "fidelity_like.pdf"), "--add-cash", "5000",
                 "--out-dir", d])
        md = next(Path(d).glob("plan_*.md")).read_text()
        assert "TQQQ" in md and "Reconciled" in md and "❌" not in md


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:
                fails += 1
                print(f"FAIL {name}: {type(e).__name__}: {e}")
    sys.exit(1 if fails else 0)
