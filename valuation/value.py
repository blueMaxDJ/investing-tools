#!/usr/bin/env python3
"""
Story-driven valuation, the way Aswath Damodaran values a company:
a story → a few numbers (growth, margin, reinvestment, risk) → a discounted
cash flow value → a range of values to compare with the price.

    python valuation/value.py new COST          # start a story, pre-filled from Yahoo + Damodaran's data
    #   … edit the story file it prints (the story, then 3 scenarios) …
    python valuation/value.py run COST          # value range per share vs today's price
    python valuation/value.py list              # all your stories: which zone each price is in
    python valuation/value.py industries semi   # Damodaran's industry names

Your stories live outside the repo, readable only by you, in
~/.local/share/investing-tools/valuations (or $VALUATION_HOME). Yahoo Finance
gets the ticker symbol only; Damodaran's site gets plain file downloads.

For education. Not investment advice.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import math
import os
import sys
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import damodaran as dd  # noqa: E402

HOME = Path(os.environ.get("VALUATION_HOME",
                           Path.home() / ".local/share/investing-tools/valuations"))
YEARS = 10
DRIVERS = ("growth", "target_margin", "sales_to_capital")
SHARED = {"years_to_target": 5, "terminal_growth": None, "cost_of_capital": None,
          "terminal_cost_of_capital": None, "terminal_roic": None, "beta": None,
          "tax_rate": None, "failure_prob": 0.0, "failure_proceeds": 0.5}
SCENARIOS = ("pessimistic", "base", "optimistic")


# ── the model ────────────────────────────────────────────────────────────────

def dcf(f: dict, a: dict) -> dict:
    """Ten-year free cash flow to the firm, then a stable-growth terminal value.

    f: facts (revenue, operating_income, tax_rate, debt, cash, minority, shares,
       invested_capital). a: assumptions (growth, target_margin, sales_to_capital,
       years_to_target, cost_of_capital, terminal_cost_of_capital, terminal_growth,
       terminal_roic, tax_rate, failure_prob, failure_proceeds).
    """
    g_hi, g_t = a["growth"], a["terminal_growth"]
    r0, r_t = a["cost_of_capital"], a["terminal_cost_of_capital"]
    if r_t <= g_t:
        raise ValueError(f"terminal cost of capital {r_t:.2%} must be above terminal growth {g_t:.2%}")
    m0 = f["operating_income"] / f["revenue"]
    m_target, n_target = a["target_margin"], max(int(a["years_to_target"]), 1)
    t0, t_t = a["tax_rate"], dd.MARGINAL_TAX
    rev, df, pv, rows = f["revenue"], 1.0, 0.0, []
    capital = f.get("invested_capital") or 0.0
    for y in range(1, YEARS + 1):
        g = g_hi if y <= 5 else g_hi - (g_hi - g_t) * (y - 5) / 5        # fade to stable
        prev, rev = rev, rev * (1 + g)
        m = m_target if y >= n_target else m0 + (m_target - m0) * y / n_target
        tax = t0 if y <= 5 else t0 + (t_t - t0) * (y - 5) / 5
        r = r0 if y <= 5 else r0 + (r_t - r0) * (y - 5) / 5
        ebit = rev * m
        nopat = ebit * (1 - tax) if ebit > 0 else ebit
        reinvest = (rev - prev) / a["sales_to_capital"]
        fcff = nopat - reinvest
        df /= 1 + r
        pv += fcff * df
        capital += reinvest
        rows.append({"year": y, "growth": g, "revenue": rev, "margin": m, "ebit": ebit,
                     "tax": tax, "reinvestment": reinvest, "fcff": fcff, "rate": r, "pv": fcff * df})
    roic_t = a["terminal_roic"] if a.get("terminal_roic") else r_t
    rev11 = rev * (1 + g_t)
    nopat11 = rev11 * m_target * (1 - t_t)
    fcff11 = nopat11 * (1 - g_t / roic_t)                # stable growth needs reinvestment = g / ROIC
    tv = fcff11 / (r_t - g_t)
    op = pv + tv * df
    p = a.get("failure_prob") or 0.0
    op = op * (1 - p) + op * a.get("failure_proceeds", 0.5) * p
    equity = op - f["debt"] + f["cash"] - f.get("minority", 0.0) + f.get("non_operating", 0.0)
    last = rows[-1]
    return {"value_per_share": equity / f["shares"], "operating_value": op, "equity": equity,
            "pv_years": pv, "pv_terminal": tv * df, "terminal_share": tv * df / (pv + tv * df),
            "rows": rows, "roic_year10": (last["ebit"] * (1 - last["tax"]) / capital) if capital > 0 else None,
            "revenue_year10": last["revenue"]}


def assumptions(story: dict, scenario: str, f: dict, br: dict) -> dict:
    """Merge shared settings, the scenario and defaults computed from the data."""
    sh = dict(SHARED, **(story.get("shared") or {}))
    a = dict(sh, **story["scenarios"][scenario])
    ind = br["industries"][story["industry"]]
    rf, erp = br["rates"]["riskfree"], br["rates"]["erp"]
    a["cost_of_capital"] = a["cost_of_capital"] or dd.cost_of_capital(ind, rf, erp, a.get("beta"))
    mature = br["industries"].get("Total Market (without financials)") or ind
    a["terminal_cost_of_capital"] = a["terminal_cost_of_capital"] or dd.cost_of_capital(mature, rf, erp)
    g_t = a["terminal_growth"] if a["terminal_growth"] is not None else rf
    a["terminal_growth"] = min(g_t, rf)                   # nothing outgrows the economy forever
    a["tax_rate"] = a["tax_rate"] if a["tax_rate"] is not None else f["tax_rate"]
    return a


def warnings(story: dict, f: dict, br: dict, results: dict) -> list[str]:
    """Is the story plausible? Compare its numbers with the industry and with itself."""
    ind_name = story["industry"]
    ind = br["industries"][ind_name]
    m_now = f["operating_income"] / f["revenue"]
    s2c_now = f["revenue"] / f["invested_capital"] if f.get("invested_capital") else 0.0
    out = []
    for sc in SCENARIOS:
        a, res = results[sc]["a"], results[sc]["res"]
        tag = f"{sc}: "
        im = ind.get("margin")
        if im is not None and a["target_margin"] > max(2 * im, im + 0.15) and a["target_margin"] > m_now + 0.02:
            out.append(tag + f"target margin {a['target_margin']:.0%} is above today's ({m_now:.0%}) and far above "
                       f"the {ind_name} average ({im:.0%}). What lets it get there and stay there?")
        ic = ind.get("sales_to_capital")
        if ic and a["sales_to_capital"] > 2 * ic and a["sales_to_capital"] > 1.2 * s2c_now:
            out.append(tag + f"sales-to-capital {a['sales_to_capital']:.1f} is over twice the industry's "
                       f"({ic:.1f}) and above the company's own ({s2c_now:.1f}): growth this cheap is rare.")
        if a["growth"] > 0.25:
            out.append(tag + f"{a['growth']:.0%} a year for 5 years means revenue "
                       f"{res['revenue_year10'] / f['revenue']:.1f}× today by year 10. Few companies sustain this; "
                       "how big is the market?")
        if res["roic_year10"] is not None and res["roic_year10"] < a["terminal_cost_of_capital"]:
            out.append(tag + f"return on capital in year 10 ({res['roic_year10']:.0%}) is below the cost of "
                       f"capital ({a['terminal_cost_of_capital']:.1%}): this growth destroys value.")
        if res["terminal_share"] > 0.85:
            out.append(tag + f"{res['terminal_share']:.0%} of the value comes after year 10. "
                       "The value rests on the far future.")
    lo, base, hi = (results[s]["res"]["value_per_share"] for s in SCENARIOS)
    if lo > base:
        out.append("the pessimistic scenario is worth more than the base. Check its numbers.")
    if hi < base:
        out.append("the optimistic scenario is worth less than the base. Check its numbers.")
    if not (0.05 <= results["base"]["a"]["cost_of_capital"] <= 0.15):
        out.append(f"cost of capital {results['base']['a']['cost_of_capital']:.1%} is outside the usual 5–15%.")
    return out


def simulate(story, f, br, n: int = 2000, seed: int = 0) -> list[float]:
    """Each driver drawn independently between its pessimistic and optimistic values
    (triangular, peaking at the base case). Returns sorted values per share."""
    import random
    rnd = random.Random(seed)
    base = assumptions(story, "base", f, br)
    lo = assumptions(story, "pessimistic", f, br)
    hi = assumptions(story, "optimistic", f, br)
    out = []
    for _ in range(n):
        a = dict(base)
        for k in DRIVERS:
            x, y, mode = sorted((lo[k], hi[k])) + [base[k]]
            a[k] = rnd.triangular(x, y, min(max(mode, x), y)) if y > x else base[k]
        out.append(dcf(f, a)["value_per_share"])
    return sorted(out)


def implied_growth(story, f, br, lo: float = -0.3, hi: float = 1.0) -> dict:
    """What the price assumes: the 5-year revenue growth that makes the base case worth
    exactly today's price (base margin and reinvestment unchanged).

    status: "match" (growth = g), "above" (worth more than the price at every growth rate
    tried), "below" (no growth rate tried is enough). destroys: True when each new dollar of
    capital earns less than it costs, so more growth LOWERS the value."""
    a = assumptions(story, "base", f, br)

    def gap(g):
        return dcf(f, dict(a, growth=g))["value_per_share"] - f["price"]
    m_after_tax = a["target_margin"] * (1 - dd.MARGINAL_TAX)
    destroys = m_after_tax * a["sales_to_capital"] < a["cost_of_capital"]
    f_lo, f_hi = gap(lo), gap(hi)
    if f_lo > 0 and f_hi > 0:
        return {"status": "above", "g": None, "destroys": destroys, "lo": lo, "hi": hi}
    if f_lo < 0 and f_hi < 0:
        return {"status": "below", "g": None, "destroys": destroys, "lo": lo, "hi": hi}
    for _ in range(60):                       # bisect, whichever way the value moves
        mid = (lo + hi) / 2
        if (gap(mid) < 0) == (f_lo < 0):
            lo = mid
        else:
            hi = mid
    return {"status": "match", "g": (lo + hi) / 2, "destroys": destroys}


def implied_text(ig: dict, b: dict) -> str:
    head = f"**What the price assumes:** with the base margin ({b['target_margin']:.1%}) and reinvestment, "
    why = ("each new dollar invested earns less than it costs here, so faster growth *lowers* the value")
    if ig["status"] == "match" and not ig["destroys"]:
        return head + (f"revenue would have to grow **{ig['g']:.1%} a year** for 5 years "
                       f"(your base case: {b['growth']:.1%}).")
    if ig["status"] == "match":
        return head + (f"{why}; the price holds only if growth stays **below {ig['g']:.1%} a year** "
                       f"(your base case: {b['growth']:.1%}).")
    rng = f"{ig['lo']:.0%} to {ig['hi']:.0%} a year"
    if ig["status"] == "above":
        return head + f"the company is worth more than the price at any growth from {rng}."
    return head + f"no growth from {rng} justifies the price" + (f" ({why})." if ig["destroys"] else ".")


def zone(price: float, lo: float, base: float, hi: float) -> tuple[str, str]:
    if price < lo:
        return "below", "Price is below even the pessimistic value: the buy zone, if you trust the story."
    if price > hi:
        return "above", "Price is above even the optimistic value: don't buy; consider trimming."
    where = "below" if price < base else "above"
    return "inside", f"Price is inside the range, {where} the base case: hold."


# ── data ─────────────────────────────────────────────────────────────────────

def facts(ticker: str) -> dict:
    """Last-12-month revenue and operating income, tax rate, debt, cash, shares, price."""
    import yfinance as yf
    t = yf.Ticker(ticker.replace(".", "-"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        info = t.info or {}
        q, a = t.quarterly_income_stmt, t.income_stmt
        bs = t.quarterly_balance_sheet
    if info.get("financialCurrency") not in (None, "USD"):
        raise SystemExit(f"{ticker} reports in {info['financialCurrency']}; only US-dollar statements "
                         "are supported for now.")

    def ttm(row):
        if q is not None and row in q.index and q.loc[row].iloc[:4].notna().all():
            return float(q.loc[row].iloc[:4].sum()), "last 4 quarters"
        if a is not None and row in a.index and a.loc[row].notna().any():
            return float(a.loc[row].dropna().iloc[0]), "last fiscal year"
        return None, None

    def latest(row, default=0.0):
        if bs is not None and row in bs.index and bs.loc[row].notna().any():
            return float(bs.loc[row].dropna().iloc[0])
        return default

    rev, src = ttm("Total Revenue")
    ebit, _ = ttm("Operating Income")
    if not rev or ebit is None:
        raise SystemExit(f"Yahoo has no revenue / operating income for {ticker}. (Banks and insurers "
                         "don't report one, and this model doesn't fit them.)")
    tax_p, _ = ttm("Tax Provision")
    pre, _ = ttm("Pretax Income")
    tax = tax_p / pre if tax_p is not None and pre and pre > 0 else 0.21
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    shares, mcap = info.get("sharesOutstanding"), info.get("marketCap")
    if price and mcap and (not shares or abs(shares * price / mcap - 1) > 0.05):
        shares = mcap / price                         # several share classes (e.g. Class A + Class C)
    debt = latest("Long Term Debt") + latest("Current Debt")
    if not debt:
        debt = latest("Total Debt") - latest("Capital Lease Obligations")
    return {"ticker": ticker.upper(), "name": info.get("shortName") or ticker.upper(),
            "price": float(price), "shares": float(shares), "revenue": rev,
            "operating_income": ebit, "tax_rate": min(max(tax, 0.0), 0.35),
            "debt": max(debt, 0.0), "cash": latest("Cash Cash Equivalents And Short Term Investments"),
            "minority": latest("Minority Interest"), "invested_capital": _net_capital(latest),
            "revenue_3y_growth": _cagr(a), "period": src, "yahoo_industry": info.get("industry")}


def _net_capital(latest) -> float | None:
    """Debt + equity − cash (Damodaran's invested capital). Yahoo's figure keeps the cash in."""
    ic = latest("Invested Capital", None)
    if ic is None:
        return None
    net = ic - latest("Cash Cash Equivalents And Short Term Investments")
    return net if net > 0 else None


def _cagr(a) -> float | None:
    try:
        r = a.loc["Total Revenue"].dropna()
        if len(r) >= 4 and r.iloc[3] > 0:
            return float((r.iloc[0] / r.iloc[3]) ** (1 / 3) - 1)
    except Exception:                                     # noqa: BLE001
        pass
    return None


# ── stories ──────────────────────────────────────────────────────────────────

def story_path(ticker_or_path: str) -> Path:
    p = Path(ticker_or_path)
    return p if p.suffix in (".yaml", ".yml") else HOME / f"{dd.norm_ticker(ticker_or_path)}.yaml"


def starter(f: dict, industry: str | None, br: dict) -> str:
    """A story file with sensible starting numbers, for you to replace with your story."""
    ind = br["industries"].get(industry or "", {})
    m0 = f["operating_income"] / f["revenue"]
    g = f.get("revenue_3y_growth")
    g = min(max(g if g is not None else 0.05, 0.0), 0.30)
    s2c = f["revenue"] / f["invested_capital"] if f.get("invested_capital") else ind.get("sales_to_capital") or 1.5
    s2c = round(min(max(s2c, 0.3), 8.0), 2)
    im = ind.get("margin")

    def r(x, k=3):
        return round(float(x), k)
    step = min(0.03, 0.25 * abs(m0))                     # ±3 points, less for thin margins
    pess_m = (m0 + im) / 2 if im is not None and m0 > im + step else m0 - step
    sc = {"pessimistic": {"growth": r(g * 0.5), "target_margin": r(pess_m), "sales_to_capital": r(s2c * 0.75, 2)},
          "base": {"growth": r(g), "target_margin": r(m0), "sales_to_capital": s2c},
          "optimistic": {"growth": r(g * 1.5 + 0.01), "target_margin": r(m0 + step), "sales_to_capital": r(s2c * 1.25, 2)}}
    ind_line = (f"industry: {industry}" if industry else
                "industry: null    # REQUIRED: pick one from `value.py industries <word>`")
    ind_note = (f"#   {industry}: operating margin {im:.1%}, sales-to-capital "
                f"{ind.get('sales_to_capital', 0):.2f} (Damodaran, US average)" if industry and im is not None else "#")
    return f"""\
# Valuation story for {f['name']} ({f['ticker']}). Private: this file stays on your computer.
# Run:  python valuation/value.py run {f['ticker']}
ticker: {f['ticker']}
updated: {date.today().isoformat()}
{ind_line}

# 1. The story, in a few sentences: what it sells, to whom, how big that can get, why it wins.
#    Then ask: is it possible? plausible (has anything like it happened)? probable?
story: |
  REPLACE ME. Example: "{f['name']} keeps growing as … Margins stay near … because …"

# 2. What would break the story? Re-value when one of these happens (and after each earnings report).
breaks_if:
  - REPLACE ME

# 3. The story as numbers. Starting values come from the last 12 months:
#    revenue ${f['revenue'] / 1e9:,.1f}B, operating margin {m0:.1%}, 3-year revenue growth
#    {('%.1f%%' % (100 * f['revenue_3y_growth'])) if f.get('revenue_3y_growth') is not None else 'n/a'}, sales-to-capital {s2c:.2f}.
{ind_note}
#
#   growth            revenue growth per year, years 1-5 (then it fades to the economy's rate)
#   target_margin     pre-tax operating margin once the business is where the story takes it
#   sales_to_capital  $ of new revenue per $1 reinvested (higher = cheaper growth)
scenarios:
  pessimistic: {yaml.safe_dump(sc['pessimistic'], default_flow_style=True).strip()}
  base:        {yaml.safe_dump(sc['base'], default_flow_style=True).strip()}
  optimistic:  {yaml.safe_dump(sc['optimistic'], default_flow_style=True).strip()}

# 4. Settings shared by all scenarios. null = computed from today's data (recommended).
shared:
  years_to_target: 5          # years until the margin reaches target_margin
  cost_of_capital: null       # industry beta and debt mix at this month's rates
  beta: null                  # override the industry beta (Damodaran prefers the industry's)
  terminal_growth: null       # after year 10; default and maximum = the 10-year Treasury rate
  terminal_roic: null         # return on new capital after year 10; null = cost of capital (no edge)
  tax_rate: null              # effective rate now; moves to 25% by year 10
  failure_prob: 0.0           # chance the company fails (young or indebted companies)
  failure_proceeds: 0.5       # what's left if it fails, as a share of its value
"""


def load(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"No story at {path}. Start one:  python valuation/value.py new <TICKER>")
    s = yaml.safe_load(path.read_text())
    if not s.get("industry"):
        raise SystemExit(f"Set `industry:` in {path} (list them: python valuation/value.py industries)")
    return s


def check_industry(name: str, br: dict):
    if name not in br["industries"]:
        close = [n for n in br["industries"] if name.split()[0].lower() in n.lower()][:5]
        raise SystemExit(f"Unknown industry '{name}'." + (f" Did you mean: {', '.join(close)}?" if close else ""))
    if dd.FINANCIALS.match(name):
        raise SystemExit(f"{name}: this model doesn't fit banks, insurers or brokers (debt is their raw "
                         "material). Damodaran values them on equity: dividends / excess returns.")


# ── commands ─────────────────────────────────────────────────────────────────

def _private_dir():
    HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(HOME, 0o700)


def cmd_new(ticker: str, force: bool = False, br: dict | None = None, f: dict | None = None) -> Path:
    _private_dir()
    path = story_path(ticker)
    if path.exists() and not force:
        raise SystemExit(f"{path} exists. Edit it, or use --force to start over.")
    br = br or dd.base_rates()
    tickers = br.get("tickers") or dd.ticker_industries()
    industry = tickers.get(dd.norm_ticker(ticker))
    if industry:
        check_industry(industry, br)                     # refuse banks before fetching anything
    f = f or facts(ticker)
    path.write_text(starter(f, industry, br))
    os.chmod(path, 0o600)
    print(f"Started {path}\n  industry: {industry or 'not found: set it in the file'}\n"
          f"Now write the story and the three scenarios, then:  python valuation/value.py run {f['ticker']}")
    return path


def _m(x: float) -> str:
    return f"${x / 1e9:,.1f}B" if abs(x) >= 1e9 else f"${x / 1e6:,.0f}M"


def is_draft(story: dict) -> bool:
    """Still the starter file: the story or its break points haven't been written."""
    text = str(story.get("story") or "") + " ".join(map(str, story.get("breaks_if") or []))
    return "REPLACE ME" in text or not str(story.get("story") or "").strip()


def value(story: dict, f: dict, br: dict, sims: int = 2000) -> dict:
    check_industry(story["industry"], br)
    results = {}
    for sc in SCENARIOS:
        a = assumptions(story, sc, f, br)
        results[sc] = {"a": a, "res": dcf(f, a)}
    vals = [results[s]["res"]["value_per_share"] for s in SCENARIOS]
    z, verdict = zone(f["price"], *vals)
    if is_draft(story):
        z, verdict = "draft", ("Starter numbers: write your story and set the scenarios first. "
                               "No buy / hold / trim verdict until then.")
    dist = simulate(story, f, br, sims) if sims else []
    return {"results": results, "zone": z, "verdict": verdict, "dist": dist,
            "implied_growth": implied_growth(story, f, br),
            "warnings": warnings(story, f, br, results)}


def report(story: dict, f: dict, br: dict, v: dict) -> str:
    R, rt = v["results"], br["rates"]
    ind = br["industries"][story["industry"]]
    L = [f"# {f['name']} ({f['ticker']}) — value vs price, {date.today().isoformat()}", "",
         f"**Price ${f['price']:,.2f}** · {v['verdict']}", ""]
    L += ["| | Pessimistic | Base | Optimistic |", "|---|---:|---:|---:|",
          "| **Value per share** | " + " | ".join(f"**${R[s]['res']['value_per_share']:,.2f}**" for s in SCENARIOS) + " |",
          "| vs price | " + " | ".join(f"{R[s]['res']['value_per_share'] / f['price'] - 1:+.0%}" for s in SCENARIOS) + " |",
          "| Revenue growth, years 1-5 | " + " | ".join(f"{R[s]['a']['growth']:.1%}" for s in SCENARIOS) + " |",
          "| Target operating margin | " + " | ".join(f"{R[s]['a']['target_margin']:.1%}" for s in SCENARIOS) + " |",
          "| Sales-to-capital | " + " | ".join(f"{R[s]['a']['sales_to_capital']:.2f}" for s in SCENARIOS) + " |",
          "| Revenue in year 10 | " + " | ".join(_m(R[s]['res']['revenue_year10']) for s in SCENARIOS) + " |",
          "| Return on capital, year 10 | " + " | ".join(
              f"{R[s]['res']['roic_year10']:.0%}" if R[s]['res']['roic_year10'] is not None else "n/a"
              for s in SCENARIOS) + " |",
          "| Value from after year 10 | " + " | ".join(f"{R[s]['res']['terminal_share']:.0%}" for s in SCENARIOS) + " |", ""]
    L += [implied_text(v["implied_growth"], R["base"]["a"]), ""]
    if v["dist"]:
        d = v["dist"]

        def pct(p):
            return d[min(int(p * len(d)), len(d) - 1)]
        above = sum(x > f["price"] for x in d) / len(d)
        L += [f"**Range when the drivers vary together** ({len(d):,} draws between pessimistic and optimistic): "
              f"10% ${pct(0.1):,.2f} · median ${pct(0.5):,.2f} · 90% ${pct(0.9):,.2f}. "
              f"The value is above today's price in **{above:.0%}** of them.", ""]
    if v["warnings"]:
        L += ["## Plausibility checks", ""] + [f"- ⚠️ {w}" for w in v["warnings"]] + [""]
    b = R["base"]["a"]
    L += ["## Inputs", "",
          f"- Last 12 months ({f['period']}): revenue {_m(f['revenue'])}, operating income "
          f"{_m(f['operating_income'])} ({f['operating_income'] / f['revenue']:.1%} margin), tax rate {f['tax_rate']:.0%}",
          f"- Debt {_m(f['debt'])} (leases excluded), cash {_m(f['cash'])}, minority interests "
          f"{_m(f.get('minority', 0))}, shares {f['shares'] / 1e6:,.0f}M",
          f"- Industry: {story['industry']} (Damodaran, US): operating margin {ind['margin']:.1%}, "
          f"sales-to-capital {ind['sales_to_capital']:.2f}, beta {ind['beta']:.2f}",
          f"- Cost of capital {b['cost_of_capital']:.2%} → {b['terminal_cost_of_capital']:.2%} after year 10; "
          f"growth after year 10 {b['terminal_growth']:.2%}",
          f"- Return on new capital after year 10: {(b['terminal_roic'] or b['terminal_cost_of_capital']):.1%}"
          + (" (= the cost of capital: no lasting edge; growth then adds no value. Raise `terminal_roic` "
             "only for a moat that lasts forever)" if not b["terminal_roic"] else ""),
          f"- Rates ({rt['as_of']}): 10-year Treasury {rt['riskfree']:.2%}, equity risk premium {rt['erp']:.2%} "
          f"({rt['source']})", "",
          "## The story", "", (story.get("story") or "").strip(), ""]
    if story.get("breaks_if"):
        L += ["**Re-value if:**", ""] + [f"- {x}" for x in story["breaks_if"]] + [""]
    L += ["_Not included: employee stock options, operating leases (treated consistently on both sides), "
          "loss carry-forwards. For education; not investment advice._"]
    return "\n".join(L)


def cmd_run(target: str, sims: int = 2000, br=None, f=None) -> dict:
    path = story_path(target)
    story = load(path)
    br = br or dd.base_rates()
    f = f or facts(story["ticker"])
    v = value(story, f, br, sims)
    text = report(story, f, br, v)
    print(text)
    out = HOME / "reports" / f"{story['ticker']}-{date.today().isoformat()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    os.chmod(out, 0o600)
    print(f"\nSaved → {out}")
    return v


def cmd_list(br=None, fetch=facts):
    stories = sorted(HOME.glob("*.yaml"))
    if not stories:
        print(f"No stories yet in {HOME}. Start one:  python valuation/value.py new <TICKER>")
        return []
    br = br or dd.base_rates()
    rows = []
    for p in stories:
        s = yaml.safe_load(p.read_text())
        try:
            f = fetch(s["ticker"])
            v = value(s, f, br, sims=0)
            vals = [v["results"][x]["res"]["value_per_share"] for x in SCENARIOS]
            age = (date.today() - date.fromisoformat(str(s.get("updated")))).days if s.get("updated") else None
            rows.append((s["ticker"], f["price"], *vals, v["zone"], age))
        except (SystemExit, Exception) as e:                    # noqa: BLE001
            rows.append((s.get("ticker", p.stem), None, None, None, None, f"error: {e}", None))
    print(f"{'Ticker':8} {'Price':>10} {'Pessim.':>10} {'Base':>10} {'Optim.':>10}  Zone     Story age")
    for t, pr, lo, b, hi, z, age in rows:
        fmt = lambda x: f"{x:10,.2f}" if x is not None else " " * 10          # noqa: E731
        stale = "  ← re-check" if age is not None and age > 100 else ""
        print(f"{t:8} {fmt(pr)} {fmt(lo)} {fmt(b)} {fmt(hi)}  {z:8} {f'{age}d' if age is not None else ''}{stale}")
    return rows


def cmd_industries(word: str | None = None):
    for name, i in sorted(dd.industries().items()):
        if word and word.lower() not in name.lower():
            continue
        flag = "  (not supported: financial)" if dd.FINANCIALS.match(name) else ""
        print(f"{name:45} margin {i['margin'] or 0:6.1%}  sales/capital {i['sales_to_capital'] or 0:5.2f}"
              f"  beta {i['beta'] or 0:4.2f}{flag}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="start a story for a ticker")
    n.add_argument("ticker")
    n.add_argument("--force", action="store_true", help="overwrite an existing story")
    r = sub.add_parser("run", help="value a story (ticker or path to a .yaml)")
    r.add_argument("target")
    r.add_argument("--sims", type=int, default=2000, help="random draws for the range (0 = off)")
    sub.add_parser("list", help="all stories vs today's prices")
    i = sub.add_parser("industries", help="Damodaran's industry names")
    i.add_argument("word", nargs="?")
    args = ap.parse_args(argv)
    if args.cmd == "new":
        cmd_new(args.ticker, args.force)
    elif args.cmd == "run":
        cmd_run(args.target, args.sims)
    elif args.cmd == "list":
        cmd_list()
    else:
        cmd_industries(args.word)


if __name__ == "__main__":
    main()
