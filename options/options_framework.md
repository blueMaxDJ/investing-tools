# Options Trading Framework

A step-by-step framework for selling **covered calls** and **cash-secured puts**, plus how to judge whether a trade is a good deal.

For definitions of terms and how each strategy works, see [options_strategies.md](options_strategies.md).

---

## The core truth: you cannot always make money

Covered calls and cash-secured puts win **often**, but not **always**. The premium you collect is payment for taking on risk:

- **Cash-secured put:** you have agreed to buy the stock at the strike no matter how far it falls. If the stock drops from $100 to $60, you still pay $95. The $2 premium barely helps.
- **Covered call:** you carry all of the stock's downside, but your upside is capped at the strike.

**Typical pattern:** many small wins (about 70–85% of trades), then an occasional large loss that can erase months of gains.

**The real edge is modest:** on average, option prices assume bigger price swings than actually happen, so option sellers earn a small premium over time. That edge is real, but crashes (2008, 2020, 2022) still hit sellers hard.

> **The honest goal:** get paid while you wait to buy stocks you already want, at prices you would be happy with. Not "free money."

---

## The 7-step framework

Follow the steps in order. Most beginners start at step 4, and that is the mistake.

### Step 1: Decide what the option is for

| Goal | Strategy |
|---|---|
| Income on stock you already own | Covered call |
| Buy a stock at a discount | Cash-secured put |
| Protect a position | Protective put or collar |
| Speculation | Buying calls or puts (keep this to a small slice of your money) |

### Step 2: Start with the stock, not the option

- Only sell puts on companies you would be **glad to own** at the strike price for years.
- Your **Magic Formula list** (`../magic_formula/magic_formula_results.csv`) is a good source: strong businesses at cheap prices. Skip names with the `ONE-OFF?` flag until you have checked them by hand.
- If you would not buy the stock outright, do not sell a put on it. **A high premium does not make a bad stock a good trade.**

### Step 3: Check whether options are expensive or cheap right now

Look at **IV Rank** (or IV Percentile). It compares today's implied volatility with its own range over the past year.

| IV Rank | Meaning | Action |
|---|---|---|
| Above ~30–50 | Options are relatively expensive | Good time to sell |
| ~20–30 | Average | Be selective |
| Below ~20 | Premiums are thin | Wait, or buy the shares outright |

### Step 4: Pick the strike and expiration using fixed rules

These are common starting rules, not laws:

| Setting | Typical rule | Why |
|---|---|---|
| Days to expiration | **30–45 days** | Time decay speeds up here, without much risk from sudden swings |
| Delta | **0.15–0.30** | Roughly a 70–85% chance of expiring worthless |
| Put strike | At or below a price you would happily pay, ideally near a support level | If you are assigned, you are happy with the price |
| Covered call strike | **Above your cost basis** | You never lock in a loss on the shares |

### Step 5: Size every position as if the worst case happens

- **Assume every put gets assigned.** Could you afford to own all of those shares at once?
- Keep any single stock to **about 5% or less** of your portfolio.
- **Spread across sectors.** Ten puts on ten chip stocks is really one trade.
- Never sell puts on margin. Keep the full cash for every put set aside ("cash-secured").

### Step 6: Write your exit rules before you enter

| Situation | Rule |
|---|---|
| Option has lost ~50% of its value (you have captured half the premium) | **Buy it back and take the profit.** It locks in most of the gain and cuts the time you are exposed. |
| Stock moves against you (put) | Decide in advance: **take assignment** (fine if you like the stock) or **roll** to a later date. Only roll for a net credit, meaning you collect more than you pay. |
| Stock rises above your call strike | Let the shares be called away (that is a profit), or roll up and out for a net credit. |
| Earnings date before expiration | **Never hold through earnings by accident.** Check the date before every trade. |
| The company's story breaks (fraud, guidance cut, debt problems) | Close the position. Do not roll a broken stock. |

### Step 7: Keep a trade journal

Record for every trade:

- Date, ticker, strategy, strike, expiration, premium
- Why you entered (your view on the stock and on volatility)
- Exit date, exit price, result
- What you would do differently

After **20–30 trades**, review the journal. Are your rules working? Which rule did you break, and what did it cost?

