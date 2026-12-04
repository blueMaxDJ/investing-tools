#!/usr/bin/env python3
"""Generate synthetic brokerage statements (fake holdings) for testing rebalance.py."""
import sys
from pathlib import Path

import pandas as pd
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

OUT = Path(__file__).resolve().parent / "fixtures"
OUT.mkdir(exist_ok=True)
only = sys.argv[1] if len(sys.argv) > 1 else None   # regenerate just one new fixture

# ── 1. E*TRADE-style CSV (summary block, then positions, CASH + TOTAL rows) ─────
pos = [  # symbol, last, qty, price_paid
    ("AAPL", 200.00, 100, 50.00),     # big winner, over cap
    ("INTC", 20.00, 500, 40.00),      # loser, not in strategy → harvest
    ("TQQQ", 50.00, 100, 30.00),      # leveraged
    ("VOO", 500.00, 40, 300.00),      # US core
    ("BND", 72.00, 100, 75.00),       # bonds
    ("VMFXX", 1.00, 5000, 1.00),      # money market → cash
]
lines = [
    "Account Summary",
    "Account,Net Account Value,Total Gain $,Total Gain %,Day's Gain Unrealized $,"
    "Day's Gain Unrealized %,Available For Withdrawal,Cash Purchasing Power",
]
rows, total_val, total_cost = [], 0.0, 0.0
for s, last, q, pp in pos:
    v, c = last * q, pp * q
    total_val += v
    total_cost += c
    rows.append(f"{s},{last},0.10,0.05,{q:.4f},{pp},1.00,{v - c:.4f},"
                f"{(v - c) / c * 100:.4f},{v:.4f}")
cash = 1234.56
total_val += cash
lines.append(f'"Individual Brokerage -9999",{total_val:.2f},0,0,0,0,{cash},{cash}')
lines += ["", "", "View Summary - All Positions", "Filters applied: ",
          "Symbol,Security type(s),Sort by,Sort order,", ",All,Value $,Asc,", "",
          "Symbol,Last Price $,Change $,Change %,Quantity,Price Paid $,Day's Gain $,"
          "Total Gain $,Total Gain %,Value $"]
lines += rows
lines.append(f"CASH,,,,,,,,,{cash},")
lines.append(f"TOTAL,,,,,{total_cost:.2f},0,0,0,{total_val:.2f},")
lines += ["", "", "", "Generated at Nov 20 2026 04:00 PM ET"]
(OUT / "etrade_like.csv").write_text("\n".join(lines) + "\n")

# ── 2. Schwab-style XLSX (title rows above header, Roth IRA) ──────────────────
data = [
    ["Positions for account Roth IRA ...4321 as of 11/21/2026", "", "", "", "", "", ""],
    ["", "", "", "", "", "", ""],
    ["Symbol", "Description", "Quantity", "Price", "Market Value", "Cost Basis",
     "Gain/Loss $"],
    ["VXUS", "VANGUARD TOTAL INTL STOCK ETF", "200", "$65.00", "$13,000.00",
     "$11,000.00", "$2,000.00"],
    ["MTUM", "ISHARES MSCI USA MOMENTUM FACTOR ETF", "30", "$200.00", "$6,000.00",
     "$5,000.00", "$1,000.00"],
    ["ZZZF", "MYSTERY GROWTH INDEX FUND", "50", "$40.00", "$2,000.00", "$2,100.00",
     "($100.00)"],
    ["Cash & Cash Investments", "", "", "", "$800.00", "", ""],
    ["Account Total", "", "", "", "$21,800.00", "", ""],
]
pd.DataFrame(data).to_excel(OUT / "schwab_like.xlsx", header=False, index=False)

