# Story-driven valuation (the Damodaran way)

Aswath Damodaran values a company in four moves:

1. **Tell its story** in a few sentences, and test it: is it *possible*, *plausible*, *probable*?
2. **Turn the story into a few numbers:** revenue growth, operating margin, how much it must reinvest to grow,
   and how risky it is.
3. **Value the cash flows those numbers produce** (a discounted cash flow, DCF).
4. **Compare value with price**, as a range, and re-value when the story changes.

This folder does steps 2–4 for you, so you can spend your time on step 1.

```mermaid
flowchart LR
    S["📝 <b>Your story</b><br/>what it sells, how big,<br/>why it wins"] --> N["🔢 <b>3 scenarios</b><br/>growth · margin ·<br/>sales-to-capital"]
    D["📊 <b>Data</b><br/>Yahoo: last 12 months<br/>Damodaran: industry + rates"] --> N
    N --> V["💵 <b>Value per share</b><br/>pessimistic · base · optimistic<br/>+ simulated range"]
    V --> Z{"Price vs range"}
    Z -->|below pessimistic| B["🟢 buy zone"]
    Z -->|inside| H["🟡 hold"]
    Z -->|above optimistic| T["🔴 don't buy / trim"]
    classDef a fill:#eef4ff,stroke:#3b6fd8,color:#14213d
    classDef b fill:#f3ecff,stroke:#7b4fd6,color:#2a1657
    class S,D,N a
    class V,Z b
```

## Use it

```bash
python valuation/value.py new WMT           # start a story, pre-filled with the last 12 months and industry data
#   edit the file it prints: write the story, what would break it, and the 3 scenarios
python valuation/value.py run WMT           # value range vs today's price (also saved as a report)
python valuation/value.py list              # every story you have: price, range, zone, how old the story is
python valuation/value.py industries semi   # Damodaran's industry names (to set `industry:`)

python valuation/value.py run valuation/examples/COST.yaml   # a finished example (Costco)
```

Your stories are **your opinions about companies you may own**, so they're kept outside the repo,
readable only by you: `~/.local/share/investing-tools/valuations/` (or `$VALUATION_HOME`).

## The numbers you choose

| In the story file | Meaning | Where to look |
|---|---|---|
| `growth` | revenue growth per year, years 1–5; it then fades to the economy's rate by year 10 | market size × the share you believe it can win |
| `target_margin` | pre-tax operating margin once the story has played out | the best companies in its industry |
| `sales_to_capital` | $ of new revenue per $1 reinvested (factories, R&D, acquisitions) | the company's own history and its industry's |

Everything else has a sensible default, computed from this month's data:

- **Cost of capital:** the industry's beta and debt mix (Damodaran, updated each January) re-priced with
  this month's 10-year Treasury rate and implied equity risk premium. After year 10 it moves to the market average.
- **Growth after year 10:** the 10-year Treasury rate, and never more. No company outgrows the economy forever.
- **Reinvestment after year 10:** just enough to grow, at a return equal to the cost of capital (no lasting edge).
  Set `terminal_roic` higher only if the story has a moat that lasts forever.
- **Tax:** today's effective rate, moving to 25% by year 10.
- **Chance of failure:** `failure_prob` (0 by default; use it for young or heavily indebted companies).

## What the report tells you

- **Value per share** in each scenario, and how far today's price is from it.
- **The zone:** below the pessimistic value (buy zone, if you trust the story), inside the range (hold),
  or above the optimistic value (don't buy; consider trimming).
- **What the price assumes:** the growth rate that would make the base case worth exactly today's price.
  If that number looks absurd next to the company's history, the market's story is more optimistic than yours.
- **A simulated range:** 2,000 draws with each number picked between your pessimistic and optimistic
  values. It's narrower than the scenario range, because all-bad or all-good at once is unlikely.
- **Plausibility checks**, Damodaran style:
  - a margin far above both today's and the industry's;
  - growth that is unusually cheap compared with the industry;
  - 25%+ growth for five years;
  - **growth that destroys value**, where return on capital is below the cost of capital;
  - a value that rests mostly on the years after year 10.

## Limits

- Banks, insurers and brokers are refused. Debt is their raw material, so free cash flow to the firm
  doesn't describe them. Damodaran values them with dividend or excess-return models.
- Only companies that report in US dollars (no foreign ADRs yet).
- Not modelled: employee stock options, loss carry-forwards, cross-holdings.
- Treat the industry warnings as questions to answer in your story, not as errors.

## Where the data comes from

- **Yahoo Finance** (via `yfinance`): revenue and operating income summed over the last four quarters, the tax rate,
  debt (leases excluded, to match the margin definition), cash, share count and price. It receives the ticker only.
- **[Damodaran Online](https://pages.stern.nyu.edu/~adamodar/)**: industry averages (`margin.xls`, `capex.xls`,
  `wacc.xls`), the US ticker → industry list (`indname.xlsx`) and the implied equity risk premium by month
  (`ERPbymonth.xlsx`). They're downloaded on first use and cached in `~/.cache/investing-tools/damodaran/`, and
  never committed. The data is his; please cite him.

## Learn more from Damodaran

- *The Little Book of Valuation* (short) and *Narrative and Numbers* (the story → numbers method).
- His blog, [Musings on Markets](https://aswathdamodaran.blogspot.com/), where he values real companies step by step.
- His free valuation course on YouTube, and his spreadsheets (including the "Ginzu" DCF this model follows).

For education only. **Not investment advice.**

## Tests

```bash
python valuation/tests/test_value.py      # offline: fake data, checks the DCF against the textbook formula
```
