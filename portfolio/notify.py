"""Daily notification. Set up with `tracker.py telegram-setup` or `tracker.py email-setup`,
or in config.yaml:

    notify:
      email:                          # Gmail / Google Workspace with an app password
        smtp_host: smtp.gmail.com
        smtp_port: 587
        user: you@example.com
        password_file: ~/.local/share/investing-tools/portfolio/secrets/smtp_password
        to: you@example.com
        attach_dashboard: true
      telegram:                       # message from your own bot
        bot_token_file: ~/.local/share/investing-tools/portfolio/secrets/telegram_token
        chat_id: "123456789"

Nothing is sent unless configured. Secrets are read from a file (*_file) or an
environment variable (*_env), never stored in config.yaml or the repo.
"""
from __future__ import annotations

import html
import os
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

SMTP_HOSTS = {   # email domain → (host, port); anything else is asked for
    "gmail.com": ("smtp.gmail.com", 587), "googlemail.com": ("smtp.gmail.com", 587),
    "outlook.com": ("smtp.office365.com", 587), "hotmail.com": ("smtp.office365.com", 587),
    "live.com": ("smtp.office365.com", 587), "icloud.com": ("smtp.mail.me.com", 587),
    "me.com": ("smtp.mail.me.com", 587), "yahoo.com": ("smtp.mail.yahoo.com", 587),
    "fastmail.com": ("smtp.fastmail.com", 587),
}


ENV_SECRETS = {"password": "PORTFOLIO_SMTP_PASSWORD", "bot_token": "PORTFOLIO_TELEGRAM_TOKEN"}


def _secret(cfg: dict, name: str) -> str | None:
    # GitHub Actions (private-repo mode) passes secrets as environment variables;
    # they win over a local *_file path, which does not exist there.
    if os.environ.get(ENV_SECRETS.get(name, "-")):
        return os.environ[ENV_SECRETS[name]]
    if cfg.get(f"{name}_file"):
        p = Path(cfg[f"{name}_file"]).expanduser()
        return p.read_text().strip() if p.exists() else None
    if cfg.get(f"{name}_env"):
        return os.environ.get(cfg[f"{name}_env"])
    return cfg.get(name)


def send(cfg: dict, text: str, dashboard: Path, rep: dict | None = None) -> bool:
    """Send on every configured channel. Never raises: a failed send must not
    break the daily update. Returns True if everything configured was sent."""
    ok = True
    for name, fn in (("telegram", _telegram), ("email", _email)):
        if name in (cfg or {}):
            try:
                fn(cfg[name], text, dashboard, rep)
            except Exception as e:                      # noqa: BLE001
                ok = False
                print(f"{name}: failed ({type(e).__name__}: {e})")
    return ok


TG_API = "https://api.telegram.org/bot{token}/{method}"
TG_LIMIT = 4000                       # Telegram allows 4096 characters per message


def tg_call(token: str, method: str, files=None, **params):
    import requests
    r = requests.post(TG_API.format(token=token, method=method), data=params, files=files,
                      timeout=60)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not body.get("ok"):
        raise RuntimeError(body.get("description") or f"HTTP {r.status_code}")
    return body["result"]


def _telegram(c: dict, text: str, dashboard: Path, rep: dict | None):
    token = _secret(c, "bot_token")
    if not token:
        print("telegram: no bot token configured; skipped (run: tracker.py telegram-setup)")
        return
    chunks = _split(telegram_html(rep)) if rep else [html.escape(text)]
    for chunk in chunks:
        tg_call(token, "sendMessage", chat_id=c["chat_id"], text=chunk, parse_mode="HTML",
                disable_web_page_preview="true")
    if c.get("attach_dashboard", True) and dashboard.exists():
        name = f"portfolio-{rep['day'] if rep else 'dashboard'}.html"
        with open(dashboard, "rb") as f:
            tg_call(token, "sendDocument", chat_id=c["chat_id"],
                    caption="Interactive dashboard (open in a browser)",
                    files={"document": (name, f, "text/html")})
    print(f"telegram: sent ({len(chunks)} message{'s' * (len(chunks) > 1)})")


