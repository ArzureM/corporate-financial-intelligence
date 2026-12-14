"""Contracts and evidence resolution for the stateless corporate valuation endpoint."""
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from backend import projection
from backend.projection import BoundedInput, ProjectionRequest, SourceText, Whole
from src.valuation_engine import BRIDGE_SIGNS, component_wacc, discount, equity_bridge, sensitivity

Amount = Annotated[float, Field(ge=0, le=1e15, allow_inf_nan=False)]
Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
DiscountRate = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
Close = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Mode = Literal["automated", "analyst-assisted", "unavailable"]
Method = Literal["growth", "ev_ebit", "ev_ebitda"]
ScenarioName = Literal["base", "optimistic", "pessimistic"]


class Direct(BoundedInput):
    mode: Literal["direct"]
    rate: DiscountRate
    source: SourceText


class Components(BoundedInput):
    mode: Literal["components"]
    source: SourceText
    risk_free: float = Field(ge=-1, le=1)
    premium: Fraction
    beta: float = Field(ge=-5, le=10)
    debt_cost: Fraction
    tax: Fraction
    equity: Amount
    debt: Amount
    preferred: Amount
    preferred_cost: Fraction | None = None


class Terminal(BoundedInput):
    method: Method
    value: float = Field(gt=-1, le=100)
    source: SourceText


class Grid(BoundedInput):
    wacc_steps: Whole = Field(default=2, ge=0, le=5)
    terminal_steps: Whole = Field(default=2, ge=0, le=5)
    wacc_increment: float = Field(default=.01, ge=1e-6, le=1)
    terminal_increment: float = Field(ge=1e-6, le=100)


class Bridge(BoundedInput):
    ticker: str = Field(pattern=r"^[A-Z0-9.\-]{1,20}$")
    anchor_end: Close
    currency: Literal["USD"]
    share_basis: Literal["period_end_common"]
    source: SourceText
    cash: Amount | None = None
    nonoperating_assets: Amount | None = None
    debt: Amount | None = None
    preferred: Amount | None = None
    nci: Amount | None = None
    other_claims: Amount | None = None
    shares: Whole | None = Field(default=None, ge=1, le=10**15)


class ValuationRequest(BoundedInput):
    projection: ProjectionRequest
    scenario: ScenarioName
    wacc: Annotated[Direct | Components, Field(discriminator="mode")]
    terminal: Terminal
    grid: Grid
    bridge: Bridge | None = None

    @model_validator(mode="after")
    def check_grid(self):
        if self.terminal.method == "growth" and self.grid.terminal_increment > 1:
            raise ValueError("Growth increments must be at most 100 percentage points.")
        return self


class CapitalResult(BoundedInput):
    rate: float
    weights: dict[str, float] | None = None
    cost_of_equity: float | None = None
    after_tax_debt_cost: float | None = None


class DiscountYear(BoundedInput):
    year: int
    fcff: float
    discount_factor: float
    present_value: float


class DCF(BoundedInput):
    schedule: list[DiscountYear]
    pv_fcff: float
    terminal_metric: float
    terminal_value: float
    pv_terminal: float
    enterprise_value: float
    terminal_share: float | None


class Cell(BoundedInput):
    wacc: float
    terminal_input: float
    base: bool
    enterprise_value: float | None
    reason: str | None


class BridgeItem(BoundedInput):
    value: float | None
    kind: Literal["reported", "missing", "analyst"]
    source: str | None


class ValuationResult(BoundedInput):
    ticker: str
    anchor_end: str
    methodology_version: Literal["cfie-dcf-1"]
    projection_version: str
    freshness: dict[str, str | None]
    source_revision: str | None
    units: dict[str, str]
    scenario: ScenarioName
    projection_mode: Mode
    mode: Mode
    missing: list[str]
    warnings: list[str]
    wacc: CapitalResult
    dcf: DCF | None
    bridge: dict[str, BridgeItem]
    equity_value: float | None
    per_share: float | None
    equity_missing: list[str]
    per_share_reason: str | None
    per_share_reason_code: Literal["share_class_review", "unreviewed_security", "enterprise_unavailable",
                                   "incomplete_bridge", "missing_shares"] | None
    sensitivity: list[Cell]
    assumptions: ValuationRequest
    # Retain the existing projection engine's reported facts, derived operands and analyst sources.
    model_provenance: dict[str, Any]


