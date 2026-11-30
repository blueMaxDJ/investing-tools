# Options Strategies: A Plain-English Guide

This guide explains what options are, how they work, and the most common strategies built from them. Every example uses the same made-up stock so the numbers are easy to compare.

> **Example stock used throughout:** `XYZ` trades at **$100 per share**. All options expire in about 30 days unless stated otherwise.

---

## 1. What is an option?

An **option** is a contract that gives the buyer the **right, but not the obligation**, to buy or sell a stock at a fixed price before a fixed date.

There are only two types:

| Type | Buyer's right | Buyer profits when the stock… |
|---|---|---|
| **Call** | Right to **buy** the stock at the strike price | goes **up** |
| **Put** | Right to **sell** the stock at the strike price | goes **down** |

Every option has two sides:

- The **buyer** (also called "long") pays money up front and gets the **right**.
- The **seller** (also called "writer" or "short") receives that money and takes on the **obligation**. If the buyer uses the right, the seller must follow through.

### Key terms

| Term | Meaning |
|---|---|
| **Underlying** | The stock the option is based on (here, `XYZ`). |
| **Strike price** | The fixed price at which the stock can be bought (call) or sold (put). |
| **Expiration date** | The last day the option is valid. After this, it is either exercised or expires worthless. |
| **Premium** | The price of the option. The buyer pays it; the seller keeps it no matter what. |
| **Contract** | One US stock option contract covers **100 shares**. A premium quoted as $3 costs **$3 × 100 = $300**. |
| **Exercise** | The buyer uses the right (buys or sells the stock at the strike). |
| **Assignment** | The seller is told they must fulfil the contract. |
| **Break-even** | The stock price at expiration where the trade neither makes nor loses money. |

### In the money, at the money, out of the money

These describe where the stock price is compared with the strike:

| | Call (strike $100) | Put (strike $100) |
|---|---|---|
| **In the money (ITM)** | Stock above $100 | Stock below $100 |
| **At the money (ATM)** | Stock ≈ $100 | Stock ≈ $100 |
| **Out of the money (OTM)** | Stock below $100 | Stock above $100 |

An option that is out of the money at expiration expires **worthless**.

---

## 2. How an option's price is made

An option's premium has two parts:

```
Premium = Intrinsic value + Time value
```

- **Intrinsic value** is what the option would be worth if it expired right now.
  - Call: `max(stock price − strike, 0)`
  - Put: `max(strike − stock price, 0)`
- **Time value** is the extra amount people pay for the *chance* the option becomes more valuable before it expires. It shrinks every day and reaches **zero at expiration**. This shrinking is called **time decay**.

**Example:** `XYZ` is at $100. A $95 call costs $7.
- Intrinsic value = $100 − $95 = $5
- Time value = $7 − $5 = $2

### What makes options more or less expensive

| Factor | Effect on premium |
|---|---|
| Stock moves toward / past the strike | Premium goes **up** |
| More time until expiration | Premium is **higher** (more time for things to happen) |
| Each day that passes | Premium goes **down** (time decay) |
| Higher **implied volatility** (the market expects bigger price swings) | Premium is **higher** for both calls and puts |

Volatility matters a lot. Before earnings reports, implied volatility is usually high, so options are expensive. After the report, it often drops sharply ("volatility crush"), and option prices can fall even if the stock moved the way you expected.

### The "Greeks" (sensitivity measures)

Brokers show these numbers next to each option. You don't need to calculate them, but you should know what they mean:

| Greek | Measures | Simple meaning |
|---|---|---|
| **Delta** | Change in option price per $1 move in the stock | A delta of 0.50 means the option gains about $0.50 when the stock rises $1. Also a rough estimate of the probability the option ends in the money. |
| **Theta** | Change in option price per day | A theta of −0.05 means the option loses about $0.05 per day from time decay. Buyers suffer from theta; sellers benefit. |
| **Vega** | Change in option price per 1% change in implied volatility | Higher vega means the option is more sensitive to volatility changes. |
| **Gamma** | Change in delta per $1 move in the stock | Shows how quickly delta changes. Highest for at-the-money options close to expiration. |

---

## 3. The four basic positions

Every strategy is built from these four building blocks.

### 3.1 Buy a call (long call): bet the stock goes up