# ── 3. Fidelity-style PDF (table, money market, short put, Total) ────────────
doc = SimpleDocTemplate(str(OUT / "fidelity_like.pdf"), pagesize=landscape(letter))
ss = getSampleStyleSheet()
tbl = [
    ["Symbol", "Description", "Quantity", "Last Price", "Current Value",
     "Cost Basis Total"],
    ["SPAXX**", "HELD IN MONEY MARKET", "", "", "$9,500.00", ""],
    ["VTI", "VANGUARD TOTAL STOCK MARKET ETF", "50", "$300.00", "$15,000.00",
     "$10,000.00"],
    ["DBMF", "IMGP DBI MANAGED FUTURES STRATEGY ETF", "100", "$28.00", "$2,800.00",
     "$3,000.00"],
    ["-XYZ261218P95", "PUT (XYZ) XYZ CORP DEC 18 26 $95", "-1", "$2.00", "-$200.00",
     "-$250.00"],
    ["Total", "", "", "", "$27,100.00", ""],
]
doc.build([Paragraph("Individual - TOD X12345678", ss["Heading2"]),
           Paragraph("Positions as of Nov 25, 2026", ss["Normal"]),
           Spacer(1, 12), Table(tbl)])

# ── 4. Morgan Stanley / E*TRADE "Client Statement" PDF (text lines, no table) ─
from reportlab.pdfgen import canvas

pages = [[
    "CLIENT STATEMENT For the Period October 1-31, 2026",
    "STATEMENT FOR: Beginning Total Value (as of 10/1/26) $14,000.00",
    "JANE Q SAMPLE Ending Total Value (as of 10/31/26) $15,100.00",
    "Self-Directed Brokerage Account JANE Q SAMPLE",
    "Account Detail 999-123456-789",
    "CASH, BANK DEPOSIT PROGRAM AND MONEY MARKET FUNDS",
    "CASH, BDP, AND MMFs 6.62% $1,000.00 —",
    "STOCKS",
    "COMMON STOCKS",
    "Security Description Quantity Share Price Total Cost Market Value Gain/(Loss) Est Ann Income Yield %",
    "EXAMPLE CORP CL A (EXA) Purchases 100.000 $50.000 $3,000.00 $5,000.00 $2,000.00",
    "Reinvestments 2.000 80.00 100.00 20.00",
    "Total 102.000 3,080.00 5,100.00 2,020.00 50.00 0.98",
    "Rating: Morningstar: 1; Asset Class: Equities",
    "SAMPLE INDUSTRIES INC (SMPL) 40.000 25.000 1,200.00 1,000.00 (200.00) — —",
    "Asset Class: Equities",
], [
    "CLIENT STATEMENT For the Period October 1-31, 2026 Page 2 of 2",
    "Self-Directed Brokerage Account JANE Q SAMPLE",
    "Account Detail 999-123456-789",
    "EXCHANGE-TRADED & CLOSED-END FUNDS",
    "Security Description Quantity Share Price Total Cost Market Value Gain/(Loss) Est Ann Income Yield %",
    "VANGUARD S&P 500 ETF (VOO) Purchases 10.000 $600.000 $5,000.00 $6,000.00 $1,000.00",
    "Next Dividend Payable 12/2026; Asset Class: Equities",
    "ACME BUFFER STRATEGY (ABUF) 100.000 20.000 2,100.00 2,000.00 (100.00) — —",
    "Asset Class: Alt",
    "TOTAL VALUE 100.00% $11,380.00 $15,100.00 $3,720.00 $50.00 0.33%",
]]


def text_pdf(name, pages):
    """Write pages of plain text lines (statements whose PDFs have no real tables)."""
    c = canvas.Canvas(str(OUT / name), pagesize=landscape(letter))
    c.setFont("Helvetica", 8)
    for lines in pages:
        y = 570
        for line in lines:
            c.drawString(30, y, line)
            y -= 14
        c.showPage()
    c.save()


if only in (None, "morgan_stanley_like.pdf"):
    text_pdf("morgan_stanley_like.pdf", pages)

