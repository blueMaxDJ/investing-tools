# Strategy alignment tool

`rebalance.py` reads your brokerage statements and builds a plan to move your portfolio towards the allocation in [`quant_strategy_plan.md`](quant_strategy_plan.md).

## Quick start

No install needed: use the browser version at **https://bluemaxdj.github.io/investing-tools/**. It runs this same script locally in your browser. The command line adds `--refresh-prices` and `--lookup`.

```bash
cd strategy
python rebalance.py statement.csv                                      # one account
python rebalance.py brokerage.csv roth_ira.xlsx 401k.pdf               # several accounts
python rebalance.py brokerage.csv --add-cash 25000                     # include new money
python rebalance.py brokerage.csv --gain-budget 15000                  # stricter tax limit
python rebalance.py brokerage.csv --mode full                          # ignore taxes
python rebalance.py brokerage.csv --refresh-prices --lookup            # live prices + sectors
```

Output goes to `strategy/output/`:
- `plan_<date>.md`: full report (allocation, rule checks, trades, multi-year schedule)
- `trades_<date>.csv`: trade list

## What it does

1. **Reads** CSV, XLSX/XLS, and PDF position statements. Finds the positions table even when it sits below summary blocks.
2. **Reconciles** each file: the positions must add up to the statement's own total (±$1). A ❌ means don't trust that account's numbers; export it as CSV instead. PDFs are best-effort.
3. **Classifies** every holding into a sleeve: US index, international, bonds, Magic Formula (top 50 of `../magic_formula/magic_formula_results.csv`, no ONE-OFF? flag), momentum, trend, options, cash, leveraged ETFs, single stocks outside the strategy, unmapped funds.
4. **Checks rules**: 5% single-stock cap (share classes like GOOG/GOOGL combined), 25% sector cap, ±5-point drift band, leveraged ETFs, stale prices.
5. **Plans trades.** The default **tax-aware** mode:
   - uses cash and new money first
   - sells losing positions outside the strategy (harvesting tax losses)
   - spends a **yearly realized-gain budget** (default $30,000, plus any harvested losses) on leveraged ETFs first, then the biggest over-cap stocks
   - holds other profitable positions and shows a multi-year schedule
   - treats IRA / Roth / 401(k) / HSA accounts as tax-free (sells there cost nothing)

## Settings

Edit [`targets.yaml`](targets.yaml): target weights, caps, gain budget, which fund to buy per sleeve, and `overrides` to force a ticker into a sleeve.

## Privacy

Everything runs locally. Only `--refresh-prices` and `--lookup` contact Yahoo Finance, and they send **ticker symbols only** (no quantities or account details). Account numbers are masked to the last 4 digits in reports.

## Limits

- Statements don't include purchase dates, so short-term vs long-term gains can't be told apart. Check lots at your broker before selling.
- Gains are estimated with average cost; picking specific lots can lower them.
- Mind the wash-sale rule after selling at a loss.
- Not financial advice. Review every trade before placing it.

## Tests

```bash
python tests/test_rebalance.py     # synthetic E*TRADE CSV, Schwab XLSX, Fidelity PDF
```
