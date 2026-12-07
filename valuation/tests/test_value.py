#!/usr/bin/env python3
"""Offline tests for the story-driven valuation (no Yahoo, no downloads).

    python valuation/tests/test_value.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["VALUATION_HOME"] = tempfile.mkdtemp()       # never touch real stories
os.environ["VALUATION_OFFLINE"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import damodaran as dd  # noqa: E402
import value  # noqa: E402

BR = {"rates": {"riskfree": 0.045, "erp": 0.05, "as_of": "2026-12-01", "source": "test"},
      "industries": {
          "Retail (General)": {"firms": 20, "margin": 0.07, "sales_to_capital": 3.5, "beta": 0.8,
                               "equity_weight": 0.9, "debt_spread": 0.01},
          "Total Market (without financials)": {"firms": 4800, "margin": 0.13, "sales_to_capital": 1.4,
                                                "beta": 1.0, "equity_weight": 0.85, "debt_spread": 0.013},
          "Bank (Money Center)": {"firms": 15, "margin": 0.0, "sales_to_capital": 0.2, "beta": 0.8,
                                  "equity_weight": 0.4, "debt_spread": 0.008}},
      "tickers": {"SHOP1": "Retail (General)", "BNK": "Bank (Money Center)"}}
FACTS = {"ticker": "SHOP1", "name": "Shop One", "price": 50.0, "shares": 1e9, "revenue": 100e9,
         "operating_income": 5e9, "tax_rate": 0.21, "debt": 10e9, "cash": 5e9, "minority": 0.0,
         "invested_capital": 25e9, "revenue_3y_growth": 0.06, "period": "last 4 quarters"}


def test_dcf_equals_growing_perpetuity():
    """Constant growth, margin, tax, rate and reinvestment: 10 years + terminal value
    must equal FCFF1 / (r - g) exactly."""
    g, r, m, t, s2c = 0.03, 0.08, 0.10, dd.MARGINAL_TAX, 2.0
    f = dict(FACTS, operating_income=FACTS["revenue"] * m, debt=0.0, cash=0.0)
    a = {"growth": g, "terminal_growth": g, "target_margin": m, "years_to_target": 1,
         "sales_to_capital": s2c, "cost_of_capital": r, "terminal_cost_of_capital": r,
         "tax_rate": t, "terminal_roic": s2c * (1 + g) * m * (1 - t), "failure_prob": 0.0}
    res = value.dcf(f, a)
    fcff1 = f["revenue"] * (1 + g) * m * (1 - t) - g * f["revenue"] / s2c
    assert abs(res["operating_value"] / (fcff1 / (r - g)) - 1) < 1e-9, res["operating_value"]


def test_terminal_rules():
    s = yaml_story()
    s["shared"] = {"terminal_growth": 0.09}
    a = value.assumptions(s, "base", FACTS, BR)
    assert a["terminal_growth"] == BR["rates"]["riskfree"]       # capped at the risk-free rate
    bad = dict(a, terminal_cost_of_capital=0.03)
    try:
        value.dcf(FACTS, bad)
        raise AssertionError("allowed cost of capital below growth")
    except ValueError:
        pass
    # failure: a 100% chance of failing with nothing left is worth zero operations
    res = value.dcf(dict(FACTS, debt=0, cash=0), dict(a, failure_prob=1.0, failure_proceeds=0.0))
    assert abs(res["operating_value"]) < 1e-6


def test_cost_of_capital_uses_todays_rates():
    ind = BR["industries"]["Retail (General)"]
    k = dd.cost_of_capital(ind, 0.045, 0.05)
    assert abs(k - (0.9 * (0.045 + 0.8 * 0.05) + 0.1 * (0.055 * 0.75))) < 1e-12
    assert dd.cost_of_capital(ind, 0.045, 0.05, beta=1.5) > k


def yaml_story():
    import yaml
    path = value.cmd_new("SHOP1", force=True, br=BR, f=FACTS)
    return yaml.safe_load(path.read_text())


def test_new_story_and_run():
    s = yaml_story()
    assert s["industry"] == "Retail (General)" and s["ticker"] == "SHOP1"
    sc = s["scenarios"]
    assert sc["pessimistic"]["growth"] < sc["base"]["growth"] < sc["optimistic"]["growth"]
    assert sc["base"]["target_margin"] == 0.05                          # today's margin
    assert sc["base"]["sales_to_capital"] == round(100 / (25), 2)       # the company's own
    path = value.story_path("SHOP1")
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    v = value.cmd_run("SHOP1", sims=300, br=BR, f=FACTS)
    vals = [v["results"][x]["res"]["value_per_share"] for x in value.SCENARIOS]
    assert vals[0] < vals[1] < vals[2]
    assert v["dist"] == sorted(v["dist"]) and vals[0] <= v["dist"][len(v["dist"]) // 2] <= vals[2]
    assert v["zone"] == "draft" and "No buy" in v["verdict"]             # starter file: no verdict
    ig = v["implied_growth"]                                            # price = value at that growth
    assert ig["status"] == "match" and not ig["destroys"]
    a = value.assumptions(value.load(path), "base", FACTS, BR)
    assert abs(value.dcf(FACTS, dict(a, growth=ig["g"]))["value_per_share"] - FACTS["price"]) < 0.01
    rep = sorted((value.HOME / "reports").glob("SHOP1-*.md"))
    assert rep and "Value per share" in rep[-1].read_text()
    try:
        value.cmd_new("SHOP1", br=BR, f=FACTS)
        raise AssertionError("overwrote a story without --force")
    except SystemExit:
        pass


def test_written_story_gets_a_verdict_and_growth_can_destroy_value():
    import yaml
    s = yaml_story()
    s["story"], s["breaks_if"] = "Sells things.", ["stops selling things"]
    assert value.value(s, FACTS, BR, sims=0)["zone"] in ("below", "inside", "above")
    # 1% margin, $1 of revenue per $1 invested: each new dollar earns ~0.75% < cost of capital
    s["scenarios"]["base"] = {"growth": 0.05, "target_margin": 0.01, "sales_to_capital": 1.0}
    cheap = dict(FACTS, price=1.0)
    ig = value.implied_growth(s, cheap, BR)
    assert ig["destroys"]
    a = value.assumptions(s, "base", cheap, BR)
    if ig["status"] == "match":
        assert abs(value.dcf(cheap, dict(a, growth=ig["g"]))["value_per_share"] - 1.0) < 0.01
        assert value.dcf(cheap, dict(a, growth=ig["g"] + 0.1))["value_per_share"] < 1.0
    assert "lowers" in value.implied_text(ig, a)
    s["scenarios"]["base"] = {"growth": 0.05, "target_margin": 0.10, "sales_to_capital": 3.0}
    ig2 = value.implied_growth(s, dict(FACTS, price=0.01), BR)          # cheap at any growth
    assert ig2["status"] == "above" and "any growth" in value.implied_text(ig2, a)
    ig3 = value.implied_growth(s, dict(FACTS, price=1e6), BR)           # no growth is enough
    assert ig3["status"] == "below" and "no growth" in value.implied_text(ig3, a)


def test_zones():
    assert value.zone(10, 20, 30, 40)[0] == "below"
    assert value.zone(35, 20, 30, 40)[0] == "inside"
    assert value.zone(50, 20, 30, 40)[0] == "above"


def test_plausibility_warnings():
    s = yaml_story()
    s["scenarios"]["optimistic"] = {"growth": 0.35, "target_margin": 0.30, "sales_to_capital": 12.0}
    s["scenarios"]["pessimistic"] = {"growth": 0.02, "target_margin": 0.005, "sales_to_capital": 3.0}
    w = " | ".join(value.value(s, FACTS, BR, sims=0)["warnings"])
    assert "optimistic: target margin 30%" in w                         # vs 7% industry
    assert "optimistic: sales-to-capital 12.0" in w
    assert "optimistic: 35% a year" in w
    assert "pessimistic: return on capital in year 10" in w             # growth destroying value
    s["scenarios"]["base"] = {"growth": 0.06, "target_margin": 0.05, "sales_to_capital": 4.0}
    assert not [x for x in value.value(s, FACTS, BR, sims=0)["warnings"] if x.startswith("base")]


def test_financials_and_unknown_industry_refused():
    for name in ("Bank (Money Center)", "Insurance (General)", "Brokerage & Investment Banking"):
        try:
            value.check_industry(name, dict(BR, industries=dict(BR["industries"], **{name: {}})))
            raise AssertionError(f"accepted {name}")
        except SystemExit as e:
            assert "banks" in str(e)
    try:
        value.cmd_new("BNK", force=True, br=BR, f=FACTS)
        raise AssertionError("started a bank story")
    except SystemExit:
        pass
    try:
        value.check_industry("Retail (Genral)", BR)
        raise AssertionError("accepted a misspelt industry")
    except SystemExit as e:
        assert "Retail (General)" in str(e)                               # suggests the right one


def test_ticker_normalisation():
    assert dd.norm_ticker("brk-b") == dd.norm_ticker("BRK.B") == dd.norm_ticker("BRK/B")


def test_story_without_industry_asks_for_one():
    s = yaml_story()
    s["industry"] = None
    p = value.HOME / "NOIND.yaml"
    import yaml
    p.write_text(yaml.safe_dump(s))
    try:
        value.load(p)
        raise AssertionError("loaded a story without industry")
    except SystemExit as e:
        assert "industries" in str(e)


def test_example_story_is_valid():
    import yaml
    ex = yaml.safe_load((HERE.parent / "examples" / "COST.yaml").read_text())
    assert ex["industry"] and ex["story"].strip() and "REPLACE ME" not in ex["story"]
    for sc in value.SCENARIOS:
        assert set(value.DRIVERS) <= set(ex["scenarios"][sc])


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:                                   # noqa: BLE001
                fails += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL {name}: {type(e).__name__}: {e}")
    sys.exit(1 if fails else 0)
