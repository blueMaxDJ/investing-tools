// investing-tools web app: runs strategy/rebalance.py in the browser with Pyodide.
// Statement files are written to Pyodide's in-memory filesystem and never leave the page.
"use strict";

const $ = (s) => document.querySelector(s);
const STORE_KEY = "investing-tools.targets.v1";   // only the edited settings, never statements

const SLEEVES = {
  us_core: "US stock index", intl_core: "International stock index", bonds: "Bonds",
  value_quality: "Value + quality (Magic Formula)", momentum: "Momentum",
  trend: "Trend following", options: "Options (cash for puts)",
};
const ALL_SLEEVES = Object.keys(SLEEVES).concat(["cash", "leveraged", "unaligned_stock", "other_fund"]);
const RULES = {
  single_stock_cap_pct: ["Single-stock cap (%)", 0.5],
  sector_cap_pct: ["Sector cap (% of stocks)", 1],
  drift_band_pp: ["Drift band (± points)", 0.5],
  cash_buffer_pct: ["Cash buffer (%)", 0.5],
  annual_gain_budget: ["Yearly taxable-gain budget ($)", 1000],
  mf_top_n: ["Magic Formula: top N counts", 5],
  mf_picks: ["Magic Formula: number of picks", 1],
};
const FUND_KEYS = ["us_core", "intl_core", "bonds", "momentum", "trend", "value_quality_fallback"];

let py = null, glue = null, defaults = null, cfg = null;
let files = [];          // File objects chosen by the user
let pdfReady = null;     // promise: PDF support installed
let last = null;         // last result

// ── tabs ─────────────────────────────────────────────────────────────────────
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  document.querySelectorAll(".tab").forEach((t) => (t.hidden = t.id !== "tab-" + name));
  if (name === "mf") loadMF();
  try { history.replaceState(null, "", name === "rebalance" ? location.pathname : "#" + name); } catch (_) {}
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
if (["#mf", "#guides"].includes(location.hash)) showTab(location.hash.slice(1));

// ── engine ───────────────────────────────────────────────────────────────────
function status(msg, kind = "") { const s = $("#status"); s.textContent = msg; s.className = "status " + kind; }

async function fetchBytes(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ": " + r.status);
  return new Uint8Array(await r.arrayBuffer());
}

async function boot() {
  try {
    py = await loadPyodide();
    await py.loadPackage(["pandas", "pyyaml", "micropip"]);
    await py.runPythonAsync(`
import micropip
await micropip.install(["openpyxl==3.1.5", "xlrd==2.0.1"])
`);
    py.FS.mkdirTree("/app"); py.FS.mkdirTree("/work/uploads");
    for (const f of ["rebalance.py", "targets.yaml", "glue.py"])
      py.FS.writeFile("/app/" + f, await fetchBytes("py/" + f));
    try { py.FS.writeFile("/app/mf_ranks.csv", await fetchBytes("data/mf_ranks.csv")); }
    catch (_) { /* no screener results published yet: plan falls back to a value ETF */ }
    py.runPython("import sys; sys.path.insert(0, '/app')");
    glue = py.pyimport("glue");
    defaults = JSON.parse(glue.default_targets());
    cfg = loadSaved() || structuredClone(defaults);
    renderTargets();
    status("Ready.", "ok");
    updateRunButton();
  } catch (e) {
    console.error(e);
    status("Couldn't start the Python engine: " + e.message + ". Try reloading the page.", "err");
  }
}

function ensurePdf() {
  if (!pdfReady) {
    pdfReady = py.loadPackage(["pillow", "cryptography"]).then(() => py.runPythonAsync(`
import micropip
await micropip.install(["pdfminer.six==20260107", "charset-normalizer"])
await micropip.install("pdfplumber==0.11.10", deps=False)   # skip pypdfium2 (images only)
`));
  }
  return pdfReady;
}

// ── files ────────────────────────────────────────────────────────────────────
const OK_EXT = /\.(csv|txt|xlsx|xlsm|xls|pdf)$/i;
function addFiles(list) {
  for (const f of list) {
    if (!OK_EXT.test(f.name)) { alert(`${f.name}: only CSV, Excel and PDF files are supported.`); continue; }
    files = files.filter((x) => x.name !== f.name).concat([f]);
  }
  renderFiles();
}
function renderFiles() {
  const ul = $("#file-list"); ul.innerHTML = "";
  files.forEach((f, i) => {
    const li = document.createElement("li");
    li.textContent = `${f.name}  ·  ${(f.size / 1024).toFixed(0)} KB `;
    const x = document.createElement("button");
    x.className = "link"; x.textContent = "remove"; x.setAttribute("aria-label", "Remove " + f.name);
    x.onclick = () => { files.splice(i, 1); renderFiles(); };
    li.appendChild(x); ul.appendChild(li);
  });
  updateRunButton();
}
function updateRunButton() { $("#run").disabled = !(glue && files.length); }

