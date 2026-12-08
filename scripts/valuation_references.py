"""Rebuild the independent Phase 2B worked examples using Decimal arithmetic and audited revenue."""
import csv
from decimal import Decimal as D, getcontext
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/fixtures/phase2b-valuations.json"
getcontext().prec = 50
M = D(1000000)
SOURCE = "Hypothetical analyst assumptions for independent numerical verification."
# Margin, D&A, gross capex, opening/closing operating working capital as fractions of revenue.
CASES = {"AAPL": ("growth", ".025", ".30", ".03", ".04", "-.04"),
         "COST": ("ev_ebit", "12", ".04", ".015", ".02", ".02"),
         "TSLA": ("ev_ebitda", "8", ".08", ".06", ".07", ".05")}


def generate():
    with (ROOT / "research/filing_reference.csv").open() as handle:
        apple = next(r for r in csv.DictReader(handle) if r["ticker"] == "AAPL" and r["metric"] == "Revenue"
                     and r["period_end"] == "2026-09-26")
    anchors = {"AAPL": (apple["period_end"], D(apple["value_usd"]), apple["filing_url"])}
    with (ROOT / "research/release-reconciliation.csv").open() as handle:
        for row in csv.DictReader(handle):
            if row["ticker"] in ("COST", "TSLA") and row["metric"] == "Revenue" and row["status"] == "direct match":
                anchors[row["ticker"]] = row["period"], D(row["filing_usd_millions"]) * M, row["filing_url"]
    result = {}
    for ticker, (method, terminal_input, margin, da, capex, wc) in CASES.items():
        end, sales, filing = anchors[ticker]
        terminal_input, margin, da, capex, wc = map(D, (terminal_input, margin, da, capex, wc))
        projection = {"anchor_end": end, "horizon": 3, "opening_revenue": {"value": sales, "source": filing},
                      "opening_working_capital": {"value": sales * wc, "source": SOURCE}}
        capital = dict(mode="components", source=SOURCE, risk_free=D(".04"), premium=D(".05"), beta=D("1.2"),
                       debt_cost=D(".06"), tax=D(".25"), equity=750*M, debt=200*M, preferred=50*M, preferred_cost=D(".075"))
        weights = [D(".75"), D(".20"), D(".05")]
        ke = D(".04") + D("1.2") * D(".05")
        kd = D(".06") * (1 - D(".25"))
        rate = weights[0]*ke + weights[1]*kd + weights[2]*D(".075")
        if ticker == "COST":
            rate = D(".0925")
            capital = dict(mode="direct", source=SOURCE, rate=rate)
        bridge = dict(ticker=ticker, anchor_end=end, currency="USD", share_basis="period_end_common", source=SOURCE,
                      cash=30*M, nonoperating_assets=10*M, debt=200*M, preferred=50*M, nci=3*M, other_claims=0, shares=100*M)
        step = D(".005") if method == "growth" else D(1)
        expected = {}
        for name, growth, adjustment in [("base", ".04", "0"), ("optimistic", ".06", ".01"), ("pessimistic", ".01", "-.01")]:
            g, operating = D(growth), margin + D(adjustment)
            tax = D(".25")
            drivers = dict(growth=g, operating_margin=operating, tax_rate=tax, da_ratio=da, capex_ratio=capex,
                           working_capital_ratio=wc)
            projection[name] = {"revenue_method": "manual", "source": SOURCE, "years": [drivers]*3}
            flows = []
            for t in (1, 2, 3):
                current = sales * (1 + g)**t
                prior = sales * (1 + g)**(t-1)
                flows.append(current * (operating * (1-tax) + da - capex) - (current-prior)*wc)
            metric = flows[-1] if method == "growth" else current * (operating + (da if method == "ev_ebitda" else 0))
            grid = []
            for dr in (-1, 0, 1):
                for dm in (-1, 0, 1):
                    r, m = rate + dr * D(".01"), terminal_input + dm * step
                    tv = metric * (1+m)/(r-m) if method == "growth" else metric*m
                    # Sum (cashflow + terminal proceeds in the last year) / (1+r)^year.
                    ev = sum((f + (tv if i == 3 else 0))/(1+r)**i for i, f in enumerate(flows, 1))
                    grid.append(dict(wacc=r, terminal_input=m, enterprise_value=ev))
                    if dr == dm == 0:
                        div = [(1+r)**i for i in (1, 2, 3)]
                        pv = [f/d for f, d in zip(flows, div)]
                        equity = ev + (30+10-200-50-3)*M
                        expected[name] = dict(factors=[1/d for d in div], flows=flows, discounted=pv,
                                              terminal_metric=metric, terminal_value=tv, pv_terminal=tv/div[-1],
                                              pv_fcff=sum(pv), enterprise_value=ev, terminal_share=tv/div[-1]/ev,
                                              equity_value=equity, per_share=equity/(100*M))
            expected[name]["sensitivity"] = grid
        result[ticker] = {"request": dict(projection=projection, scenario="base", wacc=capital, bridge=bridge,
                                          terminal=dict(method=method, value=terminal_input, source=SOURCE),
                                          grid=dict(wacc_steps=1, terminal_steps=1, wacc_increment=D(".01"), terminal_increment=step)),
                          "rate": rate, "capm": ke, "after_tax_cost": kd, "weights": weights, "expected": expected}
    return result


if __name__ == "__main__":
    OUT.write_text(json.dumps(generate(), default=float, indent=2) + "\n", encoding="utf-8")
