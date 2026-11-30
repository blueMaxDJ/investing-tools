# A Maths-First Investment Strategy Plan

How to build a portfolio from evidence and arithmetic instead of feelings, using every tool available: stocks, ETFs, factors, leverage, international markets, options, trend-following, news, and geopolitics.

Related docs in this repo:
- [`../magic_formula/`](../magic_formula/): the value + quality stock screener
- [`../options/options_strategies.md`](../options/options_strategies.md): how options work
- [`../options/options_framework.md`](../options/options_framework.md): rules for selling covered calls and cash-secured puts

---

## Part 1: How to think about it

### 1.1 "Maximize profit" is the wrong target

If you literally maximize *expected* profit, the maths tells you to put everything into the single riskiest bet, with maximum leverage. That has the highest average outcome and the highest chance of going broke.

What actually matters is **how much wealth you end up with after many years**. That depends on the **compound (geometric) return**, not the average (arithmetic) return. The two are linked by one of the most important equations in investing:

```
Compound return  ≈  Average return  −  ½ × Volatility²
```

The `½ × Volatility²` term is called **volatility drag**. It means **risk directly subtracts from long-run growth**, even when the average return is the same.

**Example:** Two investments both average +10% per year.

| | Year 1 | Year 2 | Average | Ending value of $100 |
|---|---|---|---|---|
| A (steady) | +10% | +10% | +10% | $121.00 |
| B (volatile) | +60% | −40% | +10% | $96.00 |

Same average, but B *lost money*. Volatility ate the return.

So the real objective is:

> **Maximize long-run compound growth after costs and taxes, without ever risking a loss you can't recover from or can't stomach.**

### 1.2 Losses hurt more than gains help

| Loss | Gain needed to get back to even |
|---|---|
| −10% | +11% |
| −25% | +33% |
| −50% | +100% |
| −75% | +300% |
| −90% | +900% |
| −100% | Impossible. You are out of the game. |

**The first rule of the maths: avoid ruin.** A strategy with a small chance of total loss will hit that loss eventually if you run it long enough.

### 1.3 Where returns actually come from

Every return comes from one of three sources. Be honest about which one you are relying on:

| Source | What it is | Is it reliable? |
|---|---|---|
| **Risk premia** | Getting paid for bearing a risk others avoid (owning stocks, value stocks, selling insurance via options, etc.) | **Yes, on average over long periods**, but it can disappear for 10+ years at a time |
| **Behavioural edges** | Exploiting predictable human mistakes (overreaction, slow reaction to news, chasing trends) | **Partly**. Edges like momentum have lasted for decades but shrink once well known |
| **Pure alpha / information** | Knowing something sooner or better than the market | **Very rarely for individuals**. Hedge funds with satellites and microsecond trading compete here |

A maths-first investor builds mostly on **risk premia**, adds a few **well-documented behavioural edges**, and assumes they have **no information edge** unless proven otherwise.

### 1.4 "Pure maths" doesn't mean ignoring sentiment

Sentiment isn't the enemy; **unmeasured, gut-feel decisions** are. Some of the best-documented strategies are sentiment measured with numbers:
- **Momentum** is crowd behaviour turned into a number (prices that have risen keep rising for a while).
- **Value** is pessimism turned into a number (unloved stocks are cheap).
- **Volatility premium** is fear turned into a number (people overpay for insurance).

The rule: **sentiment is allowed only when it is turned into a measurable signal, tested, and applied mechanically.**

### 1.5 Mental models to keep

1. **Think in expected value and distributions, not predictions.** "What is the range of outcomes and how likely is each?" beats "What will the market do?"
2. **Judge the process, not the outcome.** A good decision can lose money; a bad one can win. Judge over 50+ decisions, not one.
3. **Base rates first.** Before believing an edge exists, ask how often strategies like it have worked historically. (Most active funds underperform their index over 10–15 years.)
4. **Every backtest lies a little.** Assume real-world results will be noticeably worse than any backtest.
5. **Costs and taxes are guaranteed; returns are not.** Cutting 1% of costs is a certain +1%. Finding 1% of extra return is uncertain.
6. **Diversification is the only free lunch.** Combining return sources that don't move together raises compound return by reducing volatility drag.
7. **Rules are written in calm times and followed in panics.** The strategy is only as good as your ability to stick to it during a −30% year.

---

