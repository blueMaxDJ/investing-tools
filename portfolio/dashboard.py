"""Render the health report as one self-contained HTML page (no external requests)."""
from __future__ import annotations

import json

import pandas as pd

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<title>Portfolio Dashboard</title>
<style>
:root{--bg:#f5f6f8;--card:#fff;--text:#1b1f24;--muted:#5d6672;--border:#e0e3e8;--accent:#2f5fd0;
--up:#1a7f37;--down:#c62828;--warn:#a46a00;--alert:#c62828;--tip:#2f5fd0;--ok:#1a7f37;--grid:#eceef2;--spy:#9aa3ad;
--c1:#2f5fd0;--c2:#18a0a0;--c3:#e0a020;--c4:#8a5cd0;--c5:#d0602f;--c6:#5c8a3a;--c7:#9aa3ad;--c8:#c04080;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#0f1216;--card:#171b21;--text:#e6e9ed;--muted:#9aa3ad;--border:#2a3039;
--accent:#7aa2f7;--up:#57c776;--down:#ff7b72;--warn:#e3b341;--alert:#ff7b72;--tip:#7aa2f7;--ok:#57c776;--grid:#232932;--spy:#6b7480;
--c1:#7aa2f7;--c2:#4fd1c5;--c3:#f0c050;--c4:#b392f0;--c5:#ff9e64;--c6:#9ece6a;--c7:#6b7480;--c8:#f7768e;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14.5px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:15px;font-weight:600;color:var(--muted);margin:0 0 4px}h2{font-size:15px;margin:0 0 12px}
.hero{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 32px;margin-bottom:18px}
.total{font-size:36px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.1}
.chg{font-size:16px;font-weight:600}.up{color:var(--up)}.down{color:var(--down)}.muted{color:var(--muted)}
.score{display:flex;align-items:center;gap:10px}.ring{width:54px;height:54px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(12,1fr)}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:16px 18px;min-width:0}
.s12{grid-column:span 12}.s8{grid-column:span 8}.s6{grid-column:span 6}.s4{grid-column:span 4}.s3{grid-column:span 3}
@media(max-width:900px){.s8,.s6,.s4{grid-column:span 12}.s3{grid-column:span 6}}
.tile .k{color:var(--muted);font-size:12.5px}.tile .v{font-size:20px;font-weight:650;font-variant-numeric:tabular-nums}
.checks{list-style:none;margin:0;padding:0 4px 0 0;max-height:300px;overflow:auto}.checks li{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--border)}
.checks li:last-child{border:0}.dot{flex:none;width:9px;height:9px;border-radius:50%;margin-top:7px}
.alert .dot{background:var(--alert)}.warn .dot{background:var(--warn)}.tip .dot{background:var(--tip)}.ok .dot{background:var(--ok)}
.checks .area{font-size:11.5px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted)}
.checks .d{color:var(--muted);font-size:13px}
.bars .row{display:grid;grid-template-columns:minmax(90px,170px) 1fr 62px;gap:10px;align-items:center;margin:6px 0;font-size:13.5px}
.bars .track{height:10px;background:var(--grid);border-radius:5px;position:relative;overflow:visible}
.bars .fill{height:100%;border-radius:5px}.bars .tgt{position:absolute;top:-3px;width:2px;height:16px;background:var(--text);opacity:.55}
.bars .pct{text-align:right;font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}
th,td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left;white-space:nowrap}
th{color:var(--muted);font-weight:500;font-size:12.5px}td.n,th.n{text-align:right}
.tw{overflow-x:auto}.chip{display:inline-block;padding:1px 7px;border-radius:9px;background:var(--grid);font-size:12px;color:var(--muted)}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:7px;overflow:hidden}
.seg button{border:0;background:none;color:var(--muted);padding:4px 10px;font:inherit;font-size:12.5px;cursor:pointer}
.seg button.on{background:var(--accent);color:var(--card)}
.head{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px}
#chart{width:100%;height:260px;display:block}.legend{font-size:12.5px;color:var(--muted)}
.legend i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin:0 5px 0 10px}
#tip{position:fixed;pointer-events:none;background:var(--card);border:1px solid var(--border);border-radius:6px;padding:6px 9px;font-size:12.5px;display:none;box-shadow:0 2px 8px rgba(0,0,0,.15)}
select{max-width:100%;min-width:0;font:inherit;font-size:13px;color:var(--text);background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:3px 6px}
.foot{color:var(--muted);font-size:12.5px;margin-top:18px}
details.grp{border:1px solid var(--border);border-radius:8px;margin:8px 0}
details.grp>summary{cursor:pointer;list-style:none;padding:9px 12px;display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center}
details.grp>summary::-webkit-details-marker{display:none}
details.grp>summary::before{content:"▸";color:var(--muted);display:inline-block;transition:transform .15s}
details.grp[open]>summary::before{transform:rotate(90deg)}
details.grp>.tw{padding:0 12px 10px}
.nm{font-weight:600}.sr{margin-left:auto;font-variant-numeric:tabular-nums;text-align:right}
.act{font-size:11.5px;font-weight:650;padding:1px 7px;border-radius:9px;background:var(--grid);color:var(--muted)}
.act.SELL{color:var(--down);background:color-mix(in srgb,var(--down) 13%,transparent)}
.act.BUY{color:var(--up);background:color-mix(in srgb,var(--up) 13%,transparent)}
td.why{white-space:normal;min-width:260px;color:var(--muted);font-size:13px}
.btn{border:1px solid var(--border);background:none;color:var(--muted);border-radius:6px;padding:3px 10px;font:inherit;font-size:12.5px;cursor:pointer}
.stats{display:flex;flex-wrap:wrap;gap:6px 26px;margin:2px 0 6px}.stats b{font-size:17px;font-variant-numeric:tabular-nums}
.stats .k{color:var(--muted);font-size:12px}.note{color:var(--muted);font-size:12.5px;margin:8px 0 0}
</style></head><body><div class="wrap">
<h1>Portfolio · <span id="day"></span></h1>
<div class="hero">
 <div><div class="total" id="total"></div><div class="chg" id="chg"></div></div>
 <div class="score"><svg class="ring" viewBox="0 0 36 36" id="ring"></svg><div><b id="score"></b><div class="muted" style="font-size:12.5px">health score</div></div></div>
 <div class="muted" style="font-size:12.5px" id="sync"></div>