---

## How to tell a good deal from a bad one

### Metrics to check on each trade

| Metric | How to calculate | What is good |
|---|---|---|
| **Annualized return** | `(premium ÷ cash set aside) × (365 ÷ days to expiration)` | About **10–25%** is healthy. Much higher means extra risk. |
| **Break-even price** | Put: strike − premium. Call: your cost − premium. | A price you would be happy to own the stock at |
| **Discount to current price** | `(current price − break-even) ÷ current price` | More cushion = safer |
| **Bid-ask spread** | Ask − bid | Under about **5–10% of the midpoint** |
| **Open interest / volume** | Shown in the option chain | **Several hundred contracts** or more |
| **Earnings date** | Check the company's calendar | Not before expiration |

### Worked example

Stock at $100. Sell a **$95 put for $2.00** with **35 days** to expiration. Cash set aside: **$9,500**.

| | Calculation | Result |
|---|---|---|
| Premium received | $2.00 × 100 | **$200** |
| Annualized return | ($200 ÷ $9,500) × (365 ÷ 35) | **≈ 22%** |
| Break-even | $95 − $2 | **$93** |
| Discount to today | ($100 − $93) ÷ $100 | **7%** |

### Red flag: a premium that looks too good

If one stock's put pays **3–4 times** what similar stocks pay, the market expects something big:

- An upcoming earnings report
- A drug trial or FDA decision (biotech)
- A lawsuit, buyout rumour, or financial trouble

This is the options version of a screener trap. A huge yield usually means huge hidden risk.

---

## Pre-trade checklist

Copy this before every trade. If any box is unchecked, don't place the trade.

```
[ ] I would happily own this stock at the break-even price for years
[ ] IV Rank is above ~30 (or I have a clear reason to trade anyway)
[ ] Expiration is 30–45 days away
[ ] Delta is between 0.15 and 0.30
[ ] No earnings report before expiration
[ ] Bid-ask spread is tight and open interest is healthy
[ ] Annualized return is reasonable (not suspiciously high)
[ ] If assigned, this stock stays ≤ 5% of my portfolio
[ ] Cash to cover assignment is set aside (puts) / I own 100 shares (calls)
[ ] Call strike is above my cost basis (covered calls only)
[ ] I have written my exit plan: profit target, what I do if it goes against me
[ ] I have logged the trade in my journal
```

---

## The Wheel (putting it all together)

A popular loop that combines both strategies:

```
  ┌─────────────────────────────────────────────┐
  │ 1. Sell a cash-secured put on a stock       │
  │    you want to own                          │
  └──────────────────┬──────────────────────────┘
                     │
        Expires worthless? ──Yes──► Keep premium, repeat step 1
                     │
                     No (assigned)
                     ▼
  ┌─────────────────────────────────────────────┐
  │ 2. You now own 100 shares at an effective   │
  │    price = strike − premium                 │
  └──────────────────┬──────────────────────────┘
                     ▼
  ┌─────────────────────────────────────────────┐
  │ 3. Sell a covered call above your cost      │
  └──────────────────┬──────────────────────────┘
                     │
        Expires worthless? ──Yes──► Keep premium + shares, repeat step 3
                     │
                     No (called away)
                     ▼
         Shares sold at a profit → go back to step 1
```

**Main risk:** the stock falls a lot after you are assigned. You are then holding a losing stock, and covered calls above your cost pay very little. That is why **step 2 of the framework (pick great stocks) matters most.**

---

## Tools

| Tool | Use it for |
|---|---|
| Broker option chain (thinkorswim, Tastytrade, Interactive Brokers, Fidelity) | Delta, IV Rank, probability of expiring worthless, placing trades |
| Barchart covered call / naked put screeners | Finding trades by yield, delta and days to expiration |
| Market Chameleon | IV rank history, earnings dates |
| OptionStrat | Drawing the profit/loss chart before you trade |

---

## Getting started

1. Start with **one or two cash-secured puts** on stocks you already want to own.
2. Use small positions until you have completed **10+ trades** and seen how they behave.
3. Review your journal monthly.
4. Scale up only once the rules feel automatic.

---

*This document is for education only and is not financial advice. Options involve significant risk and are not suitable for every investor.*
