"""Local, analyst-sourced USD market observations and trailing peer valuation."""
from collections import Counter
from datetime import date
from math import fsum, isfinite
from statistics import quantiles
from typing import Literal

from pydantic import AwareDatetime, Field

from backend.company_directory import Company
from backend.projection import BoundedInput, REVIEWED, SourceText, share_eligibility
from backend.valuation import Amount
from src.valuation_engine import BRIDGE_SIGNS, equity_bridge


class Quote(BoundedInput):
    date: date
    close_time: AwareDatetime
    raw_close_usd: Amount = Field(ge=0.000001)
    source: SourceText


class CommonShares(BoundedInput):
    date: date
    available: AwareDatetime
    count: int = Field(strict=True, ge=1, le=10**15)
    single_class_source: SourceText


class TrailingFinancials(BoundedInput):
    start: date
    end: date
    filed: date
    source: SourceText
    revenue: float | None = Field(default=None, ge=-1e15, le=1e15)
    ebit: float | None = Field(default=None, ge=-1e15, le=1e15)
    depreciation_amortization: Amount | None = None
    earnings_attributable_to_common: float | None = Field(default=None, ge=-1e15, le=1e15)


class Adjustments(BoundedInput):
    date: date
    source: SourceText
    cash: Amount | None = None
    nonoperating_assets: Amount | None = None
    debt: Amount | None = None
    preferred: Amount | None = None
    nci: Amount | None = None
    other_claims: Amount | None = None


class Observations(BoundedInput):
    ticker: str = Field(pattern=r"^[A-Z0-9][A-Z0-9.-]{0,19}$")
    cik: str = Field(pattern=r"^[0-9]{10}$")
    quote: Quote | None = None
    shares: CommonShares | None = None
    ttm: TrailingFinancials | None = None
    adjustments: Adjustments | None = None


class AdjustedClose(BoundedInput):
    date: date
    adjusted_close: Amount = Field(ge=0.000001)


class BetaInputs(BoundedInput):
    ticker: str = Field(pattern=r"^[A-Z0-9][A-Z0-9.-]{0,19}$")
    benchmark: SourceText
    basis: Literal["monthly-dividend-and-split-adjusted"]
    instrument_source: SourceText
    benchmark_source: SourceText
    instrument: list[AdjustedClose] = Field(max_length=61)
    market: list[AdjustedClose] = Field(max_length=61)


class MarketResearch(BoundedInput):
    as_of: date
    currency: Literal["USD"]
    basis: Literal["us-gaap-general-corporate"]
    peer_selection: SourceText
    subject: Observations
    peers: list[Observations] = Field(max_length=12)
    beta_inputs: BetaInputs | None = None


MULTIPLES = ("ev_revenue", "ev_ebit", "ev_ebitda", "price_earnings")


def monthly_beta(inputs: BetaInputs, as_of: date):
    """Use matched month-end price pairs without crossing gaps in either series."""
    def index(series):
        points = {}
        for point in series:
            month = point.date.year * 12 + point.date.month
            if month in points or point.date >= as_of:
                return None
            points[month] = point
        return points

    stock, market = index(inputs.instrument), index(inputs.market)
    if stock is None or market is None:
        return {"value": None, "pairs": 0, "reason": "Provide unique completed month-end observations before the valuation date."}
    close_month = as_of.year * 12 + as_of.month
    months = sorted(month for month in stock.keys() & market.keys()
                    if close_month - 61 <= month < close_month and stock[month].date == market[month].date)
    dates = []
    returns = []
    latest_return = None
    for previous, current in zip(months, months[1:]):
        if current == previous + 1:
            latest_return = current
            dates.append(stock[current].date.isoformat())
            returns.append((stock[current].adjusted_close / stock[previous].adjusted_close - 1,
                            market[current].adjusted_close / market[previous].adjusted_close - 1))
    result = {"value": None, "pairs": len(returns), "return_end_dates": dates, "reason": None}
    if len(returns) < 24:
        result["reason"] = "At least 24 matched monthly returns are required."
    elif close_month - latest_return > 2:
        result["reason"] = "The latest matched month-end is too old."
    else:
        stock_mean, market_mean = [fsum(values) / len(returns) for values in zip(*returns, strict=True)]
        variance = fsum((benchmark - market_mean)**2 for _, benchmark in returns)
        if variance <= 1e-24:
            result["reason"] = "Benchmark return variance is too small to estimate beta."
        else:
            result["value"] = fsum((equity - stock_mean) * (benchmark - market_mean) for equity, benchmark in returns) / variance
    return result


