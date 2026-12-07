# Getting started: your own daily portfolio report

This guide takes you from nothing to a **daily email (or Telegram message) about your whole
portfolio**, sent by GitHub every weekday before the market opens and after it closes. Your
computer doesn't need to be on.

Follow the steps in order. Each step ends with a **✅ Check** so you know it worked before moving
on. It takes about 45 minutes the first time.

> For education only. **Not financial, investment or tax advice.** Check every trade before
> placing it.


```mermaid
flowchart LR
    A["🧪 <b>Try it</b><br/>steps 1–4<br/><i>browser + sample data</i>"]
    B["📄 <b>Your data</b><br/>steps 5–6<br/><i>read your statements</i>"]
    C["📬 <b>Notifications</b><br/>step 7<br/><i>email or Telegram</i>"]
    D["🔐 <b>Private repo</b><br/>steps 8–10<br/><i>encrypted, scheduled</i>"]
    E["✅ <b>Daily report</b><br/>step 11<br/><i>weekdays, automatic</i>"]
    A --> B --> C --> D --> E
    classDef step fill:#eef4ff,stroke:#3b6fd8,stroke-width:1.5px,color:#14213d
    classDef done fill:#e8f7ee,stroke:#2e9e5b,stroke-width:1.5px,color:#123d24
    class A,B,C,D step
    class E done
```

---

## Contents

