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

## Recommendations

The dashboard runs the rebalancer's tax-aware plan (`strategy/targets.yaml`) on all accounts at
today's prices and shows the steps **per account**:

- Money stays where it is: each account spends its own cash and sale proceeds.
- Asset location: bonds and trend funds go to tax-deferred accounts, fast growers to Roth,
  broad index funds to taxable. If bonds would otherwise be bought in a taxable account while
  an IRA holds a stock index fund, it suggests a swap (no tax on sales inside the IRA).
- 401(k)/403(b)/457 plans only buy funds they already hold.
- Taxable sales stay within the yearly gain budget; the rest of an over-cap position is listed
  under "Trim in later years".

Supported statements include E*TRADE / Morgan Stanley, Fidelity Investment Reports (several
accounts in one PDF), Gusto 401(k) quarterly statements, and CSV / Excel exports.

## Settings: `config.yaml` in the data folder

- `accounts`: rename an account or fix its tax type (`taxable`, `tax_deferred`, `roth`, `hsa`).
- `proxies`: 401(k) funds often have no market ticker (collective trusts). Map them to a ticker that tracks the same index and they move with it daily, e.g. `"VANGUARD TARGET RETIREMENT 2050 TRUST": VFIFX`.
- `notify`: daily Telegram message or email. Off until you set it up (below).

## Daily Telegram message

```bash
python portfolio/tracker.py telegram-setup   # paste your bot token, press Start in the bot, done
python portfolio/tracker.py notify-test      # send the latest report again
```

1. In Telegram, message **@BotFather**, send `/newbot`, choose a name and a username ending in
   `bot`. It replies with a token like `123456789:AAF…`.
2. Run `telegram-setup` and paste the token (input is hidden). It is kept in
   `secrets/telegram_token` in the data folder (readable only by you).
3. Open your new bot in Telegram and press **Start**. The setup finds your chat ID by itself and
   sends a test message.

Each weekday run then sends the summary, health checks and recommendations, plus the
interactive dashboard as a file. Telegram bot chats are not end-to-end encrypted.

## Daily email

```bash
python portfolio/tracker.py email-setup    # asks for your address and an app password, sends a test
python portfolio/tracker.py notify-test    # send the latest report again
```

Every weekday run then emails a summary (total, today's change, accounts, health checks,
recommendations) with the interactive dashboard attached. Gmail and Google Workspace need an
[app password](https://myaccount.google.com/apppasswords) (2-Step Verification must be on).
The password is kept in `secrets/smtp_password` in the data folder (readable only by you), never
in `config.yaml` or the repo. Outlook / Microsoft 365, iCloud, Yahoo and Fastmail work too.

## Privacy

- Data lives in `~/.local/share/investing-tools/portfolio/` (or `$PORTFOLIO_HOME`), **outside the repo**, readable only by you. Statements themselves are not copied there, only the parsed holdings.
- The only network calls go to Yahoo Finance, and they send **ticker symbols only**.
- The dashboard is a single local HTML file that loads nothing from the internet.
- Notifications send a short summary (totals, moves, warnings) to the service you configure, and only when you configure one.

## Tests

```bash
python portfolio/tests/test_tracker.py     # offline: synthetic statements + fake prices
```