# ── 5. E*TRADE Roth IRA: the account type is two lines below the heading ──────
if only in (None, "morgan_stanley_roth_like.pdf"):
    text_pdf("morgan_stanley_roth_like.pdf", [[
        "CLIENT STATEMENT For the Period November 1-30, 2026",
        "JANE Q SAMPLE Ending Total Value (as of 11/30/26) $3,000.00",
        "Self-Directed Retirement Account JANE Q SAMPLE",
        "Account Detail 999-654321-987",
        "Roth IRA",
        "CASH, BDP, AND MMFs 33.33% $1,000.00 —",
        "COMMON STOCKS",
        "Security Description Quantity Share Price Total Cost Market Value Gain/(Loss) Est Ann Income Yield %",
        "EXAMPLE CORP CL A (EXA) 40.000 50.000 1,500.00 2,000.00 500.00 — —",
        "TOTAL VALUE 100.00% $1,500.00 $3,000.00 $500.00 — —",
    ]])

# ── 6. Fidelity "Investment Report": several accounts in one PDF ──────────────
if only in (None, "fidelity_report_like.pdf"):
    text_pdf("fidelity_report_like.pdf", [[
        "INVESTMENT REPORT",
        "November 1, 2026 - November 30, 2026",
        "JANE Q SAMPLE",
        "Your Portfolio Value: $13,100.00",
        "Online Fidelity.com",
    ], [
        "INVESTMENT REPORT",
        "November 1, 2026 - November 30, 2026",
        "Account # 111-222333",
        "Holdings",
        "JANE Q SAMPLE - ROLLOVER IRA",
        "Core Account",
        "Description Nov 1, 2026 Nov 30, 2026 Nov 30, 2026 Nov 30, 2026 Cost Nov 30, 2026 EY (%)",
        "FIDELITY GOVERNMENT MONEY $95.00 100.000 $1.0000 $100.00 not applicable not applicable $3.00",
        "MARKET (SPAXX) 3.000%",
        "Mutual Funds",
        "Stock Funds",
        "FIDELITY ZERO TOTAL MARKET INDEX $9,000.00 400.000 $25.0000 $10,000.00 $8,000.00 $2,000.00 $90.00",
        "(FZROX) 0.900%",
        "Total Holdings $10,100.00 $8,000.00 $2,000.00 $93.00",
        "Activity",
        "11/30 FIDELITY ZERO TOTAL MARKET INDEX 316146000 Reinvestment 1.000 25.00000 -25.00",
    ], [
        "INVESTMENT REPORT",
        "November 1, 2026 - November 30, 2026",
        "Account # Z99-888777",
        "Holdings",
        "JANE Q SAMPLE - INDIVIDUAL - TOD",
        "Stocks",
        "EXAMPLE CORP CL A $2,900.00 60.000 $50.0000 $3,000.00 $2,400.00 $600.00 -",
        "(EXA)",
        "Total Holdings $3,000.00 $2,400.00 $600.00 -",
    ]])

# ── 7. Gusto (Guideline) 401(k) quarterly statement ───────────────────────────
if only in (None, "gusto_401k_like.pdf"):
    text_pdf("gusto_401k_like.pdf", [[
        "Quarterly Statement Q3 2026 Example Co 401(k) Plan",
        "TOTAL RETIREMENT BALANCE",
        "$12,300.00",
        "ACCOUNT PARTICIPANT DATE RANGE PLAN",
        "00X12345-ABCDE Jane Q Sample July 1, 2026 - Plan Sponsor:",
        "support@retirement.gusto.com",
        "FUND START BOUGHT SOLD INCOME ACTIVITY END",
        "VTSAX",
        "$9,000.00 $10,000.00",
        "Vanguard Total Stock $600.00 -$10.00 $50.00 $360.00",
        "45.000 shares 50.000 shares",
        "Market Index Fund Admiral Shares",
        "VTMGX",
        "$2,000.00 $2,299.90",
        "Vanguard Developed Markets Index $250.00 -$2.00 $10.00 $41.90",
        "90.000 shares 100.000 shares",
        "Fund Admiral Shares",
        "VMFXX $0.00 $0.10",
        "$1.00 -$0.90 - -",
        "Vanguard Federal Money Market Fund 0.000 shares 0.100 shares",
        "Total $11,000.00 $851.00 -$12.90 $60.00 $401.90 $12,300.00",
        "ACCOUNT BALANCE AS OF 2026-09-30",
    ]])

print("fixtures written to", OUT)
