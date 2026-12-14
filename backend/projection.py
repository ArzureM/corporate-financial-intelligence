"""Resolve and trace inputs for the projection API."""
import csv
from types import MappingProxyType
from typing import Annotated, Literal

import pandas as pd
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from backend.company_directory import ROOT
from backend.data import freshness
from backend.derived_cache import RevisedFiles
from src.forecast_engine import ForecastEngine
from src.issuer import canonical_cik
from src.projection_engine import DRIVERS, FORMULAS, project

SPECIALIZED = {"bank", "insurance", "real estate"}
# An issuer may have reviewed FCFF inputs without a reviewed per-share basis.
# Exact listing, permission to use a matched Phase 1B reported denominator.
SECURITIES = MappingProxyType({
    "320193": ("AAPL", True), "789019": ("MSFT", False), "1018724": ("AMZN", False),
    "909832": ("COST", True), "93410": ("CVX", False), "1045810": ("NVDA", True),
    "1318605": ("TSLA", True), "104169": ("WMT", False), "34088": ("XOM", True),
    "1652044": (None, False), "1326801": (None, False), "1403161": (None, False),
})
REVIEWED = frozenset(SECURITIES)
WC_ASSETS = ("Trade Receivables", "Inventory", "Prepaid Expenses")
WC_LIABILITIES = ("Trade Payables", "Accrued Liabilities", "Current Contract Liabilities")
FIELD_NAMES = ("Revenue", "Operating Income", "Pretax Income", "Income Tax Expense",
               "Depreciation and Amortization", "Gross Capital Expenditure", *WC_ASSETS, *WC_LIABILITIES)
SCENARIOS = ("base", "optimistic", "pessimistic")
TAX_NOTICE = ("EBIT × (1 − tax rate) is a simplified operating tax approximation. For a loss, a positive rate "
              "implies an immediate tax benefit. Enter an explicit zero if no current benefit is assumed. "
              "Book effective rates can reflect deferred taxes and special items. NOL and cash tax schedules are outside this model.")


class BoundedInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


def whole_number(value):
    """JSON 1 and 1.0 are both whole numbers. Booleans must stay distinct."""
    return int(value) if type(value) is float and value.is_integer() else value


Whole = Annotated[int, BeforeValidator(whole_number)]


SourceText = Annotated[str, Field(min_length=1, max_length=280, pattern=r"\S")]
Number = Annotated[float, Field(ge=-1e15, le=1e15, allow_inf_nan=False)]
Rate = Annotated[float, Field(ge=-10, le=10, allow_inf_nan=False)]
PositiveRate = Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)]
TaxRate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Growth = Annotated[float, Field(ge=-1, le=10, allow_inf_nan=False)]


class AnalystValue(BoundedInput):
    value: Number
    source: SourceText


class AnnualDrivers(BoundedInput):
    growth: Growth | None = None
    operating_margin: Rate | None = None
    tax_rate: TaxRate | None = None
    da_ratio: PositiveRate | None = None
    capex_ratio: PositiveRate | None = None
    working_capital_ratio: Rate | None = None


class Scenario(BoundedInput):
    revenue_method: Literal["statistical", "manual"] = "statistical"
    source: SourceText | None = None
    years: list[AnnualDrivers] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_inputs(self):
        if any(row.model_dump(exclude_none=True) for row in self.years) and not self.source:
            raise ValueError("Analyst assumptions require a source description.")
        if any((row.growth is not None) != (self.revenue_method == "manual") for row in self.years):
            raise ValueError("Supply annual growth for each manual revenue year only.")
        return self


class ProjectionRequest(BoundedInput):
    anchor_end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    horizon: Whole = Field(5, ge=1, le=5)
    opening_revenue: AnalystValue | None = None
    opening_working_capital: AnalystValue | None = None
    base: Scenario
    optimistic: Scenario
    pessimistic: Scenario

    @model_validator(mode="after")
    def check_horizon(self):
        if any(len(getattr(self, name).years) != self.horizon for name in SCENARIOS):
            raise ValueError("Each scenario must have one assumptions row per forecast year.")
        if self.opening_revenue is not None and self.opening_revenue.value <= 0:
            raise ValueError("Opening revenue must be positive.")
        return self


def read_audit_references(modeling_audit, *sources):
    result = {}
    with modeling_audit.open(encoding="utf-8", newline="") as audit:
        for row in csv.DictReader(audit):
            if row["view"] == "annual" and row["result"] == "matched":
                result[row["issuer"], row["period_end"], row["metric"]] = (
                    float(row["reference_value"]), float(row["reference_precision_tolerance"]), row["reference_filing_url"],
                    row["reference_accession_digits"],
                )
    for path in sources:
        with path.open(encoding="utf-8", newline="") as audit:
            for row in csv.DictReader(audit):
                if row["metric"] != "Revenue" or row.get("basis") == "derived":
                    continue
                if row.get("status") not in (None, "direct match"):
                    continue
                url = row["filing_url"]
                amount = float(row["value_usd"]) if "value_usd" in row else float(row["filing_usd_millions"]) * 1e6
                result[row["ticker"], row.get("period_end", row.get("period")), "Revenue"] = (
                    amount, 0, url, url.split("/")[-2],
                )
    return MappingProxyType(result)


