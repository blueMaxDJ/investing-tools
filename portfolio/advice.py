"""Turn the rebalancer's tax-aware plan into per-account recommendations.

The rebalancer (strategy/rebalance.py) decides WHAT to sell and how much of each
strategy sleeve to buy, across all accounts, at today's prices. This module
decides WHERE each buy goes:

* Money stays in the account it is in (cash and sale proceeds are spent where
  they are; moving money between accounts is not possible for IRAs / 401(k)s).
* Asset location: bonds and trend funds (taxed every year) go to tax-deferred
  accounts first; fast-growing stocks to Roth; broad stock index funds to taxable.
  When bonds would land in a taxable account while an IRA holds a stock index
  fund, it suggests a swap: the IRA sells the stock fund and buys bonds (no tax
  inside an IRA), and the taxable account buys the stock fund instead.
* 401(k)/403(b)/457 plans can only buy funds they already hold (the plan menu).
* Each account buys the fund it already owns for a sleeve (same fund family),
  otherwise the default ETF from targets.yaml.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "strategy"))
import rebalance as rb  # noqa: E402

PREFER = {
    # taxable before Roth: a taxable buy can be swapped into an IRA (see below),
    # and Roth space is worth more for fast-growing assets.
    "bonds": ["tax_deferred", "hsa", "taxable", "roth"],
    "trend": ["tax_deferred", "hsa", "taxable", "roth"],
    "value_quality": ["roth", "hsa", "taxable", "tax_deferred"],
    "momentum": ["roth", "hsa", "taxable", "tax_deferred"],
    "intl_core": ["taxable", "tax_deferred", "roth", "hsa"],
    "us_core": ["taxable", "tax_deferred", "roth", "hsa"],
    "options": ["taxable", "roth", "hsa", "tax_deferred"],
}
ORDER = ["bonds", "trend", "value_quality", "momentum", "intl_core", "us_core", "options"]
SWAPPABLE = ("bonds", "trend")           # tax-inefficient: better inside an IRA
PLAN_ONLY = re.compile(r"\b(401|403|457)", re.I)
MIN_TRADE = 50.0


def _plan_only(name: str) -> bool:
    return bool(PLAN_ONLY.search(name))


def recommend(positions: list[dict], targets: dict, mf_path: Path | None) -> dict:
    hs = [rb.Holding(p["account_name"], p["account_type"] != "taxable", p["symbol"],
                     p["desc"], p.get("qty"), p.get("price_now") or p.get("price"),
                     p["value_now"], p.get("cost"), p["sleeve"],
                     dict(p.get("split") or {p["sleeve"]: 1.0}),
                     p.get("sector") or "Unknown", [], bool(p.get("is_fund")))
          for p in positions]
    if not hs:
        return {}
    atype = {p["account_name"]: p["account_type"] for p in positions}
    mf_top, _, _ = rb.load_mf(mf_path, int(targets["rules"]["mf_top_n"]))
    plan = rb.build_plan(hs, targets, mf_top, "tax-aware", 0.0)
    R = targets["rules"]
    funds = targets.get("funds", {})
    price = {h.symbol: h.price for h in hs if h.price}

    # ── cash each account can spend: its cash + its sale proceeds − the buffer ──
    avail = {a: 0.0 for a in atype}
    for h in hs:
        if h.sleeve == "cash":
            avail[h.account] += h.value
    for t in plan["sells"]:
        avail[t.account] += t.amount
    buffer = R["cash_buffer_pct"] / 100 * plan["total"]
    size = {a: sum(h.value for h in hs if h.account == a) for a in atype}
    for a in sorted(avail, key=lambda a: (atype[a] != "taxable", -size[a])):
        take = min(buffer, avail[a])
        avail[a] -= take
        buffer -= take

    sold = {(t.account, t.symbol): t.amount for t in plan["sells"]}

    def fund_for(sleeve: str, acct: str) -> str | None:
        held = [h for h in hs if h.account == acct and h.sleeve == sleeve
                and h.symbol != "CASH" and h.symbol not in rb.OVERLAY and len(h.split) == 1
                and h.value - sold.get((acct, h.symbol), 0) > 1]
        if held:
            return max(held, key=lambda h: h.value).symbol
        if _plan_only(acct):
            return None
        return funds.get(sleeve) if sleeve != "options" else "CASH"

    # ── what to buy, by sleeve (value picks keep their own tickers) ──
    items = []
    for b in plan["buys"]:
        fixed = b.symbol if b.sleeve == "value_quality" else None
        items.append(dict(sleeve=b.sleeve, symbol=fixed, amount=b.amount, why=b.reason))
    items.sort(key=lambda i: ORDER.index(i["sleeve"]) if i["sleeve"] in ORDER else 99)

    placed: list[dict] = []
    unplaced = 0.0
    for it in items:
        left = it["amount"]
        for t in PREFER.get(it["sleeve"], ["taxable", "roth", "tax_deferred", "hsa"]):
            for a in sorted((a for a in avail if atype[a] == t), key=lambda a: -avail[a]):
                if left < 1 or avail[a] < 1:
                    continue
                sym = it["symbol"] if it["symbol"] and not _plan_only(a) else \
                    (None if it["symbol"] else fund_for(it["sleeve"], a))
                if not sym:
                    continue
                x = min(left, avail[a])
                placed.append(dict(account=a, sleeve=it["sleeve"], symbol=sym, amount=x,
                                   why=it["why"]))
                avail[a] -= x
                left -= x
        unplaced += max(0.0, left)

    # ── asset-location swaps: bonds/trend in taxable ↔ stock index fund in an IRA ──
    swaps = []
    room = {(h.account, h.symbol): h.value - sold.get((h.account, h.symbol), 0)
            for h in hs if atype[h.account] in ("tax_deferred", "hsa")
            and h.sleeve in ("us_core", "intl_core") and len(h.split) == 1
            and h.symbol not in rb.OVERLAY}
    for b in placed:
        if b["sleeve"] not in SWAPPABLE or atype[b["account"]] != "taxable":
            continue
        for (ira, sym), v in sorted(room.items(), key=lambda kv: -kv[1]):
            target_fund = fund_for(b["sleeve"], ira)
            core = next(h.sleeve for h in hs if h.account == ira and h.symbol == sym)
            stock_fund = fund_for(core, b["account"])
            if v < 1 or not target_fund or not stock_fund or b["amount"] < 1:
                continue
            x = min(v, b["amount"])
            room[(ira, sym)] -= x
            swaps += [
                dict(account=ira, action="SELL", symbol=sym, amount=x, sleeve=core,
                     why="asset-location swap: frees room for bonds / trend funds "
                         "(no tax on sales inside this account)"),
                dict(account=ira, action="BUY", symbol=target_fund, amount=x,
                     sleeve=b["sleeve"], why="asset-location swap: income that is taxed "
                                             "every year belongs in a tax-deferred account"),
                dict(account=b["account"], action="BUY", symbol=stock_fund, amount=x,
                     sleeve=core, why=f"asset-location swap: stocks here, while bonds / "
                                      f"trend funds are bought in {ira}"),
            ]
            b["amount"] -= x
    placed = [b for b in placed if b["amount"] >= 1]

    # ── assemble per-account actions ──
    def shares(sym, amt):
        p = price.get(sym)
        return round(amt / p, 3) if p and sym != "CASH" else None

    acts: dict[str, list] = {a: [] for a in atype}
    for t in plan["sells"]:
        acts[t.account].append(dict(action="SELL", symbol=t.symbol, amount=t.amount,
                                    shares=t.shares, est_gain=t.est_gain, why=t.reason))
    for s in swaps:
        acts[s["account"]].append(dict(action=s["action"], symbol=s["symbol"],
                                       amount=s["amount"], shares=shares(s["symbol"], s["amount"]),
                                       est_gain=None, why=s["why"]))
    for b in placed:
        if b["sleeve"] == "options":
            acts[b["account"]].append(dict(action="KEEP CASH", symbol="CASH", amount=b["amount"],
                                           shares=None, est_gain=None, why=b["why"]))
        else:
            acts[b["account"]].append(dict(action="BUY", symbol=b["symbol"], amount=b["amount"],
                                           shares=shares(b["symbol"], b["amount"]),
                                           est_gain=None, why=b["why"]))
    order = {"SELL": 0, "BUY": 1, "KEEP CASH": 2}
    accounts = []
    for a, rows in acts.items():
        if not rows:
            continue
        rows = [r for r in _merge(rows) if r["amount"] >= MIN_TRADE]
        if not rows:
            continue
        rows.sort(key=lambda r: (order[r["action"]], -r["amount"]))
        accounts.append(dict(name=a, type=atype[a], actions=rows,
                             sell=sum(r["amount"] for r in rows if r["action"] == "SELL"),
                             buy=sum(r["amount"] for r in rows if r["action"] == "BUY"),
                             est_gain=sum(r["est_gain"] or 0 for r in rows)))
    accounts.sort(key=lambda x: -(x["sell"] + x["buy"]))

    later = [dict(account=h.account, symbol=h.symbol, amount=rest, why=why_of(h, plan))
             for h, _, _, rest, _ in plan["trim_schedule"]]
    in_later = {(x["account"], x["symbol"]) for x in later}
    hold = [dict(account=h.account, symbol=h.symbol, value=h.value, why=why)
            for h, why in plan["held_for_tax"] if (h.account, h.symbol) not in in_later]
    gains = [t.est_gain for t in plan["sells"] if t.est_gain is not None]
    return {
        "accounts": accounts, "later": later, "hold": hold,
        "sell_total": sum(t.amount for t in plan["sells"]) + sum(
            s["amount"] for s in swaps if s["action"] == "SELL"),
        "buy_total": sum(r["amount"] for a in accounts for r in a["actions"]
                         if r["action"] == "BUY"),
        "est_gain": sum(gains), "losses_harvested": -sum(g for g in gains if g < 0),
        "gain_budget": plan["budget"], "unplaced": unplaced,
        "cash_buffer_pct": R["cash_buffer_pct"],
    }


def why_of(h, plan) -> str:
    return next((w for x, w in plan["held_for_tax"] if x is h), "")


def _merge(rows):
    """Combine identical action+symbol rows (e.g. a swap buy and a regular buy)."""
    out: dict[tuple, dict] = {}
    for r in rows:
        k = (r["action"], r["symbol"])
        if k in out:
            o = out[k]
            o["amount"] += r["amount"]
            o["shares"] = (o["shares"] or 0) + (r["shares"] or 0) or None
            o["est_gain"] = (o["est_gain"] or 0) + (r["est_gain"] or 0) \
                if o["est_gain"] is not None or r["est_gain"] is not None else None
            if r["why"] not in o["why"]:
                o["why"] += "; " + r["why"]
        else:
            out[k] = dict(r)
    return list(out.values())
