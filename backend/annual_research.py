"""Annual capital efficiency and financial health on documented analyst inputs."""
from datetime import date
from math import isfinite, prod
from operator import gt, lt
from typing import Literal

from pydantic import Field, model_validator

from backend.company_directory import Company
from backend.projection import BoundedInput, Number, REVIEWED, SourceText
from backend.valuation import Amount


class Balance(BoundedInput):
    end: date
    source: SourceText
    assets: Amount | None = None
    common_equity: Number | None = None
    current_assets: Amount | None = None
    current_liabilities: Amount | None = None
    operating_assets: Amount | None = None
    operating_liabilities: Amount | None = None
    cash_and_equivalents: Amount | None = None
    liquid_short_term_investments: Amount | None = None
    trade_receivables: Amount | None = None
    interest_bearing_debt: Amount | None = None
    total_long_term_debt_including_current: Amount | None = None


class FiscalYear(BoundedInput):
    end: Balance
    source: SourceText
    revenue: Number | None = None
    gross_profit: Number | None = None
    common_net_income: Number | None = None
    net_income_before_extraordinary_items: Number | None = None
    operating_cash_flow: Number | None = None
    compatible_pretax_income: Number | None = None
    operating_ebit: Number | None = None
    operating_cash_taxes: Number | None = None
    depreciation_amortization: Amount | None = None
    gross_interest_expense: Amount | None = None
    issued_common_equity: bool | None = None


class AnnualResearch(BoundedInput):
    ticker: str = Field(pattern=r"^[A-Z0-9][A-Z0-9.-]{0,19}$")
    cik: str = Field(pattern=r"^[0-9]{10}$")
    currency: Literal["USD"]
    basis: Literal["us-gaap-general-corporate"]
    scope_source: SourceText
    opening: Balance
    years: list[FiscalYear] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def consecutive_years(self):
        closing_dates = [self.opening.end, *(year.end.end for year in self.years)]
        if any(not 350 <= (end - start).days <= 380 for start, end in zip(closing_dates, closing_dates[1:])):
            raise ValueError("Use consecutive fiscal years with opening and closing balances in chronological order.")
        return self


def signed_sum(*amounts):
    return None if None in amounts else sum(amounts)


def negate(value):
    return None if value is None else -value


def positive_average(a, b):
    return (a + b) / 2 if a is not None and b is not None and a > 0 and b > 0 else None


def ratio(numerator, denominator):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    result = numerator / denominator
    return result if isfinite(result) else None


def compare(predicate, left, right):
    return None if left is None or right is None else int(predicate(left, right))


def capital(balance):
    return signed_sum(balance.operating_assets, negate(balance.operating_liabilities))


