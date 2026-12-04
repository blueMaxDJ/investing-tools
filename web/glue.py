"""Bridge between the web page and strategy/rebalance.py (runs inside Pyodide).

The page writes uploaded statements to /work/uploads and calls run(); this
calls rebalance.main() exactly like the command line does, so the web app and
the CLI share one code path.
"""
import contextlib
import glob
import io
import json
import os
import shutil
import sys

import yaml

sys.path.insert(0, "/app")
import rebalance  # noqa: E402

UPLOADS = "/work/uploads"
OUT = "/work/out"
TARGETS = "/work/targets.yaml"


def default_targets() -> str:
    with open("/app/targets.yaml") as f:
        return json.dumps(yaml.safe_load(f))


def targets_yaml(cfg_json: str) -> str:
    return yaml.safe_dump(json.loads(cfg_json), sort_keys=False)


def clear_uploads():
    shutil.rmtree(UPLOADS, ignore_errors=True)
    os.makedirs(UPLOADS, exist_ok=True)


def accounts_json() -> str:
    """Holdings per account from the uploaded statements, read by the portfolio
    tracker's own code (portfolio/tracker.py), for "Send to my private repo"."""
    os.environ.setdefault("PORTFOLIO_HOME", "/work/home")
    from pathlib import Path
    import tracker
    files = [Path(f) for f in sorted(glob.glob(f"{UPLOADS}/*"))]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        accounts, report = tracker.read_statements(files)
    summary = [{"name": tracker.short_name(a["institution"], a["label"]), "key": k,
                "as_of": a["as_of"], "total": sum(h["value"] for h in a["holdings"]),
                "reconciled": a["reconciled"]} for k, a in accounts.items()]
    skipped = [f"{n}: {why}" for n, k, why in report if k is None]
    return json.dumps({"accounts": accounts, "summary": summary, "skipped": skipped},
                      default=str)


def run(cfg_json: str, mode: str, add_cash: float) -> str:
    with open(TARGETS, "w") as f:
        f.write(targets_yaml(cfg_json))
    shutil.rmtree(OUT, ignore_errors=True)
    files = sorted(glob.glob(f"{UPLOADS}/*"))
    argv = files + ["--targets", TARGETS, "--mf-results", "/app/mf_ranks.csv",
                    "--mode", mode, "--add-cash", str(float(add_cash or 0)),
                    "--out-dir", OUT]
    buf = io.StringIO()
    ok = True
    with contextlib.redirect_stdout(buf):
        try:
            rebalance.main(argv)
        except SystemExit:
            ok = False
    plan = glob.glob(f"{OUT}/plan_*.md")
    trades = glob.glob(f"{OUT}/trades_*.csv")
    if not (ok and plan):
        return json.dumps({"ok": False, "log": buf.getvalue()})
    with open(plan[0]) as f:
        md = f.read()
    with open(trades[0]) as f:
        csv_text = f.read()
    import pandas as pd
    t = pd.read_csv(io.StringIO(csv_text))
    sells = t[t.action == "SELL"]
    buys = t[t.action == "BUY"]
    total = float(md.split("Portfolio value: **")[1].split("**")[0]
                  .replace("$", "").replace(",", "").replace("-", ""))
    return json.dumps({
        "ok": True, "log": buf.getvalue(), "md": md, "csv": csv_text,
        "plan_name": os.path.basename(plan[0]), "trades_name": os.path.basename(trades[0]),
        "total": total,
        "n_sells": int(len(sells)), "sell_amt": float(sells.amount.sum()),
        "n_buys": int(len(buys)), "buy_amt": float(buys.amount.sum()),
        "gain": float(sells.est_gain.fillna(0).sum()),
        "unreconciled": "❌ **mismatch**" in md,
    })