def _split(text: str) -> list[str]:
    """Split on blank lines so no message exceeds Telegram's limit (tags never span blocks)."""
    out, cur = [], ""
    for block in text.split("\n\n"):
        if cur and len(cur) + len(block) + 2 > TG_LIMIT:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n\n{block}" if cur else block
    return out + ([cur] if cur else [])


def telegram_html(rep: dict) -> str:
    """Telegram-flavoured HTML (only <b>, <i>, <code>, <a> are used)."""
    e = html.escape
    icon = {"alert": "🔴", "warn": "🟡", "tip": "💡", "ok": "🟢"}
    arrow = lambda x: "🟢" if x >= 0 else "🔻"                       # noqa: E731
    r = rep["risk"]
    d = date.fromisoformat(rep["day"]).strftime("%a %b %-d")
    head = [f"<b>📊 Portfolio · {d}</b>",
            f"<b>{_m(rep['total'])}</b>  {arrow(rep['day_change'])} {_sgn(rep['day_change'])} "
            f"({rep['day_pct']:+.2f}%) today",
            f"Health score <b>{rep['score']}/100</b>"]
    if r.get("ret_ytd") is not None:
        head.append(f"YTD {r['ret_ytd']:+.1f}% · 1y {r['ret_1y']:+.1f}%"
                    + (f" (S&amp;P 500 {r['spy_ret_1y']:+.1f}%)" if r.get("spy_ret_1y") is not None else ""))
    if rep.get("movers"):
        head.append("Moves: " + ", ".join(f"{e(m['symbol'])} {m['day_pct']:+.1f}%"
                                          for m in rep["movers"][:5]))
    blocks = ["\n".join(head)]

    if rep.get("news"):
        blocks.append("<b>📰 Top news</b>\n" + "\n".join(
            f"• <a href=\"{e(n['link'], quote=True)}\">{e(n['title'])}</a> <i>{e(n['publisher'])}"
            f" · {e(n['why'])}</i>" for n in rep["news"]))

    if rep.get("analysts"):
        rows = ["<b>🎯 Analyst targets</b> <i>(12 months; low · median · high)</i>"]
        for t in rep["analysts"]:
            x = t.get("latest")
            rows.append(f"• <code>{e(t['symbol'])}</code> ${t['price']:,.2f} → ${t['low']:,.0f} · "
                        f"<b>${t['median']:,.0f}</b> · ${t['high']:,.0f} ({t['upside']:+.0%}, {t['analysts']})"
                        + (f"\n   <i>latest: {e(x['firm'])} ${x['target']:,.0f} · {_d(x['date'])}</i>" if x else ""))
        blocks.append("\n".join(rows))

    blocks.append("<b>Accounts</b>\n" + "\n".join(
        f"• {e(a['name'])}: {_m(a['value'])} ({_sgn(a['day_change'])})" for a in rep["accounts"]))

    issues = [c for c in rep["checks"] if c["status"] != "ok"]
    if issues:
        blocks.append("<b>Health checks</b>\n" + "\n".join(
            f"{icon[c['status']]} {e(c['title'])}" for c in issues))

    P = rep.get("plan") or {}
    if P.get("accounts"):
        blocks.append(f"<b>📋 Recommendations</b>\nSell {_m(P['sell_total'])} · buy "
                      f"{_m(P['buy_total'])} · est. taxable gain {_m(P['est_gain'])} "
                      f"(budget {_m(P['gain_budget'])}/yr)")
        for a in P["accounts"]:
            rows = [f"<b>{e(a['name'])}</b>"]
            for x in a["actions"]:
                why = re.sub(r"\s*\(see [^)]*\)", "", x["why"])
                why = why if len(why) <= 90 else why[:88].rsplit(" ", 1)[0] + " …"
                rows.append(f"{'🔻' if x['action'] == 'SELL' else '➕' if x['action'] == 'BUY' else '💵'} "
                            f"{e(x['action'].title())} <code>{e(x['symbol'])}</code> {_m(x['amount'])}"
                            f" <i>{e(why)}</i>")
            blocks.append("\n".join(rows))
        blocks.append("<i>Wash-sale rule: don't buy back anything sold at a loss within 30 days. "
                      "Not financial advice.</i>")
    return "\n\n".join(blocks)