def calculate_year(opening, year, prior):
    closing = year.end
    avg_assets = positive_average(opening.assets, closing.assets)
    avg_common_equity = positive_average(opening.common_equity, closing.common_equity)
    common_margin = ratio(year.common_net_income, year.revenue)
    turnover = ratio(year.revenue, avg_assets) if year.revenue is not None and year.revenue > 0 else None
    multiplier = ratio(avg_assets, avg_common_equity)
    dupont = [common_margin, turnover, multiplier]
    # Use a compatible pretax subtotal for the same common-income and operating basis.
    five_part = [ratio(year.common_net_income, year.compatible_pretax_income),
                 ratio(year.compatible_pretax_income, year.operating_ebit),
                 ratio(year.operating_ebit, year.revenue), turnover, multiplier]
    if year.compatible_pretax_income is not None and year.compatible_pretax_income <= 0:
        five_part[1] = None

    open_capital, close_capital = capital(opening), capital(closing)
    avg_capital = positive_average(open_capital, close_capital)
    nopat = signed_sum(year.operating_ebit, negate(year.operating_cash_taxes))
    net_debt = signed_sum(closing.interest_bearing_debt, negate(closing.cash_and_equivalents))
    ebitda = signed_sum(year.operating_ebit, year.depreciation_amortization)
    quick_assets = signed_sum(closing.cash_and_equivalents, closing.liquid_short_term_investments, closing.trade_receivables)
    health_metrics = {
        "opening_asset_roa": ratio(year.net_income_before_extraordinary_items, opening.assets),
        "opening_asset_cfo": ratio(year.operating_cash_flow, opening.assets),
        "long_term_leverage": ratio(closing.total_long_term_debt_including_current, avg_assets),
        "current_ratio": ratio(closing.current_assets, closing.current_liabilities),
        "gross_margin": ratio(year.gross_profit, year.revenue),
        "opening_asset_turnover": ratio(year.revenue, opening.assets) if year.revenue is not None and year.revenue > 0 else None,
    }

    signals = {
        "positive_roa": compare(gt, health_metrics["opening_asset_roa"], 0),
        "positive_cfo": compare(gt, health_metrics["opening_asset_cfo"], 0),
        "improving_roa": compare(gt, health_metrics["opening_asset_roa"], prior.get("opening_asset_roa")),
        "cash_flow_exceeds_earnings": compare(gt, health_metrics["opening_asset_cfo"], health_metrics["opening_asset_roa"]),
        "falling_leverage": compare(lt, health_metrics["long_term_leverage"], prior.get("long_term_leverage")),
        "improving_liquidity": compare(gt, health_metrics["current_ratio"], prior.get("current_ratio")),
        "no_common_issuance": None if year.issued_common_equity is None else int(not year.issued_common_equity),
        "improving_gross_margin": compare(gt, health_metrics["gross_margin"], prior.get("gross_margin")),
        "improving_turnover": compare(gt, health_metrics["opening_asset_turnover"], prior.get("opening_asset_turnover")),
    }
    # Return the value only when the full component set is available and its product is finite.
    def product(values):
        value = None if None in values else prod(values)
        return value if value is not None and isfinite(value) else None

    return {"opening_end": opening.end.isoformat(), "fiscal_close": closing.end.isoformat(),
            "dupont": {"common_roe": ratio(year.common_net_income, avg_common_equity),
                       "common_margin": common_margin, "asset_turnover": turnover, "equity_multiplier": multiplier,
                       "three_part_roe": product(dupont), "five_part_roe": product(five_part),
                       "common_income_to_pretax": five_part[0], "pretax_to_operating_ebit": five_part[1],
                       "operating_ebit_margin": five_part[2]},
            "capital_efficiency": {"opening_invested_capital_usd": open_capital, "closing_invested_capital_usd": close_capital,
                                   "average_invested_capital_usd": avg_capital, "nopat_usd": nopat, "roic": ratio(nopat, avg_capital),
                                   "capital_turnover": ratio(year.revenue, avg_capital)},
            "ratios": {"quick_ratio": ratio(quick_assets, closing.current_liabilities),
                       "interest_coverage": ratio(year.operating_ebit, year.gross_interest_expense),
                       "net_debt_usd": net_debt, "net_debt_to_ebitda": ratio(net_debt, ebitda)},
            "health": {"score": sum(signals.values()) if None not in signals.values() else None, "signals": signals,
                       "operands": health_metrics, "missing_signals": [key for key, value in signals.items() if value is None]}}


def analyze_annual_inputs(request: AnnualResearch, directory: dict[str, Company]):
    issuer = directory.get(request.ticker)
    result = {"methodology_version": "cfie-annual-research-1", "currency": "USD", "inputs": request.model_dump(mode="json"),
              "ratio_unit": "decimal fraction or multiple", "mode": "analyst-assisted", "years": []}
    if issuer is None or issuer.cik != request.cik:
        return {**result, "mode": "unavailable", "reason": "The listing and issuer do not match the supplied directory."}
    if issuer.cik.lstrip("0") not in REVIEWED:
        return {**result, "mode": "unavailable", "reason": "The issuer has no reviewed general-corporate basis."}
    opening, prior = request.opening, {}
    for year in request.years:
        row = calculate_year(opening, year, prior)
        result["years"].append(row)
        opening, prior = year.end, row["health"]["operands"]
    return result