## Part 2: The maths toolkit

### 2.1 Sharpe ratio: return per unit of risk

```
Sharpe = (Return − Risk-free rate) ÷ Volatility
```

This is the main score for comparing strategies. Rough guide for long-term strategies:

| Sharpe | Meaning |
|---|---|
| 0.3–0.4 | Typical for a stock index over the long run |
| 0.5–0.8 | Good diversified portfolio |
| 1.0+ | Excellent, rare over long periods. Be suspicious of any backtest above ~1.5 |

**Key insight:** if you have a high-Sharpe portfolio, you can use **leverage** to scale it up to the return you want. A high Sharpe at low risk plus moderate leverage beats a low Sharpe at high risk.

### 2.2 Kelly criterion: how much to bet / how much leverage

The Kelly formula gives the fraction of your wealth (or leverage) that **maximizes long-run compound growth**:

```
Optimal leverage (Kelly)  f* = (Expected return − Risk-free rate) ÷ Volatility²
Long-run excess growth    g  = f × (μ − r) − ½ × f² × σ²
```

**Example:** stock market excess return 5% per year, volatility 16%.

| Leverage | Excess growth per year | Comment |
|---|---|---|
| 0.5× | 2.2% | Half invested |
| 1.0× | 3.7% | Plain index fund |
| **1.95× (full Kelly)** | **4.9%** | Mathematical maximum, with brutal drawdowns |
| 3.9× (2× Kelly) | **≈ 0%** | **Same growth as cash, with enormous risk** |
| 5× | −7.0% | Guaranteed long-run destruction |

Three lessons:
1. **More leverage stops helping past Kelly and then destroys wealth.** At 2× Kelly, you get the growth of cash with the risk of a casino.
2. **The inputs are uncertain.** If the true premium is 3% instead of 5%, Kelly drops to 1.17×, and 1.95× is now over-betting.
3. **Use half-Kelly or less.** It gives about 75% of the maximum growth with far smaller drawdowns. Here that means about 1.0×, i.e. **plain, unleveraged stock ownership is already close to optimal for a stocks-only portfolio**. Leverage makes sense mainly for *diversified, lower-volatility* portfolios with a higher Sharpe.

### 2.3 Diversification maths

Portfolio volatility depends on correlation:

```
σ_portfolio² = w₁²σ₁² + w₂²σ₂² + 2·w₁·w₂·ρ·σ₁·σ₂
```

- Correlation `ρ = 1`: no benefit.
- Correlation `ρ = 0`: risk falls a lot.
- Correlation `ρ < 0`: the best hedge.

**N uncorrelated strategies with equal Sharpe S combine to a Sharpe of about S × √N.** Four uncorrelated sources each with Sharpe 0.4 → combined ≈ 0.8. This is why combining *different* return sources matters more than finding the "best" one.

**Warning:** correlations jump towards 1 in crashes. Stocks of every country fall together in a panic. True diversifiers are things like **high-quality government bonds, trend-following, and cash**, not more stocks.

### 2.4 Volatility targeting

Scale your position down when markets get volatile and up when they are calm:

```
Position size = Target volatility ÷ Current measured volatility
```

Volatility clusters (calm periods follow calm, wild periods follow wild), so this tends to **reduce drawdowns and improve Sharpe**, especially for stocks. It is also the mechanical, sentiment-free way to "reduce risk when things look scary".

### 2.5 Testing whether an edge is real

| Trap | What it is | Defence |
|---|---|---|
| **Overfitting** | Tuning rules until the backtest looks great | Few parameters; test on data the rules never saw (out-of-sample) |
| **Multiple testing** | Try 100 strategies, ~5 look "significant" by luck | Count every idea tried; demand much stronger evidence (t-stat > 3, not 2) |
| **Look-ahead bias** | Using data that wasn't available at the time | Use **point-in-time** data (our Magic Formula screener currently does *not*. It uses today's financials) |
| **Survivorship bias** | Testing only on companies that still exist | Include delisted / bankrupt companies |
| **Costs ignored** | Backtest assumes free trading | Include commissions, bid-ask spread, slippage, taxes |
| **Edge decay** | Published anomalies shrink | Academic research (McLean & Pontiff, 2016) found anomaly returns fall substantially (roughly a third or more) after publication. Haircut every published result |