**Trade:** Buy one `XYZ` $105 call for $3 → cost **$300**.

| `XYZ` at expiration | What happens | Profit / loss |
|---|---|---|
| $100 | Call expires worthless | **−$300** |
| $105 | Call expires worthless | **−$300** |
| $108 | Call worth $3 | **$0** (break-even) |
| $115 | Call worth $10 | **+$700** |
| $130 | Call worth $25 | **+$2,200** |

- **Max loss:** the premium paid ($300).
- **Max profit:** unlimited (the stock can keep rising).
- **Break-even:** strike + premium = $105 + $3 = **$108**.
- **Why use it:** large upside with a small, known risk. It costs much less than buying 100 shares ($10,000).
- **Catch:** the stock must rise *enough* and *soon enough*. If it is below $108 at expiration, you lose money even though the stock went up a bit.

### 3.2 Buy a put (long put): bet the stock goes down

**Trade:** Buy one `XYZ` $95 put for $2 → cost **$200**.

| `XYZ` at expiration | Profit / loss |
|---|---|
| $100 or higher | **−$200** |
| $93 | **$0** (break-even) |
| $85 | **+$800** |
| $0 (company goes bankrupt) | **+$9,300** |

- **Max loss:** the premium paid ($200).
- **Max profit:** strike − premium = ($95 − $2) × 100 = **$9,300** (if the stock goes to $0).
- **Break-even:** strike − premium = **$93**.
- **Why use it:** profit from a drop, or protect stock you own (see the protective put, section 4.3).

### 3.3 Sell a call (short call): bet the stock does NOT go up much

**Trade:** Sell one `XYZ` $110 call for $2 → you receive **$200**.

- **Max profit:** the premium received ($200), if `XYZ` ends at or below $110.
- **Max loss:** **unlimited** if you don't own the shares (a "naked" call). If `XYZ` jumps to $150, you must deliver shares worth $150 for $110, a loss of ($150 − $110 − $2) × 100 = **$3,800**.
- **Break-even:** strike + premium = **$112**.

> ⚠️ Selling calls without owning the stock is one of the riskiest trades in investing. Most brokers block it for beginners. The safe version is the **covered call** (section 4.1).

### 3.4 Sell a put (short put): get paid to agree to buy the stock lower

**Trade:** Sell one `XYZ` $95 put for $2 → you receive **$200**.

- If `XYZ` stays above $95: the put expires worthless and you keep **$200**.
- If `XYZ` falls below $95: you must **buy 100 shares at $95**. Because you were paid $2, your real cost is **$93 per share**.
- **Max profit:** $200.
- **Max loss:** ($95 − $2) × 100 = **$9,300** (if the stock goes to $0).
- **Break-even:** **$93**.

### Summary of the four building blocks

| Position | You pay or receive | You want the stock to… | Max profit | Max loss |
|---|---|---|---|---|
| Buy call | Pay | Rise a lot | Unlimited | Premium |
| Buy put | Pay | Fall a lot | Strike − premium | Premium |
| Sell call | Receive | Stay flat or fall | Premium | Unlimited (naked) |
| Sell put | Receive | Stay flat or rise | Premium | Strike − premium |

**Rule of thumb:** buyers have *limited risk but need a big move*. Sellers *win more often but take on larger risk*, and time decay works in their favour.

---

## 4. Income and protection strategies (combined with stock)

These are the most common strategies for long-term investors.

### 4.1 Covered call: earn income on stock you own

**Setup:** Own 100 shares of `XYZ` at $100. **Sell** one $110 call for $2 (receive $200).

| `XYZ` at expiration | Result |
|---|---|
| Below $110 | Keep the shares **and** the $200. |
| Above $110 | Shares are sold ("called away") at $110. Profit = ($110 − $100 + $2) × 100 = **$1,200**, but you miss any gain above $110. |

- **Max profit:** **$1,200**.
- **Max loss:** ($100 − $2) × 100 = $9,800 if the stock goes to $0 (the same risk as owning the stock, reduced by $200).
- **Break-even:** $100 − $2 = **$98**.
- **Best when:** you expect the stock to stay flat or rise slowly.
- **Trade-off:** you give up big upside in exchange for steady income.

### 4.2 Cash-secured put: buy stock at a discount, or get paid to wait