def issuer_metrics(observations: Observations, as_of: date, directory: dict[str, Company]):
    notes = {}
    company = directory.get(observations.ticker)
    if company is None or company.cik != observations.cik or company.cik.lstrip("0") not in REVIEWED:
        reason = "The listing and issuer do not match the supplied directory."
        if company is not None and company.cik == observations.cik:
            reason = "The issuer has no reviewed general-corporate basis."
        return {"market_equity_usd": None, "enterprise_value_usd": None, "metrics": dict.fromkeys(MULTIPLES),
                "multiples": dict.fromkeys(MULTIPLES), "adjustments": {}, "reasons": {"issuer": reason}}

    quote, shares, ttm, adjustments = observations.quote, observations.shares, observations.ttm, observations.adjustments
    market_equity = None
    if not share_eligibility(company)["eligible"]:
        notes["market_equity"] = "The listing lacks a reviewed single common class."
    elif (quote is None or shares is None or quote.date != as_of or quote.close_time.date() != as_of
          or shares.date != as_of or shares.available > quote.close_time):
        notes["market_equity"] = "Same-session raw close and compatible share count available by that close are required."
    else:
        market_equity = quote.raw_close_usd * shares.count

    bridge = adjustments.model_dump(include=BRIDGE_SIGNS.keys()) if adjustments and adjustments.date == as_of else {}
    enterprise = None
    if all(bridge.get(key) is not None for key in BRIDGE_SIGNS):
        if market_equity is not None:
            enterprise = fsum([market_equity] + [-bridge[key] * sign for key, sign in BRIDGE_SIGNS.items()])
    else:
        notes["bridge"] = "Every adjustment requires same-date evidence, including explicit zeros."

    metrics = dict.fromkeys(MULTIPLES)
    if (ttm is None or not 350 <= (ttm.end - ttm.start).days + 1 <= 380
            or not ttm.end <= ttm.filed < as_of or (as_of - ttm.end).days > 185):
        notes["ttm"] = "A comparable trailing fiscal year ending within 185 days and filed before the valuation date is required."
    else:
        ebitda = (ttm.ebit + ttm.depreciation_amortization
                  if ttm.ebit is not None and ttm.depreciation_amortization is not None else None)
        metrics = dict(zip(MULTIPLES, (ttm.revenue, ttm.ebit, ebitda, ttm.earnings_attributable_to_common), strict=True))

    multiples = dict.fromkeys(MULTIPLES)
    for name, denominator in metrics.items():
        numerator = market_equity if name == "price_earnings" else enterprise
        if denominator is None or denominator < .01:
            notes[name] = "A comparable trailing denominator of at least one US cent is required."
        elif numerator is None or numerator <= 0:
            notes[name] = "A positive compatible valuation numerator is required."
        elif not isfinite(numerator / denominator):
            notes[name] = "The multiple exceeds the supported numerical range."
        else:
            multiples[name] = numerator / denominator
    return {"market_equity_usd": market_equity, "enterprise_value_usd": enterprise, "metrics": metrics,
            "multiples": multiples, "adjustments": bridge, "reasons": notes}


def compare_market_inputs(request: MarketResearch, directory: dict[str, Company]):
    counts = Counter(peer.cik for peer in request.peers)
    peers = []
    subject = issuer_metrics(request.subject, request.as_of, directory)
    for observations in request.peers:
        result = issuer_metrics(observations, request.as_of, directory)
        if observations.cik == request.subject.cik or counts[observations.cik] > 1:
            result["multiples"] = dict.fromkeys(MULTIPLES)
            result["reasons"]["sample"] = "Subject or duplicate issuer."
        peers.append({"ticker": observations.ticker, "cik": observations.cik, **result})

    implied = {}
    for name in MULTIPLES:
        values = [peer["multiples"][name] for peer in peers if peer["multiples"][name] is not None]
        result = {"sample": len(values), "multiples": None, "enterprise_usd": None, "equity_usd": None, "reason": None}
        denominator = subject["metrics"][name]
        if len(values) < 3:
            result["reason"] = "At least three distinct eligible peer issuers are required."
        else:
            bands = dict(zip(("lower_quartile", "median", "upper_quartile"), quantiles(values, method="inclusive"), strict=True))
            result["multiples"] = bands
            if denominator is None or denominator < .01:
                result["reason"] = "The subject requires a comparable trailing denominator of at least one US cent."
            else:
                amounts = {key: value * denominator for key, value in bands.items()}
                if not all(map(isfinite, amounts.values())):
                    result["reason"] = "The implied valuation exceeds the supported numerical range."
                elif name == "price_earnings":
                    result["equity_usd"] = amounts
                else:
                    result["enterprise_usd"] = amounts
                    equity = {key: equity_bridge(amount, subject["adjustments"])[0] for key, amount in amounts.items()}
                    if equity["median"] is not None:
                        result["equity_usd"] = equity
                    else:
                        result["reason"] = "The subject's equity bridge is incomplete."
        implied[name] = result
    beta = None
    if request.beta_inputs:
        company = directory.get(request.subject.ticker)
        if (request.beta_inputs.ticker != request.subject.ticker or company is None
                or company.cik != request.subject.cik or not share_eligibility(company)["eligible"]):
            beta = {"value": None, "pairs": 0, "reason": "Beta requires a matching reviewed security."}
        else:
            beta = monthly_beta(request.beta_inputs, request.as_of)
    return {"methodology_version": "cfie-comparables-1", "mode": "analyst-assisted", "as_of": request.as_of.isoformat(),
            "currency": request.currency, "inputs": request.model_dump(mode="json"), "subject": subject,
            "peers": peers, "implied": implied, "beta": beta}
