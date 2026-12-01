#!/usr/bin/env python3
"""Turn magic_formula_results.csv into the slim public ranking the site serves.

Only ranks, names, sectors and flags are published, not the raw financials.
Exits with code 1 (and writes nothing) if the run looks incomplete, so the
workflow keeps the previous good ranking instead.

    python web/export_mf.py magic_formula/magic_formula_results.csv data/
"""
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

MIN_ROWS = 800          # a normal run ranks ~1,100 companies; fewer means Yahoo throttled us
COLS = ["Overall Rank", "Ticker", "Company", "Sector", "Flag"]

src, out = Path(sys.argv[1]), Path(sys.argv[2])
if not src.exists():
    sys.exit(f"{src} not found")
df = pd.read_csv(src)
if len(df) < MIN_ROWS:
    sys.exit(f"only {len(df)} companies ranked (< {MIN_ROWS}); keeping previous ranking")
out.mkdir(parents=True, exist_ok=True)
df["Flag"] = df.get("Flag", "").fillna("")
df[COLS].to_csv(out / "mf_ranks.csv", index=False)
(out / "mf_meta.json").write_text(json.dumps({"generated": date.today().isoformat(),
                                              "count": int(len(df))}))
print(f"Exported {len(df)} ranked companies → {out}/mf_ranks.csv")
