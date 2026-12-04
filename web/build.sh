#!/usr/bin/env bash
# Assemble the static site into _site/ (used by the Pages workflow and for local testing).
# The page loads strategy/rebalance.py directly, so the web app and the CLI never drift apart.
#
#   web/build.sh                 # build
#   python3 -m http.server -d _site 8000   # preview at http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf _site
mkdir -p _site/py _site/docs _site/samples _site/data
cp web/index.html web/guide.html web/sync.html web/app.js web/seal.js web/sync.js web/guide.js web/style.css _site/
cp strategy/rebalance.py strategy/targets.yaml web/glue.py portfolio/tracker.py portfolio/market.py _site/py/
cp strategy/quant_strategy_plan.md options/options_strategies.md options/options_framework.md _site/docs/
cp strategy/tests/fixtures/* _site/samples/
# Magic Formula ranking (optional): produced by web/export_mf.py
if [ -f data/mf_ranks.csv ]; then cp data/mf_ranks.csv data/mf_meta.json _site/data/; fi
touch _site/.nojekyll
echo "Built _site/ ($(find _site -type f | wc -l) files)"