projection_audit = RevisedFiles(read_audit_references)


def audit_references():
    return projection_audit.get(ROOT / "docs" / "PHASE-1B-RECONCILIATION.csv",
                                ROOT / "research" / "filing_reference.csv",
                                ROOT / "research" / "release-reconciliation.csv")


def fact_accessions(cell):
    if cell.get("accession"):
        return {cell["accession"].replace("-", "")}
    return {item for part in cell.get("operands", ()) for item in fact_accessions(part)}


def evidence(value, kind, source, **details):
    return {"value": value, "kind": kind, "source": source, **details}


def historical_inputs(frame, company):
    engine = frame.attrs.get("period_statements")
    end = frame.index[-1].date().isoformat()
    latest = next((row for row in reversed(engine.modeling.annual) if row["end"].date().isoformat() == end), None) if engine else None
    cells = latest["cells"] if latest else {}
    history = {}
    references = audit_references()
    for name in FIELD_NAMES:
        cell = cells.get(name, {})
        value = cell.get("value")
        if name == "Revenue" and not cell and pd.notna(frame.iloc[-1].get(name)):
            value = float(frame.iloc[-1][name])
        reference = references.get((company.ticker, end, name))
        accessions = fact_accessions(cell)
        verified = bool(reference and value is not None and abs(value - reference[0]) <= reference[1]
                        and accessions == {reference[3]} and frame.attrs.get("source_mode") != "stale"
                        and not frame.attrs.get("refresh_failure"))
        history[name] = evidence(value, "historical" if value is not None else "missing",
                                 frame.attrs.get("source"), verified=verified,
                                 filing_url=reference[2] if verified else cell.get("filing_url"), fact=cell)
    return end, latest, history


def baseline_inputs(history, company):
    def usable(*names):
        return all(history[name]["verified"] for name in names)

    def historical_ratio(numerator, denominator, *, nonnegative=False):
        if (not usable(numerator, denominator)
                or fact_accessions(history[numerator]["fact"]) != fact_accessions(history[denominator]["fact"])):
            return None
        top, bottom = [history[name]["value"] for name in (numerator, denominator)]
        if bottom <= 0 or (nonnegative and top < 0):
            return None
        return evidence(top / bottom, "derived_historical", numerator + " ÷ " + denominator,
                        operands={name: history[name] for name in (numerator, denominator)})

    revenue = history["Revenue"] if usable("Revenue") and history["Revenue"]["value"] > 0 else None
    nwc = None
    if usable(*WC_ASSETS, *WC_LIABILITIES):
        operands = {name: history[name] for name in (*WC_ASSETS, *WC_LIABILITIES)}
        filing_sets = {tuple(sorted(fact_accessions(item["fact"]))) for item in operands.values()}
        if len(filing_sets) == 1:
            value = sum(operands[name]["value"] for name in WC_ASSETS) - sum(operands[name]["value"] for name in WC_LIABILITIES)
            nwc = evidence(value, "derived_historical", "Operating current assets minus operating current liabilities", operands=operands)
    tax = historical_ratio("Income Tax Expense", "Pretax Income", nonnegative=True)
    da = historical_ratio("Depreciation and Amortization", "Revenue", nonnegative=True)
    tag = history["Depreciation and Amortization"]["fact"].get("tag")
    if tag == "DepreciationAmortizationAndAccretionNet" or company.ticker in {"CVX", "XOM"}:
        da = None
    return {
        "opening_revenue": revenue, "opening_working_capital": nwc,
        "operating_margin": historical_ratio("Operating Income", "Revenue"),
        "tax_rate": tax if tax and tax["value"] <= 1 else None,
        "da_ratio": da, "capex_ratio": historical_ratio("Gross Capital Expenditure", "Revenue", nonnegative=True),
        "working_capital_ratio": (evidence(nwc["value"] / revenue["value"], "derived_historical",
                                           "Historical operating working capital ÷ revenue", operands=[nwc, revenue])
                                  if revenue and nwc else None),
    }


def share_eligibility(company):
    try:
        cik = canonical_cik(company.cik).lstrip("0")
    except ValueError:
        cik = None
    symbol, reported = SECURITIES.get(cik, (None, False))
    code = reason = None
    if cik in SECURITIES and symbol is None:
        code = "share_class_review"
        reason = "A reviewed economic basis across common share classes is required."
    elif symbol is None or symbol != company.ticker.upper():
        code = "unreviewed_security"
        reason = "The selected security has no reviewed per-share basis."
    return {"eligible": code is None, "reported_allowed": code is None and reported,
            "reason_code": code, "reason": reason}


