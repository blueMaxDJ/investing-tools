"""Portfolio health: whole-portfolio metrics and checks across every account."""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

import rebalance as rb

US = {"United States", None, ""}
ALT_CATEGORIES = ("commodit", "energy limited", "mlp", "managed futures", "trend",
                  "multistrategy", "derivative income", "defined outcome", "digital assets")


def asset_split(p, inf) -> dict[str, float]:
    """Fraction of this position in each asset class (look-through for blended funds)."""
    sl, split = p["sleeve"], p.get("split") or {p["sleeve"]: 1.0}
    if sl == "cash" or p["symbol"] == "CASH":
        return {"Cash": 1.0}
    if sl == "options":
        return {"Options": 1.0}
    out: dict[str, float] = {}
    for s, f in split.items():
        if s == "bonds":
            k = "Bonds"
        elif s == "intl_core":
            k = "International stocks"
        elif s == "trend":
            k = "Alternatives"
        elif s == "cash":
            k = "Cash"
        elif s == "other_fund":
            cat = (inf.get("category") or "").lower()
            k = "Alternatives" if any(c in cat for c in ALT_CATEGORIES) else "Other funds"
        else:          # us_core, momentum, value_quality, unaligned_stock, leveraged
            k = "International stocks" if (inf.get("quoteType") == "EQUITY" and
                                           inf.get("country") not in US) else "US stocks"
        out[k] = out.get(k, 0.0) + f
    return out


def _pct(x, tot):
    return 0.0 if not tot else x / tot * 100


