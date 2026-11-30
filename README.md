# investing-tools

Personal-finance tools that run **entirely on your own computer**. Your statements and holdings never leave your machine.

| Folder | What it is |
|---|---|
| [`magic_formula/`](magic_formula/) | Screener for Joel Greenblatt's *Magic Formula* (high return on capital + high earnings yield) across ~3,000 US stocks |
| [`strategy/`](strategy/) | A maths-first investment strategy ([`quant_strategy_plan.md`](strategy/quant_strategy_plan.md)) and `rebalance.py`, which reads your brokerage statements (CSV / Excel / PDF) and builds a tax-aware plan to align your portfolio with it |
| [`options/`](options/) | Plain-English guides: [how option strategies work](options/options_strategies.md) and [a framework for covered calls and cash-secured puts](options/options_framework.md) |

## Install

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

## Privacy

- `rebalance.py` reads statements locally and writes reports to `strategy/output/`, which is git-ignored.
- Network calls: the screener downloads public market data from Yahoo Finance and (optionally) SEC EDGAR. `rebalance.py` only goes online with `--refresh-prices` / `--lookup`, and then sends **ticker symbols only**.
- SEC EDGAR asks for a contact address. Set your own with `export SEC_CONTACT="you@example.com"`. Nothing is hard-coded.

## Disclaimer

For education only. **Not financial, investment, or tax advice.** Data from free sources can be wrong or stale. Check everything before trading, and consider a licensed professional.

## License

[MIT](LICENSE)
