#!/usr/bin/env python3
"""Generate synthetic brokerage statements (fake holdings) for testing rebalance.py."""
from pathlib import Path

import pandas as pd
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

OUT = Path(__file__).resolve().parent / "fixtures"
OUT.mkdir(exist_ok=True)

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
print("fixtures written to", OUT)
