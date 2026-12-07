# investing-tools

Personal-finance tools that run **entirely on your own computer**. Your statements and holdings never leave your machine.

| Folder | What it is |
|---|---|
| [`magic_formula/`](magic_formula/) | Screener for Joel Greenblatt's *Magic Formula* (high return on capital + high earnings yield) across ~3,000 US stocks |
| [`strategy/`](strategy/) | A maths-first investment strategy ([`quant_strategy_plan.md`](strategy/quant_strategy_plan.md)) and `rebalance.py`, which reads your brokerage statements (CSV / Excel / PDF) and builds a tax-aware plan to align your portfolio with it |
| [`portfolio/`](portfolio/) | Tracker for all your accounts (401k, IRA, Roth, brokerage): sync statements, re-price daily, health check, local dashboard, optional daily Telegram/email with the top 5 news for your holdings, also run from a private encrypted GitHub repo ([getting started guide](GETTING_STARTED.md)) |
| [`valuation/`](valuation/) | Story-driven valuation in the style of Aswath Damodaran: write a company's story, turn it into pessimistic / base / optimistic numbers, and get a value range per share vs today's price, checked against Damodaran's industry data |
| [`options/`](options/) | Plain-English guides: [how option strategies work](options/options_strategies.md) and [a framework for covered calls and cash-secured puts](options/options_framework.md) |

**Want the daily report for your own accounts? Start with the [Getting Started guide](GETTING_STARTED.md).**

## Use it in your browser

**https://bluemaxdj.github.io/investing-tools/**

Drop in your brokerage statements and get a plan, with no install. The page runs the same `rebalance.py` inside your browser (via [Pyodide](https://pyodide.org)), so your files are **never uploaded**: there is no server, and the page's security policy stops it from sending data to any other site. It also shows the latest Magic Formula ranking (refreshed weekly) and the guides.

## Install (command line)

```bash
git clone https://github.com/blueMaxDJ/investing-tools.git
cd investing-tools
python3 -m pip install -r requirements.txt
```

## Quick start

```bash
# 1. Rank stocks with the Magic Formula (takes ~20–30 min; writes magic_formula_results.csv)
cd magic_formula && python magic_formula.py --top 30

# 2. Build a plan from your own brokerage export(s)
cd ../strategy && python rebalance.py ~/path/to/your_statement.csv
```

See each folder's README / docs for details.

## Website development

```bash
web/build.sh                              # assemble the site into _site/
python3 -m http.server -d _site 8000      # open http://localhost:8000
```

`.github/workflows/pages.yml` publishes the site on every push to `main`. Every Sunday it also re-runs the screener and publishes only rank, ticker, company, sector and flag (`web/export_mf.py`). Run it by hand from the Actions tab (“Website” → *Run workflow*).

## Privacy

- `rebalance.py` reads statements locally and writes reports to `strategy/output/`, which is git-ignored.
- The website is static (GitHub Pages). Statements are read inside your browser tab and discarded after each run. Only your edited target settings are remembered, in your own browser.
- Network calls: the screener downloads public market data from Yahoo Finance and (optionally) SEC EDGAR. `rebalance.py` only goes online with `--refresh-prices` / `--lookup`, and then sends **ticker symbols only**.
- `valuation/value.py` sends the ticker to Yahoo Finance and downloads Damodaran's public data files. Your stories stay in `~/.local/share/investing-tools/valuations/`, outside the repo.
- SEC EDGAR asks for a contact address. Set your own with `export SEC_CONTACT="you@example.com"`. Nothing is hard-coded.

## Disclaimer

For education only. **Not financial, investment, or tax advice.** Data from free sources can be wrong or stale. Check everything before trading, and consider a licensed professional.

## License

[MIT](LICENSE)