**Setup:** **Sell** one `XYZ` $95 put for $2 (receive $200). Set aside $9,500 in cash in case you have to buy.

- If `XYZ` stays above $95: keep $200 and repeat next month.
- If `XYZ` falls below $95: you buy 100 shares at $95, with an effective price of **$93**.

- **Max profit:** $200.
- **Max loss:** $9,300 (stock goes to $0).
- **Best when:** you *already want to own* the stock at a lower price.

> 💡 **Link to the Magic Formula screener:** instead of buying a Magic Formula pick at today's price, you can sell a cash-secured put at a slightly lower strike. You either get paid while waiting, or you buy the stock at a discount.

**The "Wheel":** sell cash-secured puts until you are assigned the shares, then sell covered calls on those shares until they are called away, then start again. It is a popular income loop, but it still carries the full downside risk of owning the stock.

### 4.3 Protective put: insurance for stock you own

**Setup:** Own 100 shares of `XYZ` at $100. **Buy** one $90 put for $1.50 (pay $150).

- If `XYZ` crashes to $60, the put lets you sell at $90. Loss = ($100 − $90 + $1.50) × 100 = **$1,150**, instead of $4,000 without the put.
- If `XYZ` rises, you keep all the upside, minus the $150 cost.

- **Max loss:** **$1,150**.
- **Max profit:** unlimited (minus the cost of the put).
- **Break-even:** $100 + $1.50 = **$101.50**.
- **Think of it as:** an insurance policy. The premium is the insurance cost, and the strike sets the deductible.

### 4.4 Collar: cheap protection by giving up some upside

**Setup:** Own 100 shares at $100. **Buy** a $90 put for $1.50 and **sell** a $110 call for $1.50. Net cost: **$0** (a "zero-cost collar").

- The stock's outcome is locked between $90 and $110.
- **Max loss:** ($100 − $90) × 100 = **$1,000**.
- **Max profit:** ($110 − $100) × 100 = **$1,000**.
- **Best when:** you have a large gain you want to protect without selling (for example, to delay taxes).

---

## 5. Spreads: defined-risk directional trades

A **spread** means buying one option and selling another of the same type. The sold option lowers your cost but also caps your profit. Both your risk and your reward are known in advance.

### 5.1 Bull call spread (debit spread): moderately bullish

**Setup:** **Buy** the $100 call for $5 and **sell** the $110 call for $2. Net cost = **$3 ($300)**.

| `XYZ` at expiration | Profit / loss |
|---|---|
| $100 or lower | **−$300** |
| $103 | **$0** (break-even) |
| $110 or higher | **+$700** |

- **Max profit:** (width − cost) × 100 = ($10 − $3) × 100 = **$700**.
- **Max loss:** **$300**.
- **Why:** cheaper than a plain call, with a better chance of profit, but capped upside.

### 5.2 Bear put spread (debit spread): moderately bearish

**Setup:** **Buy** the $100 put for $4.50 and **sell** the $90 put for $1.50. Net cost = **$3 ($300)**.

- **Max profit:** ($10 − $3) × 100 = **$700** if `XYZ` ends at or below $90.
- **Max loss:** **$300** if `XYZ` ends at or above $100.
- **Break-even:** $100 − $3 = **$97**.

### 5.3 Credit spreads (bull put spread / bear call spread)

These are the "seller's version". You **receive** money up front and keep it if the stock stays away from your strikes.

**Bull put spread** (you are neutral to bullish): **sell** the $95 put for $2 and **buy** the $90 put for $1.50. You receive **$0.50 ($50)**.
- **Max profit:** $50 if `XYZ` stays above $95.
- **Max loss:** ($5 − $0.50) × 100 = **$450** if `XYZ` ends below $90.
- **Break-even:** $95 − $0.50 = **$94.50**.

Notice the trade-off: credit spreads **win often but win small**, and **lose rarely but lose bigger**.

---

## 6. Volatility strategies: bet on *how much* the stock moves, not which way

### 6.1 Long straddle: expect a big move in either direction

**Setup:** **Buy** the $100 call ($5) **and** the $100 put ($4.50). Total cost = **$9.50 ($950)**.