def analyze(snap, positions, unpriced, series: pd.Series, spy: pd.Series | None,
            info: dict, targets: dict, day: str) -> dict:
    total = sum(p["value_now"] for p in positions)
    day_chg = sum(p["day_change"] for p in positions)
    prev_total = total - day_chg

    # ── accounts and account types ──
    accounts = {}
    for p in positions:
        a = accounts.setdefault(p["account"], {
            "name": p["account_name"], "type": p["account_type"],
            "institution": p["institution"], "value": 0.0, "day_change": 0.0,
            "as_of": snap["accounts"][p["account"]]["as_of"],
            "reconciled": snap["accounts"][p["account"]]["reconciled"], "n": 0,
            "id": p.get("account_id", "")})
        a["value"] += p["value_now"]; a["day_change"] += p["day_change"]; a["n"] += 1
    by_type: dict[str, float] = {}
    for a in accounts.values():
        by_type[a["type"]] = by_type.get(a["type"], 0.0) + a["value"]

    # ── asset classes (look-through) ──
    classes: dict[str, float] = {}
    for p in positions:
        for k, f in asset_split(p, info.get(p["symbol"], {})).items():
            classes[k] = classes.get(k, 0.0) + p["value_now"] * f

    # ── holdings combined across accounts (share classes merged) ──
    combined: dict[str, dict] = {}
    for p in positions:
        if p["symbol"] == "CASH":
            continue
        k = rb.company(p["symbol"])
        c = combined.setdefault(k, {"symbol": k, "desc": p["desc"], "value": 0.0,
                                    "day_change": 0.0, "cost": 0.0, "cost_known": True,
                                    "accounts": set(), "is_stock": p["sleeve"] in
                                    ("value_quality", "unaligned_stock"),
                                    "sleeve": p["sleeve"]})
        c["value"] += p["value_now"]; c["day_change"] += p["day_change"]
        c["accounts"].add(p["account_name"])
        if p.get("cost") is None:
            c["cost_known"] = False
        else:
            c["cost"] += p["cost"]
    top = sorted(combined.values(), key=lambda c: -c["value"])
    for c in top:
        c["accounts"] = sorted(c["accounts"])
        c["pct"] = _pct(c["value"], total)
        c["day_pct"] = _pct(c["day_change"], c["value"] - c["day_change"])

    # ── sectors (single stocks) ──
    sectors: dict[str, float] = {}
    for p in positions:
        if p["sleeve"] in ("value_quality", "unaligned_stock"):
            s = info.get(p["symbol"], {}).get("sector") or p.get("sector") or "Unknown"
            sectors[s] = sectors.get(s, 0.0) + p["value_now"]
    stocks_total = sum(sectors.values())

    # ── tax ──
    taxable = [p for p in positions if p["account_type"] == "taxable"
               and p.get("cost") is not None and p["symbol"] != "CASH"]
    unreal = sum(p["value_now"] - p["cost"] for p in taxable)
    harvest = sorted([dict(symbol=p["symbol"], account=p["account_name"],
                           loss=p["value_now"] - p["cost"],
                           pct=_pct(p["value_now"] - p["cost"], p["cost"]))
                      for p in taxable if p["value_now"] - p["cost"] < -500
                      and p["value_now"] < p["cost"] * 0.95], key=lambda x: x["loss"])
    high_yield_taxable = sorted([dict(symbol=p["symbol"], account=p["account_name"],
                                      value=p["value_now"],
                                      yld=info.get(p["symbol"], {}).get("dividendYield") or 0)
                                 for p in positions if p["account_type"] == "taxable"
                                 and (info.get(p["symbol"], {}).get("dividendYield") or 0) >= 4
                                 and p["value_now"] > 0.005 * total],
                                key=lambda x: -x["value"])

    # ── fees and income ──
    fund_val = fee = 0.0
    pricey = []
    income = 0.0
    for p in positions:
        inf = info.get(p["symbol"], {})
        if inf.get("dividendYield"):
            income += p["value_now"] * inf["dividendYield"] / 100
        er = inf.get("netExpenseRatio")
        if inf.get("quoteType") in ("ETF", "MUTUALFUND") and er is not None:
            fund_val += p["value_now"]; fee += p["value_now"] * er / 100
            if er >= 0.5:
                pricey.append(dict(symbol=p["symbol"], er=er, value=p["value_now"],
                                   cost=p["value_now"] * er / 100))
    w_er = fee / fund_val * 100 if fund_val else None

    # ── risk: today's holdings over the last year ──
    risk = {}
    if len(series) > 60:
        r = series.pct_change().dropna()
        risk["vol"] = float(r.std() * math.sqrt(252) * 100)
        dd = series / series.cummax() - 1
        risk["max_dd"] = float(dd.min() * 100)
        risk["ret_1y"] = float((series.iloc[-1] / series.iloc[0] - 1) * 100)
        if spy is not None and len(spy.dropna()) > 60:
            sr = spy.ffill().pct_change().reindex(r.index).dropna()
            rr = r.reindex(sr.index)
            risk["spy_vol"] = float(sr.std() * math.sqrt(252) * 100)
            risk["beta"] = float(np.cov(rr, sr)[0, 1] / sr.var())
            s = spy.ffill().dropna()
            risk["spy_ret_1y"] = float((s.iloc[-1] / s.iloc[0] - 1) * 100)
            risk["spy_max_dd"] = float((s / s.cummax() - 1).min() * 100)
        for label, days in (("1m", 21), ("3m", 63), ("ytd", None)):
            if days:
                base = series.iloc[-days - 1] if len(series) > days else series.iloc[0]
            else:
                ytd = series[series.index >= pd.Timestamp(date.today().year, 1, 1)]
                base = series[series.index < pd.Timestamp(date.today().year, 1, 1)]
                base = base.iloc[-1] if len(base) else (ytd.iloc[0] if len(ytd) else series.iloc[0])
            risk[f"ret_{label}"] = float((series.iloc[-1] / base - 1) * 100)

    # ── strategy drift (rebalancer sleeves) ──
    W = {k: float(v) for k, v in targets["weights"].items() if k in rb.TARGET_SLEEVES}
    wsum = sum(W.values()) or 1
    sleeves = {}
    for p in positions:
        for s, f in (p.get("split") or {p["sleeve"]: 1.0}).items():
            sleeves[s] = sleeves.get(s, 0.0) + p["value_now"] * f
    drift = [dict(sleeve=s, label=rb.SLEEVE_LABEL[s], pct=_pct(sleeves.get(s, 0), total),
                  target=W.get(s, 0) / wsum * 100)
             for s in rb.TARGET_SLEEVES + rb.NON_TARGET_SLEEVES
             if sleeves.get(s, 0) or W.get(s)]

    # ── checks ──
    R = targets["rules"]
    checks = []

    def add(area, status, title, detail=""):
        checks.append(dict(area=area, status=status, title=title, detail=detail))

    # Index and other funds are already spread over many companies, so the
    # concentration checks look at single stocks only.
    stocks = [c for c in top if c["is_stock"]]
    biggest = stocks[0] if stocks else None
    if biggest and biggest["pct"] > 10:
        add("Concentration", "alert", f"{biggest['symbol']} is {biggest['pct']:.1f}% of everything",
            "One company above 10% means a single bad year for it hurts the whole portfolio.")
    over = [c for c in stocks if c["pct"] > R["single_stock_cap_pct"]]
    if over:
        add("Concentration", "warn" if not biggest or biggest["pct"] <= 10 else "alert",
            f"{len(over)} stock(s) above the {R['single_stock_cap_pct']}% cap",
            ", ".join(f"{c['symbol']} {c['pct']:.1f}%" for c in over))
    top5 = sum(c["pct"] for c in stocks[:5])
    if top5 > 50:
        add("Concentration", "warn", f"Top 5 stocks are {top5:.0f}% of the portfolio",
            ", ".join(c["symbol"] for c in stocks[:5]))
    if not over and (not biggest or biggest["pct"] <= 10) and top5 <= 50:
        add("Concentration", "ok", "No single position dominates")

    big_sec = sorted(((s, _pct(v, total)) for s, v in sectors.items() if s != "Unknown"),
                     key=lambda x: -x[1])
    if big_sec and big_sec[0][1] > 25:
        add("Concentration", "alert" if big_sec[0][1] > 40 else "warn",
            f"{big_sec[0][0]} stocks are {big_sec[0][1]:.0f}% of the portfolio",
            "Counted from single stocks only; index funds add more of the same.")

    stock_val = classes.get("US stocks", 0) + classes.get("International stocks", 0)
    intl = _pct(classes.get("International stocks", 0), stock_val)
    want_intl = W.get("intl_core", 0) / max(W.get("intl_core", 0) + W.get("us_core", 0), 1) * 100
    add("Diversification", "ok" if intl >= want_intl * 0.6 else "warn",
        f"International is {intl:.0f}% of your stocks (target ≈{want_intl:.0f}%)")
    defensive = _pct(classes.get("Bonds", 0) + classes.get("Cash", 0), total)
    want_def = W.get("bonds", 0) / wsum * 100
    add("Diversification", "ok" if defensive >= want_def * 0.5 else "warn",
        f"Bonds + cash are {defensive:.0f}% (target bonds ≈{want_def:.0f}%)",
        "" if defensive >= want_def * 0.5 else "Little cushion if stocks fall.")
    lev = [c for c in top if c["sleeve"] == "leveraged"]
    if lev:
        lv = sum(c["pct"] for c in lev)
        add("Risk", "alert" if lv > 5 else "warn",
            f"Leveraged ETFs are {lv:.1f}% ({', '.join(c['symbol'] for c in lev)})",
            "Daily-reset leverage loses value in choppy markets (volatility drag).")
    cash = _pct(classes.get("Cash", 0), total)
    if cash > 10:
        add("Diversification", "warn", f"Cash is {cash:.1f}% of the portfolio", "Idle cash drags returns.")
    if risk.get("vol") and risk.get("spy_vol"):
        ratio = risk["vol"] / risk["spy_vol"]
        add("Risk", "warn" if ratio > 1.25 else "ok",
            f"Volatility {risk['vol']:.0f}%/yr vs S&P 500 {risk['spy_vol']:.0f}% (beta {risk['beta']:.2f})",
            f"Worst drop over the past year: {risk['max_dd']:.0f}% "
            f"(S&P 500 {risk.get('spy_max_dd', 0):.0f}%)")
    if w_er is not None:
        add("Costs", "warn" if w_er > 0.4 else "ok",
            f"Fund fees average {w_er:.2f}%/yr (≈${fee:,.0f} a year)",
            ("Above 0.5%: " + ", ".join(f"{x['symbol']} {x['er']:.2f}%" for x in pricey))
            if pricey else "")
    if harvest:
        add("Tax", "tip", f"{len(harvest)} taxable position(s) could harvest "
            f"${-sum(h['loss'] for h in harvest):,.0f} of losses",
            ", ".join(f"{h['symbol']} {h['loss']:,.0f}" for h in harvest[:6]) +
            ". Watch the 30-day wash-sale rule.")
    if high_yield_taxable:
        add("Tax", "tip", "High-yield funds in a taxable account",
            ", ".join(f"{h['symbol']} ({h['yld']:.1f}% yield)" for h in high_yield_taxable[:5]) +
            ". Their payouts are taxed every year; they fit better in an IRA/401k/Roth.")
    old = [a for a in accounts.values()
           if (date.fromisoformat(day) - date.fromisoformat(a["as_of"])).days > 35]
    if old:
        add("Data", "warn", f"{len(old)} account(s) synced from statements over 35 days old",
            "Prices update daily, but share counts come from the statements. "
            "Re-sync after you trade or deposit: " + ", ".join(a["name"] for a in old))
    if any(a["reconciled"] is False for a in accounts.values()):
        add("Data", "alert", "A statement didn't add up to its own total",
            ", ".join(a["name"] for a in accounts.values() if a["reconciled"] is False))
    splits = [p for p in positions if p.get("note", "").startswith(tuple("0123456789"))]
    if splits:
        add("Data", "tip", f"Adjusted for {len(splits)} stock split(s) since your statements",
            "; ".join(f"{p['symbol']}: {p['note']}" for p in splits))
    mism = [p for p in positions if p.get("mismatch") is not None]
    if mism:
        add("Data", "alert", f"{len(mism)} holding(s) don't match the statement's price",
            ", ".join(f"{p['symbol']} ({p['mismatch']:+.0%})" for p in mism) +
            ". Wrong ticker, or a corporate action? Check before relying on these values.")
    if unpriced:
        add("Data", "warn", f"{len(unpriced)} holding(s) not priced daily",
            ", ".join(p["symbol"] for p in unpriced[:8]) +
            ". They stay at the statement value. Add a `proxies` entry in config.yaml.")
    drifted = [d for d in drift if d["sleeve"] in rb.TARGET_SLEEVES
               and abs(d["pct"] - d["target"]) > R["drift_band_pp"]]
    if drifted:
        add("Strategy", "warn", f"{len(drifted)} of {len(rb.TARGET_SLEEVES)} strategy sleeves "
            f"are outside the ±{R['drift_band_pp']}-point band",
            "See Recommendations for a tax-aware plan.")

    penalty = {"alert": 12, "warn": 5}
    score = max(0, 100 - sum(penalty.get(c["status"], 0) for c in checks))
    order = {"alert": 0, "warn": 1, "tip": 2, "ok": 3}
    checks.sort(key=lambda c: order[c["status"]])

    movers = sorted((c for c in top if c["value"] > 0.002 * total),
                    key=lambda c: -abs(c["day_pct"]))[:5]
    return {
        "day": day, "synced_at": snap["synced_at"], "total": total,
        "day_change": day_chg, "day_pct": _pct(day_chg, prev_total),
        "accounts": sorted(accounts.values(), key=lambda a: -a["value"]),
        "by_type": {t: dict(value=v, pct=_pct(v, total)) for t, v in by_type.items()},
        "classes": {k: dict(value=v, pct=_pct(v, total))
                    for k, v in sorted(classes.items(), key=lambda kv: -kv[1])},
        "top": top[:25], "n_holdings": len(combined),
        "sectors": [dict(sector=s, value=v, pct=_pct(v, total), pct_stocks=_pct(v, stocks_total))
                    for s, v in sorted(sectors.items(), key=lambda kv: -kv[1])],
        "tax": dict(unrealized=unreal, harvest=harvest, high_yield_taxable=high_yield_taxable),
        "fees": dict(weighted_er=w_er, annual=fee, pricey=pricey), "income": income,
        "risk": risk, "drift": drift, "checks": checks, "score": score,
        "movers": movers,
        "series": [[d.date().isoformat(), round(float(v), 2)] for d, v in series.items()],
        "spy": [[d.date().isoformat(), round(float(v), 4)] for d, v in spy.dropna().items()]
        if spy is not None else [],
        "positions": [dict(account=p["account_name"], symbol=p["symbol"], desc=p["desc"],
                           qty=p.get("qty"), price=p.get("price_now") or p.get("price"),
                           value=p["value_now"], day_change=p["day_change"],
                           cost=p.get("cost"), priced=p["priced"], sleeve=p["sleeve"],
                           note=p.get("note", ""))
                      for p in sorted(positions, key=lambda p: -p["value_now"])],
    }


