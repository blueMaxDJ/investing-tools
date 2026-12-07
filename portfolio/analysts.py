"""Analyst price targets for the stocks you own, for the daily email.

For each of your largest single-stock holdings (funds have no targets): Wall
Street's 12-month price targets (low / median / high, number of analysts) next
to today's price, and the latest analyst who changed a target: firm, new target,
date.

Targets are "pricing", not "valuing" (Damodaran): they mostly follow the price
and lean optimistic. Read them as what the market expects, not as a value.

Privacy: Yahoo Finance gets ticker symbols only, as it already does for prices.
"""
from __future__ import annotations

import contextlib
import io
import math
import os



def _fetch(sym: str) -> dict | None:
    """Targets and the latest target change for one ticker, from Yahoo."""
    import yfinance as yf
    t = yf.Ticker(sym.replace(".", "-"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        info = t.info or {}
        try:
            ud = t.upgrades_downgrades
        except Exception:                                       # noqa: BLE001
            ud = None
        try:
            splits = {d.date().isoformat(): float(r) for d, r in t.splits.items() if r}
        except Exception:                                       # noqa: BLE001
            splits = {}
    if not info.get("targetMedianPrice") and not info.get("targetMeanPrice"):
        return None
    out = {"low": info.get("targetLowPrice"), "mean": info.get("targetMeanPrice"),
           "median": info.get("targetMedianPrice") or info.get("targetMeanPrice"),
           "high": info.get("targetHighPrice"), "analysts": info.get("numberOfAnalystOpinions") or 0,
           "price": info.get("currentPrice") or info.get("regularMarketPrice")}
    rows = []
    if ud is not None and len(ud) and "currentPriceTarget" in ud:
        ud = ud.sort_index(ascending=False)
        rows = [{"firm": str(r.get("Firm") or ""), "target": float(r.get("currentPriceTarget") or 0),
                 "prior": float(r.get("priorPriceTarget") or 0), "date": d.date().isoformat(),
                 "rating": str(r.get("ToGrade") or ""), "action": str(r.get("priceTargetAction") or "")}
                for d, r in ud.head(40).iterrows()]
    out["latest"] = latest_change(rows, splits, out["low"], out["high"])
    return out


def latest_change(rows: list[dict], splits: dict[str, float], low, high) -> dict | None:
    """The newest target change, in today's shares: Yahoo's history isn't adjusted for
    stock splits (an 8-for-1 split turns a $2,400 target into $300). Entries still far
    outside today's low–high range are skipped as bad data."""
    for r in rows:                                               # newest first
        if r["target"] <= 0:
            continue
        f = math.prod(x for d, x in splits.items() if d > r["date"])
        t, prior = r["target"] / f, (r["prior"] / f if r["prior"] else None)
        if low and high and not (0.5 * low <= t <= 1.5 * high):
            continue
        return dict(r, target=t, prior=prior, split_adjusted=f != 1,
                    kept=bool(prior) and abs(prior - t) < 0.005 * t)
    return None


def targets(positions, info: dict, n: int = 10, fetch=_fetch) -> list[dict]:
    """Your n largest single stocks (summed across accounts) with analyst targets."""
    value: dict[str, float] = {}
    price: dict[str, float] = {}
    for p in positions:
        s = p["symbol"]
        if p.get("priced") == "market" and (info.get(s) or {}).get("quoteType") == "EQUITY":
            value[s] = value.get(s, 0.0) + p["value_now"]
            price[s] = p.get("price_now") or price.get(s)
    if os.environ.get("PORTFOLIO_OFFLINE") and fetch is _fetch:
        return []
    out = []
    for s in sorted(value, key=lambda k: -value[k])[:n]:
        try:
            t = fetch(s)
        except Exception:                                       # noqa: BLE001
            t = None
        if not t or not t.get("median"):
            continue
        px = price.get(s) or t.get("price")
        if not px:
            continue
        lo, hi = t.get("low") or t["median"], t.get("high") or t["median"]
        out.append(dict(t, symbol=s, price=px, low=lo, high=hi,
                        upside=t["median"] / px - 1,
                        where=("below the lowest target" if px < lo else
                               "above the highest target" if px > hi else "inside the range")))
    return out