0. [How it works (2-minute read)](#0-how-it-works)
1. [Try it in your browser: no install, no account](#1-try-it-in-your-browser)
2. [Install the tools](#2-install-the-tools)
3. [Download the code](#3-download-the-code)
4. [Try it with sample statements](#4-try-it-with-sample-statements)
5. [Download your own statements](#5-download-your-own-statements)
6. [Read your statements](#6-read-your-statements)
7. [Set up the email or Telegram message](#7-set-up-the-email-or-telegram-message)
8. [Create your private, encrypted repo](#8-create-your-private-encrypted-repo)
9. [Back up your key](#9-back-up-your-key)
10. [Do a test run](#10-do-a-test-run)
11. [Day to day](#11-day-to-day)
12. [Troubleshooting](#12-troubleshooting)
13. [Cost, safety and changing things](#13-cost-safety-and-changing-things)

---

## 0. How it works

There are two repositories (GitHub's name for a project folder):

| | Who can see it | What's in it |
|---|---|---|
| **investing-tools** (public) | everyone | the code, the strategy and the web page. You only *use* it |
| **your-name/portfolio-data** (private) | only you | your holdings and history, **encrypted**, plus a schedule that runs the report |

```mermaid
flowchart LR
    ST["📄 <b>Your statements</b><br/>PDF · CSV · Excel"]
    ENC["💻 <b>Your computer or browser</b><br/>reads them locally<br/>🔒 encrypts the holdings"]
    REPO[("🔐 <b>Your PRIVATE repo</b><br/>holdings · history · reports<br/><i>every file encrypted</i>")]
    JOB["⚙️ <b>GitHub Actions</b><br/>weekdays 6:25 am + 2:00 pm PT<br/>decrypt → today's prices →<br/>health check + recommendations<br/>+ top 5 news → encrypt again"]
    OUT["📧 <b>Email</b> / 📱 <b>Telegram</b><br/>summary + top news + dashboard"]

    ST -->|"never uploaded"| ENC
    ENC -->|"encrypted holdings"| REPO
    REPO <-->|"load · save"| JOB
    JOB --> OUT

    KEY["🗝️ Secrets<br/><i>key · email password</i>"] -.->|unlocks| JOB
    CODE["📦 investing-tools<br/><i>public code, pinned</i>"] -.->|runs| JOB
    YF["📈 Yahoo Finance"] <-.->|"ticker symbols only<br/>(prices + news)"| JOB

    classDef you fill:#eef4ff,stroke:#3b6fd8,stroke-width:1.5px,color:#14213d
    classDef repo fill:#fff4e5,stroke:#d98a1c,stroke-width:1.5px,color:#4a2f05
    classDef job fill:#f3ecff,stroke:#7b4fd6,stroke-width:1.5px,color:#2a1657
    classDef ext fill:#f5f5f5,stroke:#999,color:#222
    classDef out fill:#e8f7ee,stroke:#2e9e5b,stroke-width:1.5px,color:#123d24
    class ST,ENC you
    class REPO,KEY repo
    class JOB job
    class CODE,YF ext
    class OUT out
```

- **Your statements never leave your computer.** Only the parsed holdings (ticker, quantity,
  value, cost) go to your private repo, encrypted.
- **Nobody else can read your data.** The person who shared this with you can't, and neither can
  anyone who gets hold of your repo's files. You get your own key; it is never shared.
- **Yahoo Finance gets only ticker symbols**, which are needed for prices and for the news
  search (plus general phrases like "Federal Reserve"). It never sees amounts.

---

## 1. Try it in your browser

No install and no account. This is a good way to see if you like it.

1. Open **https://bluemaxdj.github.io/investing-tools/**.
2. Wait for "Ready." (about 15 seconds the first time).
3. Click **"Try with sample statements"**, then **Build plan**.
4. Look around the plan. Then try it with your own statements: drop them in the same box. They
   stay in your browser and are not uploaded.

✅ **Check:** you see a plan with "Portfolio value", sells and buys.

If you only want an occasional plan, you can stop here. Keep going if you want the daily report.

---

## 2. Install the tools

You need **Python 3.10+**, **git** and the **GitHub CLI (`gh`)**, plus a free **GitHub account**.

### macOS

Install [Homebrew](https://brew.sh) if you don't have it (paste the line from its website into
**Terminal**), then:

```bash
brew install python git gh
```

### Windows

Install these three, keeping the default options:
- Python: https://www.python.org/downloads/ (tick **"Add python.exe to PATH"**)
- Git: https://git-scm.com/download/win
- GitHub CLI: https://cli.github.com

Then open **Git Bash** (installed with Git) and use it for every command in this guide. Where the
guide says `python3`, type `python`.

### Linux (Ubuntu / Debian)

```bash
sudo apt install python3 python3-venv git
# GitHub CLI: follow https://github.com/cli/cli/blob/trunk/docs/install_linux.md
```

### GitHub account and login

1. Create a free account at https://github.com/signup if you don't have one.
2. **Turn on two-factor authentication:** GitHub → your picture → **Settings** →
   **Password and authentication** → **Enable two-factor authentication**. This protects your data.
3. Log in from the terminal:
   ```bash
   gh auth login
   ```
   Choose **GitHub.com** → **HTTPS** → **Yes** (authenticate Git) → **Login with a web browser**,
   then enter the code it shows.

✅ **Check:** each of these prints a version or "Logged in", and no errors:

```bash
python3 --version      # 3.10 or newer
git --version
gh auth status         # "Logged in to github.com account <you>"
```

---

## 3. Download the code

```bash
cd ~                                   # your home folder
git clone https://github.com/blueMaxDJ/investing-tools.git
cd investing-tools

python3 -m venv .venv                  # a private Python just for this project
source .venv/bin/activate              # Windows Git Bash: source .venv/Scripts/activate
python3 -m pip install -r requirements.txt
```

**Every time you open a new terminal** to use these tools, go back into the folder and activate it
again:

```bash
cd ~/investing-tools && source .venv/bin/activate
```

(Your prompt shows `(.venv)` when it's active.)

✅ **Check:** this prints the tracker's list of commands:

```bash
python3 portfolio/tracker.py --help
```

---

## 4. Try it with sample statements

This uses **made-up** statements and keeps them in a throwaway folder, so it doesn't mix with
your real data later:

```bash
PORTFOLIO_HOME=/tmp/portfolio-try python3 portfolio/tracker.py sync strategy/tests/fixtures/*
PORTFOLIO_HOME=/tmp/portfolio-try python3 portfolio/tracker.py open
```

✅ **Check:** the terminal shows a summary (health checks, "📋 Plan: …"), and a dashboard opens in
your browser with accounts, positions and recommendations.

---

## 5. Download your own statements

You need the **latest statement for every account**: brokerage, IRA, Roth IRA, 401(k), HSA.
Put them all in one folder, e.g. `~/statements/`.

| Where | What to download |
|---|---|
| **Fidelity** | Statements → the monthly/quarterly **"Investment Report"** PDF (it covers all your Fidelity accounts in one file) |
| **E\*TRADE / Morgan Stanley** | Documents → Statements → the latest **Client Statement** PDF for each account (brokerage, Roth IRA, …) |
| **Gusto / Guideline 401(k)** | the latest quarterly 401(k) statement PDF |
| **Schwab, Vanguard, others** | the **Positions** page → **Export** / **Download** (CSV or Excel) |

Tips:
- If a PDF isn't read, use the broker's **Positions → Export to CSV** instead. CSV is the most
  reliable format.
- Statements come out monthly or quarterly. The daily report re-prices them every day, so it
  doesn't matter that they're a few weeks old. It only changes when you trade.

---

## 6. Read your statements

```bash
python3 portfolio/tracker.py sync ~/statements/*
```

✅ **Check:** every file shows **`✓ reconciled`**, which means the positions add up to the
statement's total.

- `✗ DOES NOT RECONCILE` means something on that statement wasn't read. Try the CSV export
  instead.
- `no positions table found` means that file isn't a positions statement (e.g. a tax form).
  Remove it.

Then check your accounts:

```bash
python3 portfolio/tracker.py accounts
```

Each account shows a name, a **tax type** (`taxable`, `tax_deferred`, `roth` or `hsa`) and a
total. The tax type matters a lot for the recommendations. To fix a type or rename an account,
open the settings file and follow the example at the top:

```bash
# the file lives here (macOS / Linux / Git Bash):
open ~/.local/share/investing-tools/portfolio/config.yaml        # macOS
xdg-open ~/.local/share/investing-tools/portfolio/config.yaml    # Linux
notepad "$HOME/.local/share/investing-tools/portfolio/config.yaml" # Windows (Git Bash)
```

```yaml
accounts:
  "Fidelity|Rollover IRA …1234": {name: "Fidelity IRA", type: tax_deferred}
```

Then look at the dashboard:

```bash
python3 portfolio/tracker.py open
```

✅ **Check:** the total matches what your brokers show, roughly (prices have moved since the
statements).

---

## 7. Set up the email or Telegram message

Each message has your total and today's change, accounts, health checks, recommendations, and
the **top 5 finance news** for your portfolio: 2 about companies you own, 2 about the whole market,
1 new idea ([how they're picked](portfolio/README.md#top-5-news-in-each-email)), and **analyst price
targets** for your largest stocks: the low / median / high target vs today's price, and which firm last
changed its target and when ([details](portfolio/README.md#analyst-price-targets-in-each-email)).

Choose **one**. Either way, the setup sends a test message, and you shouldn't continue until it
arrives.

### Option A: Email (Gmail)

Gmail needs an **app password**: a separate 16-letter password just for this tool. Your normal
password won't work and is never needed.

1. Turn on **2-Step Verification**: https://myaccount.google.com/security → *How you sign in to
   Google* → 2-Step Verification.
2. Create an app password: https://myaccount.google.com/apppasswords → name it `portfolio` →
   **Create** → copy the 16 letters.
3. Run:
   ```bash
   python3 portfolio/tracker.py email-setup
   ```
   It asks for the Gmail address that sends the report, the address that receives it (it can be
   the same, or any other address), and the app password. The password isn't shown as you
   paste it; that's normal.

Prefer not to touch your main Gmail? Create a new free Gmail account just for sending the report
and have it send to your normal address.

Outlook, iCloud, Yahoo and Fastmail work too. They also need an app password, which you create in
their security settings.

### Option B: Telegram

1. In Telegram, open **@BotFather**, send `/newbot`, pick a name and a username ending in
   `bot`. BotFather replies with a **token** like `123456789:AAF…`.
2. Run:
   ```bash
   python3 portfolio/tracker.py telegram-setup
   ```
   Paste the token. Then open the link it shows to your new bot and press **Start**. It finds
   your chat automatically.

✅ **Check:** the test email or message arrived. Check your spam folder too. To send another:

```bash
python3 portfolio/tracker.py notify-test
```

---

## 8. Create your private, encrypted repo

Replace `YOUR-GITHUB-NAME` with your GitHub username (shown by `gh auth status`):

```bash
SHA=$(git rev-parse HEAD)
python3 portfolio/tracker.py remote-setup --repo YOUR-GITHUB-NAME/portfolio-data \
        --tools-ref $SHA --create
```

What this does:
1. **Creates your encryption key** at
   `~/.local/share/investing-tools/portfolio/secrets/data_key.pem`.
2. **Creates the private repo** `YOUR-GITHUB-NAME/portfolio-data`, with:
   - `data/`: your holdings and history, every file encrypted
   - `public_key.pem`: used to encrypt new uploads (it can't decrypt)
   - `.github/workflows/daily.yml`: the schedule
3. **Stores the secrets in the repo's Actions secrets:**
   - the key (`DATA_KEY`)
   - your email app password (`SMTP_PASSWORD`) or Telegram token (`TELEGRAM_TOKEN`)

   GitHub keeps these hidden, and only your scheduled job can use them.

`--tools-ref $SHA` pins the exact version of the code your job runs. Later changes to the public
repo never reach your job unless you update this yourself (see [section 13](#13-cost-safety-and-changing-things)).

✅ **Check:** it ends with `Done: https://github.com/YOUR-GITHUB-NAME/portfolio-data (private)`.
Open that link:
- it says **Private** next to the name
- the files in `data/` end in `.enc` (open one: it's unreadable)
- **Settings → Secrets and variables → Actions** lists `DATA_KEY` and `SMTP_PASSWORD`
  (or `TELEGRAM_TOKEN`)

---

## 9. Back up your key

**Don't skip this.**

```bash
cat ~/.local/share/investing-tools/portfolio/secrets/data_key.pem
```

Copy everything from `-----BEGIN PRIVATE KEY-----` to `-----END PRIVATE KEY-----` into a
**secure note in your password manager** (1Password, Bitwarden, iCloud Keychain, …).

Why it matters:
- GitHub never shows a secret again, so this file is the only copy you can get at.
- Without it, the data in your repo can't be read. You'd have to start over from your statements
  and lose your history.
- **Never** paste it into an email, a chat or a GitHub issue.

✅ **Check:** the key is saved in your password manager.

---

## 10. Do a test run

```bash
gh workflow run daily.yml -R YOUR-GITHUB-NAME/portfolio-data
gh run watch -R YOUR-GITHUB-NAME/portfolio-data      # pick the run; wait for ✓
```

Or on the website: your repo → **Actions** → **Portfolio** → **Run workflow**.

✅ **Check:**
- the run finishes with a green ✓ in about a minute
- the email or Telegram message arrives, with the dashboard attached
- open the run's log on GitHub: it shows only lines like `8 file(s) decrypted`, never balances or
  holdings

What happens in each run:

```mermaid
sequenceDiagram
    autonumber
    participant S as ⏰ Schedule
    participant R as 🔐 Private repo
    participant A as ⚙️ GitHub Actions
    participant Y as 📈 Yahoo Finance
    participant M as 📧 Email / 📱 Telegram
    S->>A: weekday 6:25 am or 2:00 pm PT
    A->>R: fetch encrypted data + new uploads
    A->>A: decrypt with DATA_KEY (in memory, on the runner)
    A->>Y: ticker symbols only
    Y-->>A: prices + news headlines
    A->>A: re-price · health check · recommendations · pick top 5 news
    A->>M: summary + top news + dashboard
    A->>R: encrypt again + commit
    Note over A: the runner is wiped afterwards — logs show only file counts
```

**🎉 You're done.** The report now arrives every weekday at **6:25 am and 2:00 pm Pacific**
(9:25 am and 5:00 pm Eastern).

**GitHub's schedule isn't guaranteed.** When GitHub is busy it starts scheduled runs late (sometimes
by hours) or skips them. So the workflow tries again (morning until 8:25 am, afternoon until 3:40 pm)
and keeps a list of the emails already sent (`state/sent.txt`), so you never get one twice.

**Recommended if you have a computer that's on most days:** a backup trigger. At 7:15 am and 2:45 pm
Pacific on weekdays (or as soon as the computer wakes up) it checks whether that email went out, and
if not, starts the job on GitHub:

```bash
portfolio/schedule.sh install-backup YOU/portfolio-data       # Linux (systemd)
python portfolio/tracker.py remote-kick --repo YOU/portfolio-data   # the same check, by hand (any OS)
```

---

## 11. Day to day

### After you trade, or when a new statement comes out

Send the new holdings to your repo. The report re-runs straight away.

```mermaid
flowchart LR
    N["📄 New statement"] --> W["🌐 sync.html<br/><i>in your browser</i>"]
    N --> C["💻 remote-send<br/><i>on your computer</i>"]
    W -->|"encrypted holdings"| I["🔐 inbox/ in your<br/>private repo"]
    C -->|"encrypted holdings"| I
    I -->|"starts a run"| J["⚙️ GitHub Actions<br/><i>merges + re-prices</i>"]
    J --> R["📧 / 📱 fresh report"]
    classDef a fill:#eef4ff,stroke:#3b6fd8,color:#14213d
    classDef b fill:#fff4e5,stroke:#d98a1c,color:#4a2f05
    classDef c fill:#f3ecff,stroke:#7b4fd6,color:#2a1657
    classDef d fill:#e8f7ee,stroke:#2e9e5b,color:#123d24
    class N,W,C a
    class I b
    class J c
    class R d
```

**From the browser** (works from any computer, no install):

1. One time: create an access token at https://github.com/settings/personal-access-tokens/new:
   - **Token name:** `portfolio sync`, **Expiration:** 90 days
   - **Repository access:** *Only select repositories* → `portfolio-data`
   - **Repository permissions → Contents:** *Read and write* (leave everything else as it is)
   - **Generate token** → copy it (it starts with `github_pat_`)
2. Open **https://bluemaxdj.github.io/investing-tools/sync.html**.
3. Drop in the new statements. Enter `YOUR-GITHUB-NAME/portfolio-data` and paste the token.
4. Click **Encrypt and send**. Check the accounts and totals it shows, then confirm.

The page keeps the token only until you close the tab, and it refuses to send to a repo that
isn't private.

**From your computer:**

```bash
cd ~/investing-tools && source .venv/bin/activate
python3 portfolio/tracker.py remote-send ~/statements/new-statement.pdf \
        --repo YOUR-GITHUB-NAME/portfolio-data --merge
```

`--merge` (and the matching checkbox on the web page, on by default) updates **only the accounts
in those files** and keeps the others. Leave it off only when you're sending statements for
*all* your accounts at once.

### See the full dashboard on your computer

The email and Telegram message have it attached. Or:

```bash
python3 portfolio/tracker.py remote-pull --repo YOUR-GITHUB-NAME/portfolio-data
python3 portfolio/tracker.py open
```

### Reading the report

- **Health score** (out of 100), with 🔴 / 🟡 / 🟢 checks:
  - single stocks above the cap
  - sector concentration
  - drift from the target mix
  - fees
  - leveraged funds
  - statements that are getting old
- **Recommendations:** what to sell and buy, **account by account**.
  - Money never moves between accounts.
  - Bonds go in IRAs and 401(k)s first; growth goes in Roth accounts.
  - Taxable sales are kept within a yearly gain budget.
  - "Trim in later years" spreads large gains over time.

---

## 12. Troubleshooting

| Problem | What to do |
|---|---|
| `pip install` says "externally managed environment" | You skipped the virtual environment. Run the `python3 -m venv .venv` and `source …activate` lines from [step 3](#3-download-the-code). |
| `command not found: gh` | Install the GitHub CLI ([step 2](#2-install-the-tools)), then open a new terminal. |
| `✗ DOES NOT RECONCILE` / `no positions table found` | Use the broker's **Positions → Export to CSV** instead of the PDF. |
| An account has the wrong tax type | Fix it in `config.yaml` ([step 6](#6-read-your-statements)), then run `sync` again. |
| The test email doesn't arrive | Check spam. Run `notify-test` and read the error. For Gmail, make a new app password (2-Step Verification must be on) and run `email-setup` again. |
| "app passwords aren't available" (Google) | 2-Step Verification isn't fully on, or it uses only a security key. Add phone prompts or an authenticator app. With Advanced Protection on, app passwords are disabled entirely. |
| `remote-setup` says the repo is not private | Someone created it as public. Make it private (repo **Settings → Danger Zone → Change visibility**) or pick another name. |
| The run fails with "No market prices came back" | Yahoo Finance was busy. Re-run it (**Actions → the failed run → Re-run jobs**). The next scheduled run usually works anyway. |
| The run fails with "The notification could not be sent" | The app password or token changed. Update the secret: `gh secret set SMTP_PASSWORD -R YOUR-GITHUB-NAME/portfolio-data` (paste the new one when it asks). |
| The run fails with "Data changed during this run" | Two runs overlapped. Just re-run it. |
| sync.html says "token was rejected" or "not found" | The token expired, or it doesn't include `portfolio-data` with *Contents: Read and write*. Create a new one ([step 11](#11-day-to-day)). |
| You get two reports a day | You also set up the daily timer on your computer. Turn it off with `systemctl --user disable --now portfolio-update.timer` (Linux). |

GitHub emails you automatically when a scheduled run fails.

---

## 13. Cost, safety and changing things

### Does it cost anything? (GitHub Actions minutes)

It's free for normal use: it fits in a small share of GitHub's free allowance.

- **Free allowance:** private repos on a free GitHub account include about **2,000 minutes a
  month**. See GitHub's
  [billing page](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions)
  for current numbers.
- **Billing rule:** each job is rounded **up to a whole minute**.
- **Per weekday:**
  - 10 short schedule checks (each time is listed for standard and daylight time, plus the
    retries), so 10 × 1 minute.
  - 2 real reports, about 1–2 minutes each (prices, news, analyst targets).
  - Total: **about 13 minutes**.
- **Per month:** about 22 weekdays × 13 = **about 290 minutes**, roughly **15% of the free
  allowance**. Each statement upload adds about 3 minutes.
- **If you ever go over:** GitHub pauses the jobs until next month. It doesn't charge you unless
  you've set a spending limit above $0.

### How safe is it?

```mermaid
flowchart LR
    subgraph CAN_ENCRYPT["🔓 Can only ENCRYPT — public key"]
        W["🌐 sync.html"]
        C["💻 remote-send"]
    end
    subgraph CAN_DECRYPT["🗝️ Can DECRYPT — private key"]
        K1["GitHub secret<br/>DATA_KEY"]
        K2["Your backup<br/><i>password manager</i>"]
    end
    W --> D["🔒 data/*.enc<br/>inbox/*.enc"]
    C --> D
    D --> K1
    D --> K2
    X["👀 Anyone who sees<br/>the repo's files"] -.->|"can't read"| D
    classDef enc fill:#eef4ff,stroke:#3b6fd8,color:#14213d
    classDef dec fill:#e8f7ee,stroke:#2e9e5b,color:#123d24
    classDef lock fill:#fff4e5,stroke:#d98a1c,color:#4a2f05
    classDef bad fill:#fdecec,stroke:#c94040,color:#5a1414
    class W,C enc
    class K1,K2 dec
    class D lock
    class X bad
```

**How it's encrypted:**
- Every file in your repo is encrypted with AES-256-GCM, using a key that is itself encrypted
  with RSA-4096.
- The web page and `remote-send` have only the *public* key: they can encrypt, but never decrypt.

**Who can decrypt:** your backup and the repo's hidden `DATA_KEY` secret.

**What the encryption protects against:**
- your repo being made public by mistake
- a leaked copy of it
- a leaked sync token

**What it doesn't protect against:** someone who takes over your **GitHub account**, because
they could run a job that uses the secret. That's why two-factor authentication matters.

**Logs:** they never show balances or holdings.

### Change the report times

Edit `.github/workflows/daily.yml` in your private repo (on GitHub: open the file → ✏️ edit).

**How the times work:** GitHub's schedule uses UTC and ignores daylight saving, so the list covers
both standard and daylight time, plus retries. A small `when` job converts each one to Pacific time:
hours 6–8 are the morning email, 14–15 the afternoon one, anything else is skipped, and an email
already in `state/sent.txt` for today isn't sent again.

**To change the times:**
1. Change the `cron:` lines. Format: `minute hour * * 1-5`, in UTC, Monday–Friday. Example for
   7:00 am Pacific: `"0 15 * * 1-5"` (PST) and `"0 14 * * 1-5"` (PDT).
2. In the `when` job, change the hours in `6|7|8` (morning) and `14|15` (afternoon).
3. To use another time zone, also change `America/Los_Angeles` (e.g. `America/New_York`).

### Update to a newer version of the code

In `daily.yml`, change `TOOLS_REF:` to the newer commit of investing-tools.
- The latest one: `gh api repos/blueMaxDJ/investing-tools/commits/main -q .sha`
- Look at what changed first (the repo's commit history on GitHub). The code you pin gets your key.

### Your own target allocation or strategy

The job uses `strategy/targets.yaml` from the pinned code. To change your targets:

1. **Fork** investing-tools (the **Fork** button on its GitHub page). You now have your own copy.
2. Edit `strategy/targets.yaml` in your fork and commit.
3. In your private repo's `daily.yml`, set `TOOLS_REPO:` to `YOUR-GITHUB-NAME/investing-tools`,
   and `TOOLS_REF:` to your new commit.

A fork also means you don't depend on the original repo staying the same.

### Add email or Telegram later, or change accounts' names or types

Your private repo holds the settings. Change them on your computer, then run `remote-setup`
again. It's safe to re-run:
- it first pulls the repo
- it keeps the daily job's newer history
- it keeps your edited schedule
- it uploads only what changed

```bash
python3 portfolio/tracker.py remote-pull --repo YOUR-GITHUB-NAME/portfolio-data
python3 portfolio/tracker.py telegram-setup        # or email-setup, or edit config.yaml
python3 portfolio/tracker.py remote-setup --repo YOUR-GITHUB-NAME/portfolio-data \
        --tools-ref <the TOOLS_REF in your daily.yml> --create
```

### Use it from a new computer

1. Do steps [2](#2-install-the-tools) and [3](#3-download-the-code).
2. Put your key back from your password manager into
   `~/.local/share/investing-tools/portfolio/secrets/data_key.pem`, then run `chmod 600` on that
   file.
3. Run `remote-pull`, as above.

Without the key, `remote-setup` refuses to touch the existing repo, so it can't lock you out with
a new key.

### Stop it

To pause the reports: your repo → **Actions** → **Portfolio** → **⋯** → **Disable workflow**.
To remove everything: delete the repo (**Settings → Danger Zone → Delete this repository**),
then delete the folder `~/.local/share/investing-tools/portfolio/`.