def eligibility(frame, company):
    if company.cik.lstrip("0") == "18230":
        return "Consolidated Caterpillar includes financing operations. A nonfinancial segment basis is required."
    if frame.attrs.get("industry_profile") in SPECIALIZED or company.cik.lstrip("0") in {"19617", "731766", "726728"}:
        return "This issuer requires a specialized financial or real-estate methodology."
    if company.cik.lstrip("0") not in REVIEWED or frame.attrs.get("predecessor"):
        return "General corporate modeling is limited to reviewed issuer scopes."
    return None


def readiness(frame, company):
    end, latest, history = historical_inputs(frame, company)
    blocked = eligibility(frame, company)
    defaults = baseline_inputs(history, company) if not blocked else {}
    gaps = [name for name, value in defaults.items() if value is None]
    if not blocked:
        try:
            ForecastEngine(frame)
        except ValueError as error:
            gaps.append(str(error))
    return {"freshness": freshness(frame), "source_revision": frame.attrs.get("source_revision"),
            "anchor_end": end, "anchor_start": latest["start"] if latest else None, "history": history,
            "defaults": defaults, "missing": gaps, "blocked": blocked, "share_eligibility": share_eligibility(company),
            "mode": "unavailable" if blocked or gaps else "automated", "tax_notice": TAX_NOTICE}


def run_model(frame, company, request):
    state = readiness(frame, company)
    if request.anchor_end != state["anchor_end"]:
        raise ValueError("The selected historical anchor has changed. Reload financial inputs.")
    scenarios = {}
    if not state["blocked"]:
        # All statistical cases in this request have one history, anchor, method and horizon.
        estimates, reason = statistical_path(frame, request, state["defaults"])
        for name in SCENARIOS:
            scenarios[name] = run_scenario(request, getattr(request, name), state, estimates, reason)
    return {**state, "ticker": company.ticker, "horizon": request.horizon, "formulas": FORMULAS,
            "methodology_version": "cfie-fcff-1", "units": {"amounts": "USD", "rates": "decimal fraction"},
            "scenarios": scenarios, "assumptions": request.model_dump()}


def statistical_path(frame, request, defaults):
    if not any(getattr(request, name).revenue_method == "statistical" for name in SCENARIOS):
        return None, None
    opening = request.opening_revenue.value if request.opening_revenue else (defaults["opening_revenue"] or {}).get("value")
    if opening is None:
        return None, None
    try:
        if float(frame["Revenue"].iloc[-1]) != opening:
            return None, "The statistical forecast requires the same revenue anchor as the financial model."
        estimates, _ = ForecastEngine(frame).forecast(horizon=request.horizon)
        if int(estimates.iloc[0]["Fiscal Year"]) != int(request.anchor_end[:4]) + 1:
            return None, "Statistical forecast periods do not align with the selected annual anchor."
        return estimates, None
    except (ValueError, TypeError) as error:
        return None, str(error)


def run_scenario(request, scenario, state, estimates, forecast_error):
    defaults = state["defaults"]
    opening = {
        name: evidence(manual.value, "analyst", manual.source) if manual else defaults[name]
        for name in ("opening_revenue", "opening_working_capital") for manual in (getattr(request, name),)
    }
    missing = [name for name, value in opening.items() if value is None]
    annual = []
    uses_analyst = any(item and item["kind"] == "analyst" for item in opening.values())
    for i, row in enumerate(scenario.years, start=1):
        inputs = {}
        for name in (*DRIVERS, "growth") if scenario.revenue_method == "manual" else DRIVERS:
            manual = getattr(row, name)
            item = evidence(manual, "analyst", scenario.source) if manual is not None else defaults.get(name)
            if item is None:
                missing.append(f"Year {i}: {name}")
            elif item["kind"] == "analyst":
                uses_analyst = True
            inputs[name] = item
        annual.append(inputs)
    forecast = None
    statistical = None
    if scenario.revenue_method == "statistical" and opening["opening_revenue"]:
        if forecast_error:
            missing.append(forecast_error)
        else:
            forecast = estimates["Forecast Revenue"].tolist()
            statistical = {"kind": "statistical_forecast", "source": "CFIE ForecastEngine",
                           "model": str(estimates.iloc[0]["Model"]), "values": forecast}
    rows = [] if missing else project(int(request.anchor_end[:4]), opening["opening_revenue"]["value"],
                                     opening["opening_working_capital"]["value"],
                                     [{name: item["value"] for name, item in inputs.items()} for inputs in annual],
                                     forecast=forecast)
    if not missing and any(row["ebit"] < 0 and inputs["tax_rate"]["value"] > 0
                           and inputs["tax_rate"]["kind"] != "analyst"
                           for row, inputs in zip(rows, annual, strict=True)):
        missing.append("A projected operating loss requires an explicit analyst tax assumption.")
        rows = []
    warnings = (["Negative EBIT with a positive tax rate assumes an immediate operating tax benefit."]
                if any(row["operating_tax"] < 0 for row in rows) else [])
    return {"mode": "unavailable" if missing else "analyst-assisted" if uses_analyst else "automated",
            "missing": missing, "warnings": warnings, "opening": opening, "drivers": annual,
            "revenue_forecast": statistical, "rows": rows}