- **Break-evens:** $100 − $9.50 = **$90.50** and $100 + $9.50 = **$109.50**.
- **Max loss:** **$950** if `XYZ` ends exactly at $100.
- **Max profit:** unlimited upward; up to $9,050 downward.
- **Typical use:** before earnings or major news. The catch is that implied volatility is already high then, so the stock must move *more than the market expects*.

### 6.2 Long strangle: cheaper version of a straddle

**Setup:** **Buy** the $110 call ($2) **and** the $90 put ($1.50). Total cost = **$3.50 ($350)**.

- **Break-evens:** **$86.50** and **$113.50**.
- Costs less than a straddle, but needs a bigger move to profit.

### 6.3 Short straddle / short strangle: expect the stock to stay calm

These are the reverse of the trades above: you **sell** the call and the put and collect the premium.
- You profit if the stock stays in a range.
- **Risk is unlimited** on the upside and very large on the downside. These are for experienced traders only.

### 6.4 Iron condor: range-bound bet with defined risk

An iron condor is a short strangle with "wings" bought further out to cap the risk.

**Setup (4 options):**

| Action | Option | Price |
|---|---|---|
| Buy | $85 put | −$0.70 |
| Sell | $90 put | +$1.50 |
| Sell | $110 call | +$2.00 |
| Buy | $115 call | −$0.90 |
| **Net credit** | | **+$1.90 ($190)** |

- **Max profit:** **$190** if `XYZ` ends between $90 and $110.
- **Max loss:** ($5 width − $1.90) × 100 = **$310** if `XYZ` ends below $85 or above $115.
- **Break-evens:** $90 − $1.90 = **$88.10** and $110 + $1.90 = **$111.90**.

---

## 7. Strategy cheat sheet

| Your view | Strategy | Cost / credit | Risk | Reward |
|---|---|---|---|---|
| Strongly bullish | Long call | Debit | Limited | Unlimited |
| Moderately bullish | Bull call spread | Debit | Limited | Limited |
| Neutral to bullish | Cash-secured put / bull put spread | Credit | Large / limited | Limited |
| Own stock, expect flat | Covered call | Credit | Stock risk | Limited |
| Own stock, worried | Protective put / collar | Debit / ~zero | Limited | Unlimited / limited |
| Moderately bearish | Bear put spread | Debit | Limited | Limited |
| Strongly bearish | Long put | Debit | Limited | Large |
| Big move, either way | Long straddle / strangle | Debit | Limited | Large |
| Stock stays in a range | Iron condor | Credit | Limited | Limited |

---

## 8. Important practical points

1. **Most options are closed, not exercised.** You usually sell the option back before expiration to capture its value, rather than buying or selling the actual shares.
2. **Early assignment.** US stock options can be exercised at any time before expiration ("American style"). If you sell options, you can be assigned early, especially just before a dividend is paid.
3. **Liquidity matters.** Look at the **bid-ask spread** (the difference between the buy and sell price). Wide spreads quietly cost you money. Stick to options with high **open interest** and volume.
4. **Use limit orders**, never market orders, for options.
5. **Time decay speeds up** in the last 30 days. This hurts buyers and helps sellers.
6. **Position size.** A long option can go to $0. Only risk money you can afford to lose completely on any single trade.
7. **Taxes.** Short-term option gains are usually taxed as ordinary income. Covered calls can affect the holding period of your shares. Check with a tax professional.
8. **Broker approval levels.** Brokers unlock strategies in tiers. Covered calls and cash-secured puts usually come first; spreads come next; naked selling comes last.

---

## 9. Glossary

| Term | Definition |
|---|---|
| **American option** | Can be exercised any time before expiration (US stocks). |
| **European option** | Can be exercised only at expiration (many index options, such as SPX). |
| **Credit** | Money you receive when opening a trade. |
| **Debit** | Money you pay when opening a trade. |
| **Implied volatility (IV)** | The market's forecast of how much the stock will move, worked out from option prices. |
| **Open interest** | The number of open contracts for a given option. |
| **Rolling** | Closing an option and opening a similar one with a later date and/or a different strike. |
| **Naked** | Selling an option without owning the stock or a protecting option. |
| **Covered** | Selling an option while owning the stock (calls) or holding the cash (puts) to fulfil it. |

---

*This document is for education only and is not financial advice. Options involve significant risk and are not suitable for every investor. Read the OCC's "Characteristics and Risks of Standardized Options" before trading.*