const drop = $("#drop");
$("#files").addEventListener("change", (e) => { addFiles(e.target.files); e.target.value = ""; });
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#files").click(); } });

$("#try-sample").addEventListener("click", async () => {
  const names = ["etrade_like.csv", "schwab_like.xlsx", "fidelity_like.pdf"];
  const got = await Promise.all(names.map(async (n) =>
    new File([await fetchBytes("samples/" + n)], n, { lastModified: Date.now() })));
  files = []; addFiles(got);
});

// ── targets editor ───────────────────────────────────────────────────────────
function loadSaved() {
  try { const s = localStorage.getItem(STORE_KEY); return s ? JSON.parse(s) : null; } catch (_) { return null; }
}
function save() { try { localStorage.setItem(STORE_KEY, JSON.stringify(cfg)); } catch (_) {} }

function numInput(value, step, onchange) {
  const i = document.createElement("input");
  i.type = "number"; i.step = step; i.min = 0; i.value = value;
  i.addEventListener("input", () => { const v = parseFloat(i.value); if (!isNaN(v)) { onchange(v); save(); } });
  return i;
}
function field(label, input) {
  const l = document.createElement("label"); l.append(label, input); return l;
}

function renderTargets() {
  const box = $("#targets-form"); box.innerHTML = "";
  cfg.weights ||= {}; cfg.rules ||= {}; cfg.funds ||= {}; cfg.overrides ||= {};

  const w = document.createElement("fieldset");
  w.innerHTML = "<legend>Target weights (%)</legend>";
  const sum = document.createElement("p"); sum.className = "muted";
  const updSum = () => {
    const s = Object.keys(SLEEVES).reduce((a, k) => a + (+cfg.weights[k] || 0), 0);
    sum.textContent = `Total ${s.toFixed(1)}%` + (Math.abs(s - 100) > 0.05 ? " (weights are scaled to 100%)" : "");
  };
  for (const k in SLEEVES)
    w.appendChild(field(SLEEVES[k], numInput(cfg.weights[k] ?? 0, 0.5, (v) => { cfg.weights[k] = v; updSum(); })));
  w.appendChild(sum); updSum();

  const r = document.createElement("fieldset");
  r.innerHTML = "<legend>Rules</legend>";
  for (const k in RULES)
    r.appendChild(field(RULES[k][0], numInput(cfg.rules[k] ?? 0, RULES[k][1], (v) => (cfg.rules[k] = v))));
  const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = !!cfg.rules.sell_leveraged_now;
  cb.addEventListener("change", () => { cfg.rules.sell_leveraged_now = cb.checked; save(); });
  const cbl = field("Sell leveraged ETFs now, ignoring the gain budget", cb); cbl.className = "check";
  r.appendChild(cbl);

  const f = document.createElement("fieldset");
  f.innerHTML = "<legend>Fund to buy for each sleeve</legend>";
  for (const k of FUND_KEYS) {
    const i = document.createElement("input"); i.type = "text"; i.value = cfg.funds[k] || ""; i.maxLength = 10;
    i.addEventListener("input", () => { cfg.funds[k] = i.value.trim().toUpperCase(); save(); });
    f.appendChild(field(k === "value_quality_fallback" ? "Value ETF (fallback)" : SLEEVES[k], i));
  }

  const o = document.createElement("fieldset"); o.className = "wide";
  o.innerHTML = "<legend>Overrides: force a ticker into a sleeve, one per line</legend>";
  const ta = document.createElement("textarea"); ta.rows = 3; ta.spellcheck = false;
  ta.placeholder = "QQQ: us_core\nBRK-B: unaligned_stock";
  ta.value = Object.entries(cfg.overrides).map(([k, v]) => `${k}: ${v}`).join("\n");
  const err = document.createElement("p"); err.className = "muted";
  ta.addEventListener("input", () => {
    const out = {}, bad = [];
    ta.value.split("\n").forEach((line) => {
      const m = line.match(/^\s*([A-Za-z0-9.\-]+)\s*:\s*([a-z_]+)\s*$/);
      if (m && ALL_SLEEVES.includes(m[2])) out[m[1].toUpperCase()] = m[2];
      else if (line.trim()) bad.push(line.trim());
    });
    cfg.overrides = out; save();
    err.textContent = bad.length ? `Ignored: ${bad.join(", ")}. Valid sleeves: ${ALL_SLEEVES.join(", ")}` : "";
  });
  o.append(ta, err);

  box.append(w, r, f, o);
}

$("#reset-targets").addEventListener("click", () => {
  cfg = structuredClone(defaults);
  try { localStorage.removeItem(STORE_KEY); } catch (_) {}
  renderTargets();
});
$("#download-targets").addEventListener("click", () => {
  if (glue) download("targets.yaml", glue.targets_yaml(JSON.stringify(cfg)), "text/yaml");
});