def _m(x):
    return ("-$" if x < 0 else "$") + f"{abs(x):,.0f}"


def summary_text(rep) -> str:
    """Short plain-text daily summary (for terminal / email / Telegram)."""
    icon = {"alert": "🔴", "warn": "🟡", "tip": "💡", "ok": "🟢"}
    L = [f"Portfolio {rep['day']}: {_m(rep['total'])} "
         f"({'+' if rep['day_change'] >= 0 else ''}{_m(rep['day_change'])}, "
         f"{rep['day_pct']:+.2f}% today)",
         f"Health score {rep['score']}/100"]
    r = rep["risk"]
    if r.get("ret_ytd") is not None:
        L.append(f"Current holdings: YTD {r['ret_ytd']:+.1f}%, 1-year {r['ret_1y']:+.1f}% "
                 f"(S&P 500 {r.get('spy_ret_1y', float('nan')):+.1f}%)")
    if rep["movers"]:
        L.append("Biggest moves: " + ", ".join(
            f"{m['symbol']} {m['day_pct']:+.1f}%" for m in rep["movers"][:4]))
    for c in rep["checks"]:
        if c["status"] in ("alert", "warn"):
            L.append(f"{icon[c['status']]} {c['title']}")
    P = rep.get("plan") or {}
    if P.get("accounts"):
        L.append(f"📋 Plan: sell {_m(P['sell_total'])}, buy {_m(P['buy_total'])} across "
                 f"{len(P['accounts'])} account(s); est. taxable gain {_m(P['est_gain'])}")
    if rep.get("analysts"):
        L.append("🎯 Analyst targets (12 months):")
        for t in rep["analysts"]:
            x = t.get("latest")
            L.append(f"  • {t['symbol']} ${t['price']:,.2f}: low ${t['low']:,.0f} · median ${t['median']:,.0f} · "
                     f"high ${t['high']:,.0f} ({t['analysts']} analysts, {t['upside']:+.0%} to median)"
                     + (f"; latest {x['firm']} ${x['target']:,.0f} on {x['date']}" if x else ""))
    if rep.get("news"):
        L.append("📰 Top news:")
        L += [f"  • {n['title']} ({n['publisher']}) [{n['why']}]\n    {n['link']}" for n in rep["news"]]
    return "\n".join(L)
