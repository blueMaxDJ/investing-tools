"""Top finance news for the daily email, ranked for this portfolio.

Three kinds of stories, scored the same way except for the first factor:

  Your holdings   share of your portfolio the story touches (companies you own,
                  directly or inside your funds, named in the headline)
  Market          market-wide news (Fed, rates, inflation, jobs, the indexes)
  New ideas       big stories about companies you don't own

  score = that factor × how big the news is (headline) × source × freshness

Then: drop stories already sent or older than the last email, merge copies of
the same story, one per company (two if slots are left over), 2 holdings + 2 market + 1 idea (a kind
with nothing good gives its slot to the others).

Privacy: Yahoo Finance gets ticker symbols and fixed market phrases only, the
same symbols it already gets for prices. No amounts.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import time
from pathlib import Path

MARKET_QUERIES = ("stock market", "Wall Street", "Federal Reserve", "Treasury yields",
                  "economy")
INDEXES = {"^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX", "^TNX", "SPY", "QQQ", "DIA"}
FUND_TYPES = {"ETF", "MUTUALFUND"}
HOLDINGS_MAX_AGE = 30 * 86400
SEEN_DAYS = 7
N_TICKERS = 12                    # news is searched for your largest exposures
SLOTS = {"holding": 2, "market": 2, "idea": 1}   # per 5 stories
MARKET_WEIGHT = 0.10              # a market-wide story counts like a 10% position
IDEA_WEIGHT = 0.04                # a big story about a company you don't own

# Headline → how big the news is. First matching tier wins; fluff lowers it.
MAJOR = re.compile(
    r"\b(earnings|results|revenue|guidance|outlook|forecasts?|profit warning|beats?|miss(es|ed)?"
    r"|downgrade[sd]?|upgrade[sd]?|acquir\w*|merger|buyout|takeover|deal to buy|spin-?off"
    r"|investigat\w*|probe|SEC|DOJ|FTC|antitrust|lawsuit|sued|fraud|recall|bankrupt\w*|default"
    r"|layoffs?|job cuts|CEO|resign\w*|steps down|dividend|buyback|split"
    r"|Fed|Federal Reserve|FOMC|rate (hike|cut)s?|interest rates?|inflation|CPI|PCE|jobs report"
    r"|payrolls|unemployment|GDP|recession|tariffs?|Treasury|yields?|shutdown|debt ceiling)\b", re.I)
MOVE = re.compile(r"\b(plunge|plummet|sink|tumble|slump|crash|soar|surge|jump|rall(y|ies)"
                  r"|sell-?off|record|rout|halted?|\d+(\.\d+)?%)\w*", re.I)
FLUFF = re.compile(r"(\bstocks? to buy\b|\bshould you\b|\bbuy (now|right now)\b|\bI'?d buy\b"
                   r"|\bmillionaire\b|\bforever\b|\bbest .* stocks?\b|\btop picks\b|\bprediction"
                   r"|\bhere'?s (why|what|how|the)\b|\bwhat (it|this) means for you\b|\bno-brainer\b"
                   r"|\bmagnificent\b|\bunstoppable\b|\?\s*$|^\d+ )", re.I)

COMPANY = re.compile(r"[A-Z]{1,5}([.-][A-Z])?")
ROUNDUP = re.compile(r"\b(stock market|Wall Street|Dow|S&P ?500|Nasdaq|stocks? (rise|fall|close|end|open))\b",
                     re.I)                       # index roundups are market-wide news

SOURCES = {
    1.0: ("Reuters", "Associated Press", "Bloomberg", "The Wall Street Journal", "Financial Times",
          "Barron's", "CNBC", "MarketWatch", "Business Wire", "PR Newswire", "GlobeNewswire",
          "The New York Times", "Axios"),
    0.75: ("Yahoo Finance", "Investor's Business Daily", "TheStreet", "Fortune", "Quartz",
           "Kiplinger", "Morningstar", "Investopedia"),
    0.45: ("Motley Fool", "Zacks", "24/7 Wall St.", "GuruFocus.com", "InvestorsHub", "Barchart",
           "Simply Wall St.", "Benzinga", "Insider Monkey", "Seeking Alpha", "InvestorPlace"),
}


def _source(publisher: str) -> float:
    p = (publisher or "").lower()
    for w, names in SOURCES.items():
        if any(n.lower() == p or n.lower() in p for n in names):
            return w
    return 0.6


def importance(title: str) -> float:
    w = 3.0 if MAJOR.search(title) else 2.0 if MOVE.search(title) else 1.0
    return w * (0.3 if FLUFF.search(title) else 1.0)


def freshness(age_h: float) -> float:
    return 0.5 ** (max(age_h, 0) / 12)            # half as important every 12 hours


# ── what you own, including what's inside your funds ─────────────────────────

def _quiet():
    s = contextlib.ExitStack()
    s.enter_context(contextlib.redirect_stdout(io.StringIO()))
    s.enter_context(contextlib.redirect_stderr(io.StringIO()))
    return s


def fund_holdings(symbols, cache_path: Path) -> dict[str, dict[str, float]]:
    """Top holdings (symbol → weight) of each fund, cached monthly. Stocks get {}."""
    cache = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text())
        except ValueError:
            cache = {}
    now = time.time()
    stale = [s for s in sorted(set(symbols)) if now - cache.get(s, {}).get("_t", 0) > HOLDINGS_MAX_AGE]
    if stale and not os.environ.get("PORTFOLIO_OFFLINE"):
        import yfinance as yf
        for s in stale:
            try:
                with _quiet():
                    th = yf.Ticker(s.replace(".", "-")).funds_data.top_holdings
                top = {str(k): float(v) for k, v in th["Holding Percent"].items() if v == v}
                names = {str(k): str(v) for k, v in th["Name"].items() if k in top}
            except Exception:                                  # noqa: BLE001 (stocks, no data)
                top, names = {}, {}
            cache[s] = {"top": top, "names": names, "_t": now}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return {s: cache.get(s, {}) for s in symbols}


def exposure(positions, info: dict, cache_path: Path) -> dict[str, dict]:
    """symbol → {"total": share of portfolio, "direct": …, "via": {fund: share}}.
    Looks two levels deep (a target-date fund → its index funds → their stocks)."""
    total = sum(p["value_now"] for p in positions) or 1.0
    own: dict[str, float] = {}
    for p in positions:
        sym = p["priced"][6:] if p["priced"].startswith("proxy ") else \
            p["symbol"] if p["priced"] == "market" else None
        if sym:
            own[sym] = own.get(sym, 0.0) + p["value_now"] / total
    out: dict[str, dict] = {}

    def add(sym, w, via=None):
        e = out.setdefault(sym, {"total": 0.0, "direct": 0.0, "via": {}})
        e["total"] += w
        if via:
            e["via"][via] = e["via"].get(via, 0.0) + w
        else:
            e["direct"] += w

    funds = [s for s in own if (info.get(s) or {}).get("quoteType") in FUND_TYPES
             or not (info.get(s) or {}).get("quoteType")]
    raw = fund_holdings(funds, cache_path)
    inner = sorted({h for t in raw.values() for h in t.get("top", {})} - set(raw))
    raw |= fund_holdings(inner, cache_path)
    tops = {s: r.get("top", {}) for s, r in raw.items()}
    names = {h: n for r in raw.values() for h, n in r.get("names", {}).items()}
    names |= {s: i.get("shortName") or i.get("longName") for s, i in info.items() if i}
    for s, w in own.items():
        add(s, w)
        for h, hw in tops.get(s, {}).items():
            add(h, w * hw, s)
            for h2, hw2 in tops.get(h, {}).items():
                add(h2, w * hw * hw2, s)
    for s, e in out.items():
        e["pattern"] = _mention(s, names.get(s))
    return out


ALIASES = {"GOOGL": "Google", "GOOG": "Google", "TSM": "TSMC", "META": "Facebook",
           "BRK-B": "Berkshire", "BRK.B": "Berkshire", "JPM": "JPMorgan", "BAC": "BofA",
           "LLY": "Lilly", "XOM": "Exxon"}
_SUFFIX = re.compile(r"\b(inc|corp|corporation|co|company|ltd|plc|sa|nv|ag|holdings?|group"
                     r"|platforms|class [a-c]|technologies|the)\b\.?|\.com|[,.]", re.I)
_GENERIC = {"american", "united", "general", "first", "international", "taiwan", "bank",
            "national", "global", "new", "advanced", "applied", "capital", "energy", "health"}


def _mention(sym: str, name: str | None) -> str:
    """Regex that finds the company in a headline: its ticker, its name or a common alias."""
    alts = [re.escape(sym)]
    if sym in ALIASES:
        alts.append(re.escape(ALIASES[sym]))
    if name:
        clean = " ".join(_SUFFIX.sub(" ", name).split())
        if len(clean) >= 3:
            alts.append(re.escape(clean))
            first = clean.split()[0]
            if len(first) >= 4 and first.lower() not in _GENERIC:
                alts.append(re.escape(first))
    alts = list(dict.fromkeys(alts))
    # the ticker must match exactly ("ON", "ALL"); names in any case ("Nvidia" / "NVIDIA")
    return r"\b(" + alts[0] + "".join(f"|(?i:{a})" for a in alts[1:]) + r")\b"


# ── fetch, score, pick ───────────────────────────────────────────────────────

def fetch(tickers, queries=MARKET_QUERIES, count: int = 10) -> list[dict]:
    """Stories from Yahoo Finance search. Each: uuid, title, publisher, link,
    providerPublishTime, relatedTickers, plus _q (what was searched)."""
    import yfinance as yf
    seen, out = set(), []
    for q in list(tickers) + list(queries):
        try:
            with _quiet():
                items = yf.Search(q, news_count=count, max_results=1).news or []
        except Exception:                                       # noqa: BLE001
            continue
        for x in items:
            if x.get("uuid") and x["uuid"] not in seen and x.get("title"):
                seen.add(x["uuid"])
                out.append(dict(x, _q=q))
    return out


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "as", "at", "is", "its", "it",
         "with", "after", "by", "from", "stock", "stocks", "shares", "today"}


def _words(title: str) -> set[str]:
    return {w for w in _WORD.findall(title.lower()) if w not in _STOP}


def _same_story(a: set, b: set) -> bool:
    return bool(a and b) and len(a & b) / min(len(a), len(b)) >= 0.6


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%" if x >= 0.001 else "<0.1%"


def score(items, exp: dict, now: float, since: float, seen: set) -> list[dict]:
    """One scored entry per story, best first (all kinds mixed)."""
    out = []
    for x in items:
        t = x.get("providerPublishTime") or 0
        if t < since or x["uuid"] in seen:
            continue
        title = x["title"].strip()
        rel = [r for r in (x.get("relatedTickers") or []) if r]
        if x["_q"] not in MARKET_QUERIES and x["_q"] not in rel:
            rel.append(x["_q"])
        held = sorted({r for r in rel if r in exp}, key=lambda r: -exp[r]["total"])
        named = [r for r in held if re.search(exp[r]["pattern"], title)]
        if named:
            held = named + [r for r in held if r not in named]
        # a company only in Yahoo's tags (not in the headline) is often a side mention
        touch = sum(exp[r]["total"] for r in named) or 0.25 * sum(exp[r]["total"] for r in held)
        base = importance(title) * _source(x.get("publisher")) * freshness((now - t) / 3600)
        companies = [r for r in rel if COMPANY.fullmatch(r)]       # not ^GSPC, CL=F, OPAI.PVT
        market = bool(ROUNDUP.search(title)) or any(r in INDEXES for r in rel) or not companies
        if ROUNDUP.search(title):
            held = []
        if held and touch >= 0.002:
            kind, w, key = "holding", touch, held[0]
            e = exp[key]
            parts = ([f"{_pct(e['direct'])} direct"] if e["direct"] >= 0.001 else []) + \
                ([f"{_pct(sum(e['via'].values()))} via " + ", ".join(sorted(e["via"], key=lambda f: -e["via"][f])[:2])]
                 if e["via"] else [])
            why = f"Your {key}: {_pct(e['total'])} of portfolio" + (f" ({', '.join(parts)})" if parts else "")
            if len(held) > 1:
                why += f"; also {', '.join(held[1:3])}"
        elif market:
            kind, w, key, why = "market", MARKET_WEIGHT, x["uuid"], "Market-wide"
        else:
            subj = next((c for c in companies if re.search(rf"\b{re.escape(c)}\b", title)), None) \
                or (named[0] if named else companies[0])
            kind, w, key = "idea", IDEA_WEIGHT, subj
            why = f"Idea: {subj} " + (f"({_pct(exp[subj]['total'])} of your portfolio, via funds)"
                                      if subj in exp else "(not in your portfolio)")
        out.append({"title": title, "publisher": x.get("publisher") or "", "link": x.get("link") or "",
                    "time": int(t), "uuid": x["uuid"], "kind": kind, "key": key, "why": why,
                    "score": round(w * base, 5), "_words": _words(title)})
    out.sort(key=lambda s: -s["score"])
    return out


def pick(scored: list[dict], n: int = 5) -> list[dict]:
    kept: list[dict] = []
    for s in scored:                                   # merge copies of one story
        if not any(_same_story(s["_words"], k["_words"]) for k in kept):
            kept.append(s)
    per_key: dict[str, int] = {}
    chosen: list[dict] = []

    def take(pool, limit, per_company):
        for s in pool:
            if len(chosen) >= n or limit <= 0:
                return
            if s in chosen or per_key.get(s["key"], 0) >= per_company:
                continue
            chosen.append(s)
            per_key[s["key"]] = per_key.get(s["key"], 0) + 1
            limit -= 1

    for kind, k in SLOTS.items():
        take([s for s in kept if s["kind"] == kind], round(k * n / sum(SLOTS.values())), 1)
    take(kept, n, 2)                                   # fill short kinds from the rest
    chosen.sort(key=lambda s: (list(SLOTS).index(s["kind"]), -s["score"]))
    return [{k: v for k, v in s.items() if k != "_words"} for s in chosen]


def top_news(positions, info: dict, cache_dir: Path, n: int = 5,
             items: list[dict] | None = None, now: float | None = None) -> list[dict]:
    """The n stories for today's email. Remembers what was sent (cache/news_seen.json)
    so the next email only has newer stories."""
    now = now or time.time()
    seen_path = cache_dir / "news_seen.json"
    state = {}
    if seen_path.exists():
        try:
            state = json.loads(seen_path.read_text())
        except ValueError:
            state = {}
    seen = {u: t for u, t in (state.get("seen") or {}).items() if now - t < SEEN_DAYS * 86400}
    last = state.get("last_run") or now - 24 * 3600
    # since the last email (an hour of overlap), at least 8 hours, at most 3 days (weekends)
    since = max(min(last - 3600, now - 8 * 3600), now - 72 * 3600)
    exp = exposure(positions, info, cache_dir / "fund_holdings.json")
    if items is None:
        if os.environ.get("PORTFOLIO_OFFLINE"):
            return []
        tickers = [s for s, _ in sorted(exp.items(), key=lambda kv: -kv[1]["total"])
                   if not s.startswith("^")][:N_TICKERS]
        items = fetch(tickers)
    chosen = pick(score(items, exp, now, since, set(seen)), n)
    seen.update({s["uuid"]: now for s in chosen})
    cache_dir.mkdir(parents=True, exist_ok=True)
    seen_path.write_text(json.dumps({"last_run": now, "seen": seen}, indent=1))
    return chosen