**Minimum track length:** a strategy with a true Sharpe of 0.5 needs roughly **16 years** of data before you can be ~95% confident it isn't luck (t-stat ≈ Sharpe × √years). This is why short backtests and hot streaks prove almost nothing.

---

## Part 3: The menu: every strategy, judged by evidence

Rated on: **long-term evidence**, **expected premium**, **main risk**, and **fit for an individual investor**.

### 3.1 Core building blocks

| Strategy | Evidence | Why it pays | Main risk | Verdict |
|---|---|---|---|---|
| **Global stock index** (US + international) | Very strong (100+ years, dozens of countries) | Equity risk premium: paid for bearing business risk | 50%+ crashes; decade-long flat periods | **Foundation of the portfolio** |
| **Government bonds** (high quality) | Strong | Term premium; tend to rise when stocks crash in recessions | Inflation shocks (2022: stocks and bonds fell together) | **Main diversifier** |
| **Cash / T-bills** | N/A | Risk-free rate | Inflation | Dry powder + margin of safety |

### 3.2 Factor premia (systematic tilts)

| Factor | Evidence | Why it pays | Main risk | Verdict |
|---|---|---|---|---|
| **Value** (cheap stocks, e.g. Magic Formula's earnings yield) | Strong long term, but underperformed from ~2007–2020 | Risk + overreaction to bad news | Can lag for 10+ years | **Use, combined with quality** |
| **Quality / profitability** (e.g. Magic Formula's ROC) | Strong | Market underprices boring, steady profits | Crowding | **Use** |
| **Momentum** (recent winners keep winning, 3–12 months) | Very strong, across almost every market | Slow reaction to information, herding | Sudden "momentum crashes" during sharp rebounds | **Use, small and diversified** |
| **Low volatility** | Good | Investors chase lottery-like stocks and overpay | Rate sensitivity, crowding | Optional |
| **Size** (small caps) | Weak once quality is controlled for | Mixed | Junk small caps drag returns down | Only combined with quality |

**Value and momentum tend to move in opposite directions**, so combining them smooths the ride, a direct application of section 2.3.

### 3.3 Alternative return sources (low correlation with stocks)

| Strategy | Evidence | Why it pays | Main risk | Verdict |
|---|---|---|---|---|
| **Trend following / managed futures** (long what's rising, short what's falling across stocks, bonds, currencies, commodities) | Strong, 100+ years of evidence | Behavioural (slow reaction), plus a "crisis alpha" tendency | Long flat or losing periods in choppy markets | **Excellent diversifier**. Did well in 2008 and 2022 |
| **Carry** (own higher-yielding assets, fund with lower-yielding ones) | Good across asset classes | Compensation for crash risk | Sharp losses in crises | Mostly via professional funds |
| **Volatility risk premium** (selling options, e.g. cash-secured puts) | Good | Investors overpay for insurance | Large losses in crashes; correlated with stocks | **Small sleeve**, follow the options framework |
| **Merger arbitrage / event-driven** | Moderate | Insurance against deals failing | Deal breaks cluster in crises | Optional, mostly via funds |

### 3.4 Leverage: the tool, not the strategy

Leverage multiplies whatever you apply it to, including mistakes. Ways to get it:

| Method | Cost | Key risk |
|---|---|---|
| **Margin loan** | Broker interest rate (often high for retail) | Margin calls force selling at the bottom |
| **Futures** (e.g. S&P 500 futures) | Close to the risk-free rate; most efficient | Needs knowledge; daily settlement |
| **Options** (deep in-the-money calls, box spreads for borrowing) | Close to risk-free rate | Complexity |
| **Leveraged ETFs** (2×, 3×) | Fees ~1% + borrowing costs | **Daily reset + volatility drag** (below) |
| **Capital-efficient "stacked" ETFs** (e.g. 90% stocks + 60% bonds/futures in one fund) | Moderate | Product-specific risk |

**Leveraged ETF maths.** A fund that resets to L× leverage every day has a long-run compound return of roughly:

```
Compound ≈ L × μ − (L − 1) × r − L² × σ² ÷ 2 − fees
```

With average stock return μ = 8%, borrowing rate r = 4%, volatility σ = 18%:

| Fund | Compound growth per year (before fees) |
|---|---|
| 1× index | ≈ 6.4% |
| 2× ETF | ≈ 5.5% (worse than 1×!) |
| 3× ETF | ≈ 1.4% |

Because volatility drag grows with the **square** of leverage, leveraged ETFs on volatile assets can lose money over time even when the index rises. They only win in strong, steady, low-volatility uptrends.

**The maths-correct way to use leverage:** apply **modest leverage (1.2–1.5×) to a diversified, high-Sharpe portfolio** (stocks + bonds + trend), never to a single stock or a concentrated bet.

### 3.5 International diversification

- The US is ~60%+ of global stock market value. A US-only portfolio is a big bet on one country.
- **Precedent:** Japan's stock market peaked in 1989 and took about 34 years to regain that level (in price terms). Single-country risk is real, even for the world's leading economy at the time.
- Valuation differences (e.g. lower price-to-earnings ratios outside the US) predict **higher long-term returns** for cheaper markets, but are useless for timing within a few years.
- **Currency:** unhedged foreign stocks add currency risk but also diversification. Foreign *bonds* should usually be currency-hedged (otherwise currency swings dominate the bond's returns).

**Rule:** hold international stocks roughly in line with global market weights or with a modest home bias, set by rules, not by headlines.

### 3.6 News-based and geopolitical strategies

The honest maths:

| Approach | Evidence for individuals | Why |
|---|---|---|
| Trading on headlines | **Very poor** | News is priced in within seconds to minutes by algorithms reading the same feeds |
| Predicting geopolitical events (wars, elections, tariffs) | **Very poor** | Experts forecast these barely better than chance, and even correct predictions often get the market reaction wrong |
| **Post-earnings announcement drift** (prices keep moving in the direction of an earnings surprise for weeks) | Documented, but weaker today | Slow reaction to information |
| **Systematic sentiment / news signals** (measured, tested, rules-based) | Some evidence at the professional level | Requires data, testing, low costs |
| **Using geopolitics for risk management** | **Good use** | Not to predict, but to make sure the portfolio survives many scenarios |

**How to use news and geopolitics correctly:**
1. **Scenario-test, don't predict.** Ask: "What happens to my portfolio in a war, an oil shock, a 1970s-style inflation, a 2008-style crisis, a Japan-style lost decade?" Make sure no single scenario causes ruin.
2. **Diversify across regimes.** Stocks for growth, bonds for deflationary crashes, trend-following and commodities/gold for inflationary shocks, cash for flexibility.
3. **Let price-based signals respond for you.** Trend-following and volatility targeting automatically cut risk when a crisis shows up in prices, with no need to predict it.

### 3.7 What to avoid (negative expected value after costs)

- Frequent stock picking based on tips, forums, or TV
- Buying options as lottery tickets (most expire worthless; the volatility premium works *against* buyers)
- Holding leveraged ETFs long-term on volatile assets
- High-fee products (2%+ fees) without an evidenced, uncorrelated edge
- Market timing based on predictions of recessions, elections, or interest rates

---

## Part 4: The plan: putting it together

### 4.1 Architecture: core + satellites + risk overlay

```
┌──────────────────────────────────────────────────────────────────┐
│                         RISK OVERLAY                             │
│   Volatility targeting · drawdown limits · position-size caps    │
│                                                                  │
│  ┌──────────────────────────┐   ┌─────────────────────────────┐  │
│  │  CORE  (~60–70%)         │   │  SATELLITES  (~30–40%)      │  │
│  │                          │   │                             │  │
│  │  Global stocks (US+intl) │   │  Value + quality (Magic     │  │
│  │  High-quality bonds      │   │    Formula)                 │  │
│  │                          │   │  Momentum                   │  │
│  │  Cheap index ETFs,       │   │  Trend following            │  │
│  │  rebalanced by rule      │   │  Options premium (puts)     │  │
│  └──────────────────────────┘   └─────────────────────────────┘  │
│                                                                  │
│        Optional: modest leverage (1.2–1.5×) on the whole mix     │
└──────────────────────────────────────────────────────────────────┘
```

### 4.2 Example allocation (illustrative, not a recommendation)

| Sleeve | Weight | Implementation | Role |
|---|---|---|---|
| Global stock index | 40% | US + international index ETFs (~60/40 split) | Equity premium |
| High-quality bonds | 20% | Treasury / aggregate bond ETF, intermediate duration | Crash diversifier |
| Value + quality stocks | 12% | Magic Formula top 20–30, rebalanced yearly | Factor premia |
| Momentum | 8% | Momentum ETF or rules-based screen | Factor premium, offsets value |
| Trend following | 15% | Managed futures ETF | Crisis diversifier |
| Options premium | 5% | Cash-secured puts on Magic Formula names | Volatility risk premium |

**Why these weights:** the goal is to balance **risk**, not dollars. Stocks are far more volatile than bonds, so a 50/50 dollar split is still roughly 85–90% stock *risk*. Adding trend-following and bonds spreads risk across sources that react differently to crises.

### 4.3 Rules (written now, followed always)

| Rule | Setting |
|---|---|
| **Rebalance** | Once a year, or when any sleeve drifts more than ±5 percentage points from target |
| **Single-stock cap** | ≤ 5% of portfolio |
| **Sector cap** | ≤ 25% of the stock-picking sleeves |
| **Volatility target** | If portfolio volatility measured over the past ~60 days rises above ~1.5× normal, scale satellites down proportionally |
| **Leverage** | Optional, max 1.5×, only on the diversified total, only via low-cost methods (futures or capital-efficient funds) |
| **Drawdown review** | At −20% from peak: check that each sleeve is behaving as its history says it should. **Not** a signal to sell everything |
| **Kill rule for a strategy** | Retire a sleeve only if it performs worse than its *worst historical period* (by a clear margin) **and** its economic reason no longer holds |
| **Taxes** | Prefer holding winners > 1 year; harvest losses; put high-turnover sleeves (options, momentum) in tax-advantaged accounts |
| **No discretionary overrides** | Any change to the rules waits 30 days and is written down with the reason |

### 4.4 Implementation roadmap for this repo

| Phase | Goal | Deliverable |
|---|---|---|
| **1. Data** | Reliable, bias-free history | Point-in-time fundamentals and prices, including delisted stocks (paid data such as Sharadar / Compustat, or careful SEC EDGAR filings by filing date) |
| **2. Backtester** | Honest testing | Monthly rebalancing engine with costs, slippage, and taxes; walk-forward tests |
| **3. Sleeves** | Test each strategy alone | Magic Formula (point-in-time), momentum, trend-following, cash-secured put rules |
| **4. Portfolio** | Combine sleeves | Correlation matrix, risk-parity or volatility-weighted mix, Kelly-based leverage check |
| **5. Risk overlay** | Survive bad scenarios | Volatility targeting; stress tests (1973–74, 2000–02, 2008, 2020, 2022) |
| **6. Paper trade** | Check reality vs backtest | 3–6 months of simulated live trading |
| **7. Go live small** | Real money, low size | Start at 25–50% of target size, scale up quarterly if behaving as expected |
| **8. Review** | Continuous improvement | Quarterly report: returns by sleeve, Sharpe, drawdowns, deviations from rules |

### 4.5 What realistic success looks like

- A well-built diversified portfolio might reasonably target long-run returns **somewhat above** a plain global stock index **with smaller drawdowns**, not dramatically higher returns.
- Expect **several years in a row** where some sleeves lose money and the whole portfolio lags the S&P 500. That is the cost of diversification, not a sign of failure.
- The biggest real-world gains usually come from **staying invested, keeping costs and taxes low, and never being forced to sell at the bottom**, not from clever signals.

---

## Part 5: One-page summary

1. **Objective:** maximize long-run *compound* growth after costs and taxes, and avoid ruin.
2. **Volatility is a cost:** compound return ≈ average − ½·volatility².
3. **Build on risk premia** (stocks, bonds, value, quality, momentum, trend, volatility selling), not predictions.
4. **Diversify across return sources that react differently to crises**; that raises compound return more than finding the "best" strategy.
5. **Size positions with maths:** half-Kelly or less, volatility targeting, hard caps.
6. **Leverage only a diversified, high-Sharpe portfolio, modestly and cheaply.** Avoid holding leveraged ETFs long-term.
7. **Use news and geopolitics for scenario testing, not prediction.**
8. **Test honestly:** point-in-time data, out-of-sample, costs included, haircut every backtest.
9. **Write the rules down and follow them**, especially when it hurts.
10. **Judge the process over years, not the outcome over months.**

---

*This document is for education only and is not financial advice. All figures are illustrative. Past performance and historical evidence do not guarantee future results. Consider consulting a licensed financial adviser before investing.*