</div>
<div class="grid">
 <div class="card tile s3"><div class="k">Year to date*</div><div class="v" id="ytd"></div></div>
 <div class="card tile s3"><div class="k">1 year* vs S&amp;P 500</div><div class="v" id="y1"></div></div>
 <div class="card tile s3"><div class="k">Est. yearly income</div><div class="v" id="inc"></div></div>
 <div class="card tile s3"><div class="k">Unrealized gain (taxable)</div><div class="v" id="unr"></div></div>

 <div class="card s8"><div class="head"><h2 style="margin:0">Value of today's holdings</h2>
  <div class="seg" id="range"><button data-r="21">1M</button><button data-r="63">3M</button><button data-r="ytd">YTD</button><button data-r="all" class="on">1Y</button></div></div>
  <svg id="chart"></svg><div class="legend"><i style="background:var(--c1)"></i>Your holdings<i style="background:var(--spy)"></i>S&amp;P 500 (same start)</div></div>
 <div class="card s4"><h2>Health checks</h2><ul class="checks" id="checks"></ul></div>

 <div class="card s12" id="reccard"><div class="head"><h2 style="margin:0">Recommendations <span class="muted" style="font-weight:400;font-size:12px">tax-aware steps toward your target mix, by account</span></h2>
  <button class="btn" data-all="#rec">Collapse all</button></div><div id="recsum"></div><div id="rec"></div></div>

 <div class="card s4"><h2>Asset mix</h2><div class="bars" id="classes"></div></div>
 <div class="card s4"><h2>Account types</h2><div class="bars" id="types"></div>
   <h2 style="margin-top:16px">Sectors (single stocks)</h2><div class="bars" id="sectors"></div></div>
 <div class="card s4"><h2>Strategy sleeves <span class="muted" style="font-weight:400;font-size:12px">bar = now, tick = target</span></h2><div class="bars" id="drift"></div></div>

 <div class="card s6"><h2>Accounts</h2><div class="tw"><table id="accounts"></table></div></div>
 <div class="card s6"><h2>Largest holdings <span class="muted" style="font-weight:400;font-size:12px">combined across accounts</span></h2><div class="tw"><table id="top"></table></div></div>

 <div class="card s12"><div class="head"><h2 style="margin:0">All positions <span class="muted" style="font-weight:400;font-size:12px">click an account to expand</span></h2>
  <button class="btn" data-all="#pos">Expand all</button></div><div id="pos"></div></div>
