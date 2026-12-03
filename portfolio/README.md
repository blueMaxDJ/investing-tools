# Portfolio tracker

One view of **every account you own** (brokerage, 401(k)s, IRAs, Roth, HSA), re-priced every weekday, with a health check and a dashboard. It runs on your own computer.

```bash
# 1. Sync: give it ALL your current statements (CSV / Excel / PDF), one or many per institution
python portfolio/tracker.py sync ~/statements/*.pdf ~/statements/*.csv

# 2. Daily refresh, automatically every weekday at 17:30 (runs later if the computer was off)
portfolio/schedule.sh install            # or: python portfolio/tracker.py update

# 3. Look
python portfolio/tracker.py open         # dashboard in your browser
python portfolio/tracker.py accounts     # accounts, types, statement dates
```

After you trade, deposit or rebalance, run `sync` again with all your statements. It **replaces** the holdings. Use `sync --merge file.pdf` to update just the accounts in that file.

## What the health check looks at

| Area | Checks |
|---|---|
| Concentration | Largest company (share classes combined, across all accounts), positions over the 5% cap, top-5 share, sector weight |
| Diversification | US / international / bonds / cash / alternatives mix (blended funds looked through), international share of stocks, cash drag |
| Risk | Volatility, beta and worst drop of today's holdings over the past year vs the S&P 500; leveraged ETFs |
| Costs & income | Value-weighted fund expense ratio and $ per year, funds above 0.5%, estimated dividend income |
| Tax | Taxable vs tax-deferred vs Roth split, unrealized gains, tax-loss harvesting candidates, high-yield funds sitting in taxable accounts |
| Strategy | Drift of each sleeve vs [`../strategy/targets.yaml`](../strategy/targets.yaml) |
| Data | Statement age, statements that don't add up, holdings that can't be priced |

The score starts at 100 and loses 12 points per red item and 5 per yellow one. It's a quick signal, not a grade.

Returns shown are for **the holdings you have today, as if held for the whole period**, so deposits and trades don't distort them. Real day-by-day totals build up in `history.csv` from the first sync.

## Settings: `config.yaml` in the data folder

- `accounts`: rename an account or fix its tax type (`taxable`, `tax_deferred`, `roth`, `hsa`).
- `proxies`: 401(k) funds often have no market ticker (collective trusts). Map them to a ticker that tracks the same index and they move with it daily, e.g. `"VANGUARD TARGET RETIREMENT 2050 TRUST": VFIFX`.
- `notify`: daily message by Telegram bot or email. See [`notify.py`](notify.py). Off by default.

## Privacy

- Data lives in `~/.local/share/investing-tools/portfolio/` (or `$PORTFOLIO_HOME`), **outside the repo**, readable only by you. Statements themselves are not copied there, only the parsed holdings.
- The only network calls go to Yahoo Finance, and they send **ticker symbols only**.
- The dashboard is a single local HTML file that loads nothing from the internet.
- Notifications send a short summary (totals, moves, warnings) to the service you configure, and only when you configure one.

## Tests

```bash
python portfolio/tests/test_tracker.py     # offline: synthetic statements + fake prices
```