# ── email ────────────────────────────────────────────────────────────────────

def _m(x: float) -> str:
    return ("-$" if x < 0 else "$") + f"{abs(x):,.0f}"


def _sgn(x: float) -> str:
    return ("+" if x >= 0 else "-") + f"${abs(x):,.0f}"


def subject(rep: dict) -> str:
    d = date.fromisoformat(rep["day"]).strftime("%b %-d")
    return (f"Portfolio {_m(rep['total'])} ({rep['day_pct']:+.2f}%) · "
            f"health {rep['score']}/100 · {d}")


STALE_DAYS = 90                       # analyst target changes older than this are flagged
UP, DOWN, MUTED, BORDER = "#1a7f37", "#c62828", "#5d6672", "#e0e3e8"
DOT = {"alert": "#c62828", "warn": "#a46a00", "tip": "#2f5fd0", "ok": "#1a7f37"}
TYPE = {"taxable": "Taxable", "tax_deferred": "Tax-deferred", "roth": "Roth", "hsa": "HSA"}


def _d(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%b %-d, %Y")


def _bar(t: dict) -> str:
    """Email-safe range bar (a table): low → high, ● at the price, | at the median."""
    lo, hi = min(t["low"], t["price"]), max(t["high"], t["price"])
    if hi <= lo:
        return ""
    pos = lambda v: int(round(100 * (v - lo) / (hi - lo)))          # noqa: E731
    p, m = pos(t["price"]), pos(t["median"])
    marks = sorted([(p, "●", "#1b1f24"), (m, "|", MUTED)])
    cells, at = [], 0
    for x, ch, c in marks:
        w = max(x - at, 0)
        if w:
            cells.append(f"<td style='width:{w}%;border-bottom:2px solid {BORDER}'></td>")
        cells.append(f"<td style='width:1px;color:{c};font-size:11px;line-height:10px;padding:0'>{ch}</td>")
        at = x
    if at < 100:
        cells.append(f"<td style='width:{100 - at}%;border-bottom:2px solid {BORDER}'></td>")
    return ("<table style='border-collapse:collapse;width:150px;margin-top:3px'><tr>" + "".join(cells)
            + "</tr></table>")


def email_html(rep: dict) -> str:
    """Email-safe HTML (inline styles, tables, no scripts or remote images)."""
    e = html.escape
    col = lambda x: UP if x >= 0 else DOWN                      # noqa: E731
    td = f"padding:5px 8px;border-bottom:1px solid {BORDER};"
    tdn = td + "text-align:right;white-space:nowrap;"
    th = f"padding:5px 8px;text-align:left;color:{MUTED};font-weight:normal;font-size:12px;"
    thn = th + "text-align:right;"
    h2 = "font-size:15px;margin:22px 0 8px;"
    r = rep["risk"]
    out = [f"""<div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
color:#1b1f24;font-size:14px;line-height:1.45;max-width:720px">
<div style="color:{MUTED};font-size:13px">{e(date.fromisoformat(rep['day']).strftime('%A, %B %-d, %Y'))}</div>
<div style="font-size:30px;font-weight:700">{_m(rep['total'])}</div>
<div style="font-size:15px;font-weight:600;color:{col(rep['day_change'])}">{_sgn(rep['day_change'])}
 ({rep['day_pct']:+.2f}%) today</div>
<div style="margin-top:6px;color:{MUTED}">Health score <b style="color:#1b1f24">{rep['score']}/100</b>"""]
    if r.get("ret_ytd") is not None:
        out.append(f" · YTD <b style='color:{col(r['ret_ytd'])}'>{r['ret_ytd']:+.1f}%</b>"
                   f" · 1 year <b style='color:{col(r['ret_1y'])}'>{r['ret_1y']:+.1f}%</b>"
                   + (f" (S&amp;P 500 {r['spy_ret_1y']:+.1f}%)" if r.get("spy_ret_1y") is not None else ""))
    out.append("</div>")

    if rep.get("movers"):
        out.append(f"<div style='margin-top:6px;color:{MUTED}'>Biggest moves: " + ", ".join(
            f"<b style='color:{col(m['day_pct'])}'>{e(m['symbol'])} {m['day_pct']:+.1f}%</b>"
            for m in rep["movers"][:5]) + "</div>")

    # news
    if rep.get("news"):
        out.append(f"<h2 style='{h2}'>Top news</h2>")
        for kind, label in (("holding", "Your holdings"), ("market", "Market"), ("idea", "New ideas")):
            ns = [n for n in rep["news"] if n["kind"] == kind]
            if ns:
                out.append(f"<div style='color:{MUTED};font-size:12px;margin:8px 0 4px'>{label}</div>")
            for n in ns:
                t = datetime.fromtimestamp(n["time"], ZoneInfo("America/New_York")).strftime("%a %-I:%M %p ET")
                out.append(f"<div style='margin:0 0 9px'><a href=\"{e(n['link'], quote=True)}\" "
                           f"style='color:#1b1f24;font-weight:600;text-decoration:none'>{e(n['title'])}</a>"
                           f"<div style='color:{MUTED};font-size:12.5px'>{e(n['publisher'])} · {t} · "
                           f"{e(n['why'])}</div></div>")

    # analyst targets
    if rep.get("analysts"):
        out.append(f"<h2 style='{h2}'>Analyst price targets</h2><div style='color:{MUTED};font-size:12.5px;"
                   f"margin-bottom:6px'>Wall Street's 12-month targets for your largest stocks. The bar runs from the "
                   f"lowest to the highest target; ● is today's price, | the median.</div>"
                   f"<table style='border-collapse:collapse;width:100%'><tr><th style='{th}'>Stock</th>"
                   f"<th style='{thn}'>Price</th><th style='{th}'>Low · median · high</th>"
                   f"<th style='{thn}'>To median</th><th style='{th}'>Latest change</th></tr>")
        for t in rep["analysts"]:
            x = t.get("latest")
            old = x and (date.fromisoformat(rep["day"]) - date.fromisoformat(x["date"])).days > STALE_DAYS
            latest = (f"{e(x['firm'])} <b>${x['target']:,.0f}</b>"
                      + (f" <span style='color:{MUTED}'>(kept)</span>" if x.get("kept") else
                         f" <span style='color:{MUTED}'>(was ${x['prior']:,.0f})</span>" if x.get("prior") else "")
                      + (f" <span style='color:{MUTED}'>split-adjusted</span>" if x.get("split_adjusted") else "")
                      + f"<br><span style='color:{DOWN if old else MUTED}'>{_d(x['date'])}"
                      + (f" · over {STALE_DAYS} days ago" if old else "") + "</span>") if x else "—"
            out.append(f"<tr><td style='{td}font-weight:600'>{e(t['symbol'])}<div style='color:{MUTED};"
                       f"font-size:11.5px;font-weight:normal'>{t['analysts']} analysts</div></td>"
                       f"<td style='{tdn}'>${t['price']:,.2f}</td>"
                       f"<td style='{td}font-size:12.5px;white-space:nowrap'>${t['low']:,.0f} · <b>${t['median']:,.0f}</b>"
                       f" · ${t['high']:,.0f}{_bar(t)}</td>"
                       f"<td style='{tdn}color:{col(t['upside'])}'>{t['upside']:+.0%}</td>"
                       f"<td style='{td}font-size:12px'>{latest}</td></tr>")
        out.append(f"</table><div style='color:{MUTED};font-size:12px;margin-top:6px'>Targets mostly follow the "
                   f"price and lean optimistic: they show what the market expects, not what a company is worth."
                   f"</div>")

    # accounts
    out.append(f"<h2 style='{h2}'>Accounts</h2><table style='border-collapse:collapse;width:100%'>"
               f"<tr><th style='{th}'>Account</th><th style='{thn}'>Value</th><th style='{thn}'>Today</th></tr>")
    for a in rep["accounts"]:
        out.append(f"<tr><td style='{td}'>{e(a['name'])} <span style='color:{MUTED};font-size:12px'>"
                   f"{TYPE.get(a['type'], a['type'])}</span></td><td style='{tdn}'>{_m(a['value'])}</td>"
                   f"<td style='{tdn}color:{col(a['day_change'])}'>{_sgn(a['day_change'])}</td></tr>")
    out.append("</table>")

    # checks
    issues = [c for c in rep["checks"] if c["status"] != "ok"]
    if issues:
        out.append(f"<h2 style='{h2}'>Health checks</h2>")
        for c in issues:
            out.append(f"<div style='margin:0 0 8px'><span style='color:{DOT[c['status']]}'>●</span> "
                       f"<b>{e(c['title'])}</b>" + (f"<div style='color:{MUTED};font-size:13px;margin-left:16px'>"
                                                     f"{e(c['detail'])}</div>" if c.get("detail") else "") + "</div>")

    # recommendations
    P = rep.get("plan") or {}
    if P.get("accounts"):
        out.append(f"<h2 style='{h2}'>Recommendations</h2><div style='color:{MUTED};font-size:13px;margin-bottom:6px'>"
                   f"Sell {_m(P['sell_total'])} · buy {_m(P['buy_total'])} · est. taxable gain "
                   f"{_m(P['est_gain'])} (budget {_m(P['gain_budget'])}/yr)</div>")
        for a in P["accounts"]:
            out.append(f"<div style='font-weight:600;margin:12px 0 4px'>{e(a['name'])}</div>"
                       f"<table style='border-collapse:collapse;width:100%'>")
            for x in a["actions"]:
                c = DOWN if x["action"] == "SELL" else UP if x["action"] == "BUY" else MUTED
                out.append(f"<tr><td style='{td}color:{c};font-weight:600;font-size:12px;width:70px'>{e(x['action'])}</td>"
                           f"<td style='{td}font-weight:600;width:60px'>{e(x['symbol'])}</td>"
                           f"<td style='{tdn}width:80px'>{_m(x['amount'])}</td>"
                           f"<td style='{td}color:{MUTED};font-size:12.5px'>{e(x['why'])}</td></tr>")
            out.append("</table>")
        out.append(f"<div style='color:{MUTED};font-size:12px;margin-top:8px'>Wash-sale rule: don't buy back "
                   f"anything sold at a loss within 30 days.</div>")

    out.append(f"<p style='color:{MUTED};font-size:12px;margin-top:22px'>The interactive dashboard is attached "
               f"(open it in a browser). Generated on your computer from your statements and Yahoo prices. "
               f"Not financial advice.</p></div>")
    return "".join(out)


def _email(c: dict, text: str, dashboard: Path, rep: dict | None):
    import smtplib
    from email.message import EmailMessage
    pw = _secret(c, "password")
    if not pw:
        print("email: no password configured; skipped (run: tracker.py email-setup)")
        return
    msg = EmailMessage()
    msg["Subject"] = subject(rep) if rep else text.splitlines()[0]
    msg["From"], msg["To"] = c["user"], c.get("to", c["user"])
    msg.set_content(text + "\n\nThe full dashboard is attached (open it in a browser).")
    if rep:
        msg.add_alternative(email_html(rep), subtype="html")
    if c.get("attach_dashboard", True) and dashboard.exists():
        msg.add_attachment(dashboard.read_bytes(), maintype="text", subtype="html",
                           filename=f"portfolio-{rep['day'] if rep else 'dashboard'}.html")
    with smtplib.SMTP(c.get("smtp_host", "smtp.gmail.com"), int(c.get("smtp_port", 587)),
                      timeout=30) as s:
        s.starttls()
        s.login(c["user"], pw)
        s.send_message(msg)
    print(f"email: sent to {msg['To']}")