// ── run ──────────────────────────────────────────────────────────────────────
const money = (x) => (x < 0 ? "-$" : "$") + Math.abs(Math.round(x)).toLocaleString("en-US");

$("#run").addEventListener("click", async () => {
  const btn = $("#run"); btn.disabled = true;
  try {
    if (files.some((f) => /\.pdf$/i.test(f.name))) {
      status("Loading PDF support… (one-time, ~10 seconds)");
      await ensurePdf();
    }
    status("Reading statements…");
    glue.clear_uploads();
    for (const f of files) {
      const path = "/work/uploads/" + f.name.replace(/[\/\\]/g, "_");
      py.FS.writeFile(path, new Uint8Array(await f.arrayBuffer()));
      // keep the file's own date, so stale statements are flagged
      try { py.FS.utime(path, f.lastModified, f.lastModified); } catch (_) {}
    }
    await new Promise((r) => setTimeout(r, 20));   // let the status repaint
    const res = JSON.parse(glue.run(JSON.stringify(cfg), $("#mode").value, +$("#add-cash").value || 0));
    glue.clear_uploads();                          // drop the copies from memory
    if (!res.ok) {
      status("Couldn't find a positions table. " + res.log.trim().split("\n").filter(Boolean).join(" "), "err");
      $("#result").hidden = true;
      return;
    }
    last = res;
    showResult(res);
    const skipped = res.log.split("\n").filter((l) => l.startsWith("✗")).map((l) => l.slice(1).trim());
    const warn = res.unreconciled || skipped.length;
    status("Done." + (res.unreconciled ? " A statement didn't add up. See section 1." : "")
           + (skipped.length ? " Skipped: " + skipped.join("; ") : ""), warn ? "warn" : "ok");
  } catch (e) {
    console.error(e);
    status("Something went wrong: " + String(e.message || e).split("\n").slice(-2).join(" "), "err");
  } finally {
    updateRunButton();
  }
});

function showResult(r) {
  const tiles = [
    ["Portfolio value", money(r.total)],
    ["Sells this year", `${r.n_sells} · ${money(r.sell_amt)}`],
    ["Buys this year", `${r.n_buys} · ${money(r.buy_amt)}`],
    ["Est. taxable gain", money(r.gain)],
  ];
  $("#tiles").innerHTML = "";
  for (const [k, v] of tiles) {
    const d = document.createElement("div"); d.className = "tile";
    const a = document.createElement("span"); a.textContent = k;
    const b = document.createElement("strong"); b.textContent = v;
    d.append(a, b); $("#tiles").appendChild(d);
  }
  // statement text ends up in the report → sanitise before showing it
  $("#report").innerHTML = DOMPurify.sanitize(marked.parse(r.md));
  $("#report").querySelectorAll("table").forEach((t) => {
    const w = document.createElement("div"); w.className = "table-wrap";
    t.replaceWith(w); w.appendChild(t);
  });
  $("#result").hidden = false;
  $("#result").scrollIntoView({ behavior: "smooth", block: "start" });
}

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a"); a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("#dl-plan").addEventListener("click", () => last && download(last.plan_name, last.md, "text/markdown"));
$("#dl-trades").addEventListener("click", () => last && download(last.trades_name, last.csv, "text/csv"));
$("#print").addEventListener("click", () => window.print());

// ── Magic Formula tab ────────────────────────────────────────────────────────
let mfLoaded = false;
function parseCSV(text) {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(cur); cur = ""; }
    else if (c === "\n") { row.push(cur.replace(/\r$/, "")); rows.push(row); row = []; cur = ""; }
    else cur += c;
  }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  return rows;
}
async function loadMF() {
  if (mfLoaded) return; mfLoaded = true;
  try {
    const [csv, meta] = await Promise.all([
      fetch("data/mf_ranks.csv").then((r) => { if (!r.ok) throw 0; return r.text(); }),
      fetch("data/mf_meta.json").then((r) => (r.ok ? r.json() : {})).catch(() => ({})),
    ]);
    const rows = parseCSV(csv.trim()); const head = rows.shift();
    const N = 100;
    $("#mf-meta").textContent = `Top ${Math.min(N, rows.length)} of ${rows.length} ranked companies` +
      (meta.generated ? ` · updated ${meta.generated}` : "") + ". Refreshed weekly from public data.";
    const t = $("#mf-table");
    const th = document.createElement("tr");
    head.forEach((h) => { const c = document.createElement("th"); c.textContent = h; th.appendChild(c); });
    t.appendChild(th);
    rows.slice(0, N).forEach((r) => {
      const tr = document.createElement("tr");
      r.forEach((v) => { const c = document.createElement("td"); c.textContent = v; tr.appendChild(c); });
      t.appendChild(tr);
    });
  } catch (_) {
    $("#mf-meta").textContent = "No published ranking yet. It's generated weekly by a scheduled job. "
      + "You can also run magic_formula.py on your own computer.";
  }
}

boot();