</div>
<p class="foot">* Performance of the holdings you have today, as if held all period (deposits and trades don't distort it).
Prices from Yahoo Finance; share counts from your statements. Generated on this computer; nothing here is uploaded. Not financial advice.</p>
</div><div id="tip"></div>
<script>
const R = __DATA__, H = __HIST__;
const $ = s => document.querySelector(s);
const m = x => (x < 0 ? "-$" : "$") + Math.abs(Math.round(x)).toLocaleString("en-US");
const pc = (x, d=1) => (x >= 0 ? "+" : "") + x.toFixed(d) + "%";
const cls = x => x >= 0 ? "up" : "down";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const COLORS = ["--c1","--c2","--c3","--c4","--c5","--c6","--c7","--c8"].map(v => `var(${v})`);
const TYPE = {taxable:"Taxable", tax_deferred:"Tax-deferred", roth:"Roth", hsa:"HSA"};

$("#day").textContent = new Date(R.day + "T12:00").toLocaleDateString(undefined, {weekday:"long", year:"numeric", month:"long", day:"numeric"});
$("#total").textContent = m(R.total);
$("#chg").innerHTML = `<span class="${cls(R.day_change)}">${R.day_change >= 0 ? "+" : ""}${m(R.day_change)} (${pc(R.day_pct, 2)}) today</span>`;
$("#sync").innerHTML = `Holdings synced ${esc(R.synced_at.replace("T", " "))}<br>${R.accounts.length} accounts · ${R.n_holdings} holdings`;
$("#score").textContent = R.score + " / 100";
const sc = R.score >= 80 ? "var(--ok)" : R.score >= 55 ? "var(--warn)" : "var(--alert)";
$("#ring").innerHTML = `<circle cx="18" cy="18" r="15.9" fill="none" stroke="var(--grid)" stroke-width="3.5"/>
 <circle cx="18" cy="18" r="15.9" fill="none" stroke="${sc}" stroke-width="3.5" stroke-dasharray="${R.score} 100" transform="rotate(-90 18 18)" stroke-linecap="round"/>`;
const rk = R.risk;
$("#ytd").innerHTML = rk.ret_ytd != null ? `<span class="${cls(rk.ret_ytd)}">${pc(rk.ret_ytd)}</span>` : "–";
$("#y1").innerHTML = rk.ret_1y != null ? `<span class="${cls(rk.ret_1y)}">${pc(rk.ret_1y)}</span> <span class="muted" style="font-size:14px">vs ${rk.spy_ret_1y != null ? pc(rk.spy_ret_1y) : "–"}</span>` : "–";
$("#inc").textContent = m(R.income);
$("#unr").innerHTML = `<span class="${cls(R.tax.unrealized)}">${m(R.tax.unrealized)}</span>`;

$("#checks").innerHTML = R.checks.map(c => `<li class="${c.status}"><span class="dot"></span><div>
 <div class="area">${esc(c.area)}</div><div>${esc(c.title)}</div>${c.detail ? `<div class="d">${esc(c.detail)}</div>` : ""}</div></li>`).join("");

function bars(el, rows) {
  $(el).innerHTML = rows.map((r, i) => `<div class="row"><span title="${esc(r.label)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.label)}</span>
   <div class="track"><div class="fill" style="width:${Math.min(100, Math.max(0, r.pct))}%;background:${r.color || COLORS[i % 8]}"></div>
   ${r.target != null ? `<div class="tgt" style="left:${Math.min(100, r.target)}%"></div>` : ""}</div>
   <span class="pct">${r.pct.toFixed(1)}%</span></div>`).join("");
}
bars("#classes", Object.entries(R.classes).map(([k, v]) => ({label: k, pct: v.pct})));
bars("#types", Object.entries(R.by_type).sort((a, b) => b[1].value - a[1].value).map(([k, v]) => ({label: TYPE[k] || k, pct: v.pct})));
bars("#sectors", R.sectors.slice(0, 7).map(s => ({label: s.sector, pct: s.pct})));
bars("#drift", R.drift.map(d => ({label: d.label, pct: d.pct, target: d.target,
  color: Math.abs(d.pct - d.target) > 5 ? "var(--warn)" : "var(--c1)"})));

$("#accounts").innerHTML = `<tr><th>Account</th><th>Type</th><th class="n">Value</th><th class="n">Today</th><th>Statement</th></tr>` +
  R.accounts.map(a => `<tr><td>${esc(a.name)} <span class="muted" style="font-size:12px">${esc(a.id || "")}</span></td><td><span class="chip">${TYPE[a.type] || a.type}</span></td><td class="n">${m(a.value)}</td>
  <td class="n ${cls(a.day_change)}">${a.day_change >= 0 ? "+" : ""}${m(a.day_change)}</td><td>${esc(a.as_of)}${a.reconciled === false ? " ⚠️" : ""}</td></tr>`).join("");
$("#top").innerHTML = `<tr><th>Holding</th><th class="n">Value</th><th class="n">%</th><th class="n">Today</th><th class="n">Gain</th></tr>` +
  R.top.slice(0, 12).map(c => `<tr><td title="${esc(c.desc)}"><b>${esc(c.symbol)}</b> <span class="muted">${esc(c.desc.slice(0, 22))}</span></td>
  <td class="n">${m(c.value)}</td><td class="n">${c.pct.toFixed(1)}%</td><td class="n ${cls(c.day_pct)}">${pc(c.day_pct)}</td>
  <td class="n ${c.cost_known ? cls(c.value - c.cost) : ""}">${c.cost_known ? m(c.value - c.cost) : "–"}</td></tr>`).join("");

const sgn = x => (x >= 0 ? "+" : "") + m(x);
const shr = x => x != null ? (+x).toLocaleString("en-US", {maximumFractionDigits: 3}) : "";
const posBy = {};
R.positions.forEach(p => (posBy[p.account] ||= []).push(p));
$("#pos").innerHTML = R.accounts.map(a => {
  const rows = posBy[a.name] || [];
  return `<details class="grp"><summary><span class="nm">${esc(a.name)}</span><span class="chip">${TYPE[a.type] || a.type}</span>
   <span class="muted" style="font-size:12.5px">${rows.length} position${rows.length === 1 ? "" : "s"}</span>
   <span class="sr">${m(a.value)} <span class="${cls(a.day_change)}" style="font-size:12.5px">${sgn(a.day_change)}</span></span></summary>
   <div class="tw"><table><tr><th>Symbol</th><th>Description</th><th class="n">Shares</th><th class="n">Price</th><th class="n">Value</th><th class="n">% of acct</th><th class="n">Today</th><th class="n">Gain</th><th>Priced from</th></tr>` +
   rows.map(p => `<tr><td><b>${esc(p.symbol)}</b>${p.note ? ` <span title="${esc(p.note)}">✂️</span>` : ""}</td><td>${esc(p.desc.slice(0, 34))}</td>
    <td class="n">${shr(p.qty)}</td><td class="n">${p.price != null ? "$" + (+p.price).toFixed(2) : ""}</td><td class="n">${m(p.value)}</td>
    <td class="n">${a.value ? (p.value / a.value * 100).toFixed(1) + "%" : ""}</td>
    <td class="n ${cls(p.day_change)}">${p.day_change ? sgn(p.day_change) : ""}</td>
    <td class="n ${p.cost != null ? cls(p.value - p.cost) : ""}">${p.cost != null ? sgn(p.value - p.cost) : ""}</td>
    <td><span class="chip">${esc(p.priced)}</span></td></tr>`).join("") + `</table></div></details>`;
}).join("");

// ── recommendations ──
const P = R.plan || {};
if (!P.accounts) $("#reccard").style.display = "none";
else {
  $("#recsum").innerHTML = `<div class="stats">
   <div><div class="k">Sell</div><b>${m(P.sell_total)}</b></div><div><div class="k">Buy</div><b>${m(P.buy_total)}</b></div>
   <div><div class="k">Est. taxable gain this year</div><b>${m(P.est_gain)}</b> <span class="muted" style="font-size:12px">budget ${m(P.gain_budget)}/yr${P.losses_harvested > 1 ? ` + ${m(P.losses_harvested)} losses harvested` : ""}</span></div></div>`;
  const recRows = rows => `<table><tr><th>Action</th><th>Symbol</th><th class="n">Amount</th><th class="n">≈ Shares</th><th class="n">Taxable gain</th><th>Why</th></tr>` +
    rows.map(r => `<tr><td><span class="act ${r.action.split(" ")[0]}">${esc(r.action)}</span></td><td><b>${esc(r.symbol)}</b></td>
     <td class="n">${m(r.amount)}</td><td class="n">${shr(r.shares)}</td>
     <td class="n ${r.est_gain != null ? (r.est_gain > 0 ? "down" : "up") : ""}">${r.est_gain != null ? sgn(r.est_gain) : ""}</td>
     <td class="why">${esc(r.why)}</td></tr>`).join("") + `</table>`;
  let h = P.accounts.map(a => `<details class="grp" open><summary><span class="nm">${esc(a.name)}</span><span class="chip">${TYPE[a.type] || a.type}</span>
    <span class="muted" style="font-size:12.5px">${a.actions.length} step${a.actions.length === 1 ? "" : "s"}</span>
    <span class="sr">${a.sell ? `<span class="down">sell ${m(a.sell)}</span>` : ""}${a.sell && a.buy ? " · " : ""}${a.buy ? `<span class="up">buy ${m(a.buy)}</span>` : ""}</span></summary>
    <div class="tw">${recRows(a.actions)}</div></details>`).join("");
  if (P.later && P.later.length) h += `<details class="grp"><summary><span class="nm">Trim in later years</span>
    <span class="muted" style="font-size:12.5px">${P.later.length} over-cap stock${P.later.length === 1 ? "" : "s"}, sold a bit each year to spread out the tax</span>
    <span class="sr">${m(P.later.reduce((t, x) => t + x.amount, 0))}</span></summary><div class="tw"><table>
    <tr><th>Symbol</th><th>Account</th><th class="n">Still to sell</th><th>Why</th></tr>` + P.later.map(x => `<tr><td><b>${esc(x.symbol)}</b></td><td>${esc(x.account)}</td>
    <td class="n">${m(x.amount)}</td><td class="why">${esc(x.why)}</td></tr>`).join("") + `</table></div></details>`;
  if (P.hold && P.hold.length) h += `<details class="grp"><summary><span class="nm">Hold for now</span>
    <span class="muted" style="font-size:12.5px">${P.hold.length} position${P.hold.length === 1 ? "" : "s"} outside the strategy, kept to avoid taxes</span>
    <span class="sr">${m(P.hold.reduce((t, x) => t + x.value, 0))}</span></summary><div class="tw"><table>
    <tr><th>Symbol</th><th>Account</th><th class="n">Value</th><th>Why</th></tr>` + P.hold.map(x => `<tr><td><b>${esc(x.symbol)}</b></td><td>${esc(x.account)}</td>
    <td class="n">${m(x.value)}</td><td class="why">${esc(x.why)}</td></tr>`).join("") + `</table></div></details>`;
  $("#rec").innerHTML = h + `<p class="note">From the rules in strategy/targets.yaml (5% cap per stock, yearly gain budget, ${P.cash_buffer_pct}% cash buffer).
   Before selling at a loss, don't buy the same security back within 30 days (wash-sale rule). Amounts use today's prices. Not financial advice.</p>`;
}
document.querySelectorAll("[data-all]").forEach(b => b.onclick = () => {
  const ds = document.querySelectorAll(b.dataset.all + " details"), open = b.textContent.startsWith("Expand");
  ds.forEach(d => d.open = open); b.textContent = open ? "Collapse all" : "Expand all"; });

// ── chart ──
let range = "all";
function draw() {
  const svg = $("#chart"), W = svg.clientWidth || 700, Hh = 260, pl = 64, pr = 12, pt = 10, pb = 24;
  let s = R.series;
  if (range === "ytd") s = s.filter(d => d[0] >= R.day.slice(0, 4) + "-01-01");
  else if (range !== "all") s = s.slice(-(+range + 1));
  if (s.length < 2) { svg.innerHTML = ""; return; }
  const spyMap = new Map(R.spy), s0 = spyMap.get(s[0][0]);
  const spy = s0 ? s.map(d => [d[0], spyMap.has(d[0]) ? spyMap.get(d[0]) / s0 * s[0][1] : null]) : [];
  const vals = s.map(d => d[1]).concat(spy.map(d => d[1]).filter(v => v != null));
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.08 || hi * 0.01; lo -= pad; hi += pad;
  const x = i => pl + i / (s.length - 1) * (W - pl - pr), y = v => pt + (1 - (v - lo) / (hi - lo)) * (Hh - pt - pb);
  const path = arr => arr.map((d, i) => d[1] == null ? "" : `${i && arr[i - 1][1] != null ? "L" : "M"}${x(i).toFixed(1)},${y(d[1]).toFixed(1)}`).join("");
  let g = "";
  for (let k = 0; k <= 4; k++) { const v = lo + (hi - lo) * k / 4;
    g += `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${pl - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${v >= 1e6 ? "$" + (v / 1e6).toFixed(2) + "M" : "$" + Math.round(v / 1e3) + "k"}</text>`; }
  for (const i of [0, Math.floor((s.length - 1) / 2), s.length - 1])
    g += `<text x="${x(i)}" y="${Hh - 6}" text-anchor="${i ? (i === s.length - 1 ? "end" : "middle") : "start"}" font-size="11" fill="var(--muted)">${new Date(s[i][0] + "T12:00").toLocaleDateString(undefined, {month: "short", day: "numeric"})}</text>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${Hh}`);
  svg.innerHTML = g + `<path d="${path(spy)}" fill="none" stroke="var(--spy)" stroke-width="1.5" stroke-dasharray="4 3"/>
   <path d="${path(s)}" fill="none" stroke="var(--c1)" stroke-width="2"/><line id="hx" y1="${pt}" y2="${Hh - pb}" stroke="var(--muted)" stroke-width="1" visibility="hidden"/>`;
  const tip = $("#tip"), hx = svg.querySelector("#hx");
  svg.onmousemove = e => { const r = svg.getBoundingClientRect(), i = Math.round((e.clientX - r.left) / r.width * W - pl) / (W - pl - pr) * (s.length - 1);
    const j = Math.max(0, Math.min(s.length - 1, Math.round(i))); hx.setAttribute("x1", x(j)); hx.setAttribute("x2", x(j)); hx.setAttribute("visibility", "visible");
    const ch = (s[j][1] / s[0][1] - 1) * 100, sp = spy[j] && spy[j][1] ? (spy[j][1] / s[0][1] - 1) * 100 : null;
    tip.style.display = "block"; tip.style.left = Math.min(e.clientX + 12, innerWidth - 190) + "px"; tip.style.top = (e.clientY + 12) + "px";
    tip.innerHTML = `<b>${s[j][0]}</b><br>${m(s[j][1])} <span class="${cls(ch)}">${pc(ch)}</span>${sp != null ? `<br><span class="muted">S&P 500 ${pc(sp)}</span>` : ""}`; };
  svg.onmouseleave = () => { tip.style.display = "none"; hx.setAttribute("visibility", "hidden"); };
}
document.querySelectorAll("#range button").forEach(b => b.onclick = () => {
  document.querySelectorAll("#range button").forEach(x => x.classList.toggle("on", x === b)); range = b.dataset.r; draw(); });
addEventListener("resize", draw); draw();
</script></body></html>
"""


def render(rep: dict, history: pd.DataFrame) -> str:
    data = json.dumps(rep, default=str).replace("</", "<\\/")
    hist = history.to_json(orient="records") if len(history) else "[]"
    return PAGE.replace("__DATA__", data).replace("__HIST__", hist.replace("</", "<\\/"))
