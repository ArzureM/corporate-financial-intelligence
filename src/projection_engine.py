"""Corporate operating projections. Amounts are USD and rates are decimal fractions."""
from math import isfinite

DRIVERS = ("operating_margin", "tax_rate", "da_ratio", "capex_ratio", "working_capital_ratio")
FORMULAS = {
    "revenue": "Prior revenue × (1 + annual growth), or selected statistical forecast",
    "ebit": "Revenue × operating margin",
    "operating_tax": "EBIT × tax rate",
    "nopat": "EBIT × (1 − tax rate)",
    "da": "Revenue × D&A ratio",
    "gross_capex": "Revenue × gross CapEx ratio",
    "working_capital": "Revenue × operating working capital ratio",
    "change_working_capital": "Ending operating working capital − prior operating working capital",
    "fcff": "NOPAT + D&A − gross CapEx − change in operating working capital",
}


def project(anchor_year, opening_revenue, opening_working_capital, assumptions, *, forecast=None):
    if opening_revenue <= 0:
        raise ValueError("Opening revenue must be positive.")
    if forecast is not None and len(forecast) != len(assumptions):
        raise ValueError("Forecast length must match the selected horizon.")
    rows = []
    revenue, working_capital = opening_revenue, opening_working_capital
    for i, drivers in enumerate(assumptions):
        revenue = revenue * (1 + drivers["growth"]) if forecast is None else forecast[i]
        ebit = revenue * drivers["operating_margin"]
        tax = ebit * drivers["tax_rate"]
        nopat = ebit * (1 - drivers["tax_rate"])
        da = revenue * drivers["da_ratio"]
        capex = revenue * drivers["capex_ratio"]
        next_working_capital = revenue * drivers["working_capital_ratio"]
        delta = next_working_capital - working_capital
        cells = dict(revenue=revenue, ebit=ebit, operating_tax=tax, nopat=nopat, da=da,
                     gross_capex=capex, working_capital=next_working_capital,
                     change_working_capital=delta, fcff=nopat + da - capex - delta)
        if not all(isfinite(value) for value in cells.values()) or revenue < 0:
            raise ValueError("Projection produced a nonfinite amount or negative revenue.")
        rows.append({"year": anchor_year + i + 1, **cells})
        working_capital = next_working_capital
    return rows