def reported_shares(frame, company, model):
    if not projection.share_eligibility(company)["reported_allowed"]:
        return None
    end = model["anchor_end"]
    revenue = model["history"]["Revenue"]
    statements = frame.attrs.get("period_statements")
    if not statements or not revenue["verified"]:
        return None
    row = next((r for r in reversed(statements.modeling.annual) if r["end"].date().isoformat() == end), None)
    cell = row["cells"].get("Period-End Shares Outstanding", {}) if row else {}
    reference = projection.audit_references().get((company.ticker, end, "Period-End Shares Outstanding"))
    value = cell.get("value")
    if (reference and cell.get("status") == "reported" and cell.get("unit") == "shares"
            and cell.get("end") == end and not cell.get("start") and cell.get("cik") == company.cik.lstrip("0")
            and projection.fact_accessions(cell) == projection.fact_accessions(revenue["fact"]) == {reference[3]}
            and value is not None and 1 <= value <= 1e15 and float(value).is_integer()
            and abs(value - reference[0]) <= reference[1]):
        return BridgeItem(value=value, kind="reported", source=reference[2])
    return None


def bridge_evidence(frame, company, model, inputs, warnings):
    values = {key: BridgeItem(value=None, kind="missing", source=None) for key in (*BRIDGE_SIGNS, "shares")}
    shares = reported_shares(frame, company, model)
    if shares:
        values["shares"] = shares
    if inputs is None:
        return values
    if inputs.ticker != company.ticker or inputs.anchor_end != model["anchor_end"]:
        warnings.append("Bridge issuer or fiscal close differs from the FCFF anchor. Analyst bridge inputs were excluded.")
        return values
    for key in values:
        value = getattr(inputs, key)
        if value is not None:
            if key == "shares" and not model["share_eligibility"]["eligible"]:
                warnings.append("Analyst share count excluded. " + model["share_eligibility"]["reason"])
                continue
            values[key] = BridgeItem(value=value, kind="analyst", source=inputs.source)
    return values


def value_company(frame, company, inputs):
    capital = inputs.wacc
    if isinstance(capital, Direct):
        wacc = CapitalResult(rate=capital.rate)
    else:
        wacc = CapitalResult(**component_wacc(**capital.model_dump(exclude={"source", "mode"})))
    terminal = inputs.terminal
    if terminal.method == "growth" and wacc.rate - terminal.value < 1e-12:
        raise ValueError("Terminal growth must be below WACC.")
    if terminal.method != "growth" and terminal.value <= 0:
        raise ValueError("Exit multiple must be positive.")
    model = projection.run_model(frame, company, inputs.projection)
    case = model["scenarios"].get(inputs.scenario, {})
    missing = [model["blocked"]] if model["blocked"] else list(case["missing"])
    warnings = list(case.get("warnings", []))
    bridge = bridge_evidence(frame, company, model, inputs.bridge, warnings)
    dcf, equity, per_share, cells = None, None, None, []
    equity_missing = [key for key in BRIDGE_SIGNS if bridge[key].value is None]
    if not missing:
        try:
            dcf = discount(case["rows"], wacc.rate, terminal.method, terminal.value)
        except ValueError as error:
            missing.append(str(error))
        if dcf:
            cells = sensitivity(case["rows"], wacc.rate, terminal.method, terminal.value, inputs.grid)
            equity, per_share, equity_missing = equity_bridge(dcf["enterprise_value"], {k: v.value for k, v in bridge.items()})
            if dcf["terminal_share"] is None:
                warnings.append("Terminal share is undefined for nonpositive enterprise value.")
            elif dcf["terminal_share"] >= .75:
                warnings.append("At least 75% of enterprise value comes from discounted terminal value.")
            if any(row["fcff"] < 0 for row in case["rows"]):
                warnings.append("The schedule includes negative projected FCFF.")
            if equity is not None and equity < 0:
                warnings.append("Senior claims exceed the value available to common equity. The signed residual is shown.")
    share_reason = model["share_eligibility"]["reason"]
    reason_code = model["share_eligibility"]["reason_code"]
    if not reason_code:
        if not dcf:
            reason_code, share_reason = "enterprise_unavailable", "Enterprise valuation unavailable."
        elif equity is None:
            reason_code, share_reason = "incomplete_bridge", "Complete the equity bridge."
        elif per_share is None:
            reason_code, share_reason = "missing_shares", "Supply compatible period-end common shares."
    return ValuationResult(ticker=company.ticker, anchor_end=model["anchor_end"], methodology_version="cfie-dcf-1",
                           projection_version=model["methodology_version"], scenario=inputs.scenario,
                           freshness=model["freshness"], source_revision=model["source_revision"],
                           units={"amounts": "USD", "per_share": "USD/share", "shares": "period-end share count",
                                  "rates": "decimal fraction", "exit_multiple": "times final-year metric"},
                           projection_mode=case.get("mode", "unavailable"), mode="analyst-assisted" if dcf else "unavailable",
                           missing=missing, warnings=warnings, wacc=wacc, dcf=dcf, bridge=bridge, equity_value=equity,
                           per_share=per_share, equity_missing=equity_missing, per_share_reason=share_reason,
                           per_share_reason_code=reason_code, sensitivity=cells, assumptions=inputs,
                           model_provenance={k: case[k] for k in ("opening", "drivers", "revenue_forecast") if k in case})
