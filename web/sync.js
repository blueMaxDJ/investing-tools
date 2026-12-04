// Send holdings to the private data repo, encrypted (see sync.html).
// Statements are parsed here with portfolio/tracker.py running in Pyodide; only the
// parsed holdings are encrypted (seal.js) and uploaded to inbox/ of the private repo.
"use strict";

const $ = (s) => document.querySelector(s);
const REPO_KEY = "investing-tools.data-repo";      // the repo name only; never the token
const TOKEN_KEY = "investing-tools.gh-token";      // sessionStorage: gone when the tab closes
const OK_EXT = /\.(csv|txt|xlsx|xlsm|xls|pdf)$/i;
const money = (x) => (x < 0 ? "-$" : "$") + Math.abs(Math.round(x)).toLocaleString("en-US");
let py = null, glue = null, pdfReady = null, files = [];

function status(msg, kind = "", link = null) {
  const s = $("#status"); s.textContent = msg; s.className = "status " + kind;
  if (link) {
    const a = document.createElement("a");
    a.href = link; a.textContent = " Watch the run"; a.target = "_blank"; a.rel = "noopener";
    s.appendChild(a);
  }
}
function updateButton() { $("#gh-send").disabled = !(glue && files.length); }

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
    for (const f of ["rebalance.py", "targets.yaml", "glue.py", "tracker.py", "market.py"])
      py.FS.writeFile("/app/" + f, await fetchBytes("py/" + f));
    py.runPython("import sys; sys.path.insert(0, '/app')");
    glue = py.pyimport("glue");
    status("Ready.", "ok");
    updateButton();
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
  updateButton();
}
const drop = $("#drop");
$("#files").addEventListener("change", (e) => { addFiles(e.target.files); e.target.value = ""; });
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#files").click(); } });
["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

// ── GitHub ───────────────────────────────────────────────────────────────────
try {
  $("#gh-repo").value = localStorage.getItem(REPO_KEY) || "";
  $("#gh-token").value = sessionStorage.getItem(TOKEN_KEY) || "";
} catch (_) {}

async function gh(token, path, opts = {}) {
  const r = await fetch("https://api.github.com/" + path, {
    ...opts,
    headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               ...(opts.body ? { "Content-Type": "application/json" } : {}) },
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).message || msg; } catch (_) {}
    if (r.status === 404) msg = "repo or file not found (check the name, and that the token can access this repo)";
    if (r.status === 401) msg = "the token was rejected (expired or mistyped?)";
    if (r.status === 403) msg = "the token can't write here (Contents: Read and write?)";
    throw new Error("GitHub: " + msg);
  }
  return r.json();
}

$("#gh-send").addEventListener("click", async () => {
  const repo = $("#gh-repo").value.trim().replace(/^https:\/\/github\.com\//, "").replace(/\/$/, "");
  const token = $("#gh-token").value.trim();
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) return status("Enter the repo as owner/name.", "err");
  if (!token) return status("Paste an access token (see “How to make the access token”).", "err");
  try { localStorage.setItem(REPO_KEY, repo); sessionStorage.setItem(TOKEN_KEY, token); } catch (_) {}
  const btn = $("#gh-send"); btn.disabled = true;
  try {
    status("Checking the repo…");
    const info = await gh(token, `repos/${repo}`);
    if (!info.private) throw new Error(`${repo} is public. Holdings are only sent to a private repo.`);
    const keyFile = await gh(token, `repos/${repo}/contents/public_key.pem`);
    const pubPem = new TextDecoder().decode(Seal.unb64(keyFile.content));

    if (files.some((f) => /\.pdf$/i.test(f.name))) {
      status("Loading PDF support… (one-time, ~10 seconds)");
      await ensurePdf();
    }
    status("Reading statements…");
    glue.clear_uploads();
    for (const f of files) {
      const path = "/work/uploads/" + f.name.replace(/[\/\\]/g, "_");
      py.FS.writeFile(path, new Uint8Array(await f.arrayBuffer()));
      try { py.FS.utime(path, f.lastModified, f.lastModified); } catch (_) {}
    }
    await new Promise((r) => setTimeout(r, 20));   // let the status repaint
    const res = JSON.parse(glue.accounts_json());
    glue.clear_uploads();                          // drop the copies from memory
    const n = Object.keys(res.accounts).length;
    if (!n) throw new Error("No accounts found in these files. " + res.skipped.join("; "));
    const merge = $("#gh-merge").checked;
    const lines = res.summary.map((a) => `  ${a.name}  ${money(a.total)}  (as of ${a.as_of})`
                                     + (a.reconciled === false ? "  ⚠ doesn't add up" : ""));
    const ok = confirm(`Send ${n} account(s) to ${repo}, encrypted?\n\n${lines.join("\n")}\n\n`
      + (merge ? "Other accounts in the repo are kept." : "These REPLACE all accounts in the repo.")
      + (res.skipped.length ? `\n\nSkipped: ${res.skipped.join("; ")}` : ""));
    if (!ok) return status("Not sent.");

    status("Encrypting and sending…");
    const blob = await Seal.sealForRepo(pubPem, {
      v: 1, mode: merge ? "merge" : "replace", sent_at: new Date().toISOString().slice(0, 19),
      accounts: res.accounts,
    });
    const stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 14);
    const rand = Array.from(crypto.getRandomValues(new Uint8Array(3)), (b) => b.toString(16).padStart(2, "0")).join("");
    await gh(token, `repos/${repo}/contents/inbox/${stamp}-web-${rand}.json.enc`, {
      method: "PUT",
      body: JSON.stringify({ message: "Holdings upload (encrypted)", content: btoa(blob) }),
    });
    status(`Sent ${n} account(s), encrypted. Your repo's job runs now and sends the update.`,
           "ok", `https://github.com/${repo}/actions`);
  } catch (e) {
    console.error(e);
    status(String(e.message || e).split("\n").slice(-2).join(" "), "err");
  } finally {
    updateButton();
  }
});

boot();
