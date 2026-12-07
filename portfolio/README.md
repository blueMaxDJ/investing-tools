# Portfolio tracker

One view of **every account you own** (brokerage, 401(k)s, IRAs, Roth, HSA), re-priced every weekday, with a health check and a dashboard. It runs on your own computer, or on GitHub from a private, encrypted repo.

**New here? Follow the step-by-step [Getting Started guide](../GETTING_STARTED.md).**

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

Each weekday run then sends the summary, health checks, recommendations, top 5 news and analyst targets, plus the
interactive dashboard as a file. Telegram bot chats are not end-to-end encrypted.

## Daily email

```bash
python portfolio/tracker.py email-setup    # asks for your address and an app password, sends a test
python portfolio/tracker.py notify-test    # send the latest report again
```

Every weekday run then emails a summary (total, today's change, accounts, health checks,
recommendations, [top 5 news](#top-5-news-in-each-email), [analyst price targets](#analyst-price-targets-in-each-email))
with the interactive dashboard attached. Gmail and Google Workspace need an
[app password](https://myaccount.google.com/apppasswords) (2-Step Verification must be on).
The password is kept in `secrets/smtp_password` in the data folder (readable only by you), never
in `config.yaml` or the repo. Outlook / Microsoft 365, iCloud, Yahoo and Fastmail work too.

## Top 5 news in each email

Each email and Telegram message lists the 5 finance stories since the last one that matter most
to **your** portfolio (`portfolio/news.py`):

| Slot | What goes there | Ranked by |
|---|---|---|
| 2 × Your holdings | stories naming a company you own, directly or inside your funds (fund holdings are looked through, two levels deep) | its share of your portfolio |
| 2 × Market | Fed, rates, inflation, jobs, index moves | a fixed weight (like a 10% position) |
| 1 × New idea | a big story about a company you don't own | a smaller fixed weight |

The weight for each slot is then multiplied by:

- **How big the news is:** earnings, guidance, downgrades, mergers, investigations and Fed decisions count 3×,
  big price moves 2×. "Stocks to buy" / "Should you…?" headlines count 0.3×.
- **The source:** Reuters, AP, Bloomberg, WSJ, CNBC and company press releases count most;
  content sites less.
- **How fresh it is:** a story counts half as much every 12 hours.

Stories already sent are skipped, copies of the same story are merged, and each company gets one
story (two if slots are left over). If a slot type has nothing good, its slot goes to the best of the rest.
Each story shows why it's there, e.g. *"Your AAPL: 12.0% of portfolio (8.0% direct, 4.0% via VTI)"* (made-up numbers).
Set `news: 0` in `config.yaml` to turn it off, or another number to change the count.

## Analyst price targets in each email

For your 10 largest single stocks (funds have no targets), the email shows Wall Street's 12-month
price targets next to today's price:

- the lowest, median and highest target and the number of analysts, with a small bar: ● today's price, | the median;
- how far the median is from today's price;
- the **latest change**: which firm, its new target (and the previous one, or "kept") and **the date**.
  Dates over 90 days old are shown in red. Yahoo's history isn't adjusted for stock splits, so older
  targets are converted to today's shares ("split-adjusted").

Targets come from Yahoo Finance (ticker symbols only). Read them as what the market expects, not as what a
company is worth: they mostly follow the price and lean optimistic. For a value of your own, see
[`valuation/`](../valuation/). Set `analysts: 0` in `config.yaml` to turn this off, or another number to
change how many stocks are shown.

## Run it on GitHub instead (private repo, encrypted)

Use this if your computer isn't always on at 5:30 pm. Your data moves to a **private** GitHub repo, where
every file is encrypted, and a scheduled GitHub Actions job does the daily update and sends the
email / Telegram message.

```bash
# one time: creates the key, the private repo, its workflow and its secrets (uses the gh CLI)
python portfolio/tracker.py remote-setup --repo YOU/portfolio-data \
       --tools-ref <commit SHA of investing-tools> --create
# new statements, from this computer:
python portfolio/tracker.py remote-send statements/*.pdf --repo YOU/portfolio-data --merge
# or from the web page: …/investing-tools/sync.html ("Send holdings to my private repo")
# see the latest dashboard here:
python portfolio/tracker.py remote-pull --repo YOU/portfolio-data && python portfolio/tracker.py open
```

How it works:

- **Encryption:** each file is encrypted with AES-256-GCM, and the AES key is wrapped with RSA-4096
  (`portfolio/vault.py`).
- **Who can encrypt and decrypt:** the web page and `remote-send` have only the *public* key, so they can
  encrypt but not decrypt. The private key is in the repo's Actions secret `DATA_KEY` and in
  `secrets/data_key.pem` here. Back that file up; without it the data can't be read.
- **What the web page sends:** it reads statements in the browser with the same code as `sync`, and sends
  only the parsed holdings, encrypted. It refuses to send to a public repo.
- **Access token for the web page:** a fine-grained token limited to the data repo, with Contents
  read/write. It is kept only in the open tab.
- **Pinned code:** the job runs investing-tools at the pinned commit (`TOOLS_REF` in the workflow),
  because that code gets the key. To upgrade, change the SHA.
- **Logs:** they show no balances or holdings (`--quiet`).
- **What the encryption doesn't cover:** someone who takes over your GitHub account could use the
  secret. Turn on 2FA.
- **Avoid duplicate messages:** turn off the local timer
  (`systemctl --user disable --now portfolio-update.timer`).
- **GitHub's schedule is best-effort** (runs can start hours late or be skipped). The workflow
  retries until 8:25 am / 2:55 pm and records sent emails in `state/sent.txt`, so each goes out once.
  For a backup from a computer that's usually on: `portfolio/schedule.sh install-backup YOU/portfolio-data`
  (checks at 7:15 am and 1:45 pm Pacific and starts the job if that email hasn't gone out; by hand:
  `tracker.py remote-kick --repo YOU/portfolio-data`).

## Privacy

- Data lives in `~/.local/share/investing-tools/portfolio/` (or `$PORTFOLIO_HOME`), **outside the repo**, readable only by you. Statements themselves are not copied there, only the parsed holdings.
- The only network calls go to Yahoo Finance, and they send **ticker symbols only** (plus fixed
  phrases like "stock market" for the news search). News and analyst targets use the same ticker symbols.
- The dashboard is a single local HTML file that loads nothing from the internet.
- Notifications send a short summary (totals, moves, warnings, news headlines) to the service you configure, and only when you configure one.

## Tests

```bash
python portfolio/tests/test_tracker.py     # offline: synthetic statements + fake prices
```
