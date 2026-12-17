"""Wire contracts for high-impact research responses. Amounts stay in unscaled USD."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.projection import ProjectionRequest


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


CIK = Annotated[str, Field(pattern=r"^[0-9]{10}$")]
FiscalDate = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Amount = Annotated[int | float | None, Field(description="Unscaled USD. Null indicates unavailable.")]


class Overview(Output):
    """Latest annual statement. Percentage values are in percentage points. Industry fields are additive."""
    model_config = ConfigDict(extra="allow")
    ticker: str = Field(alias="Ticker")
    cik: CIK = Field(alias="CIK")
    end: FiscalDate = Field(alias="Fiscal Period End")
    name: str = Field(alias="Directory Name")
    listings: str = Field(alias="Issuer Listings")
    profile: str = Field(alias="Industry Profile")
    revision: str | None = Field(alias="Source Revision")
    source: str | None = Field(alias="Source")
    mode: str | None = Field(alias="Source Mode")
    fetched: str | None = Field(alias="Fetched At")
    freshness: str | None = Field(alias="Freshness")
    revenue: Amount = Field(alias="Revenue")
    operating_income: Amount = Field(alias="Operating Income", default=None)
    net_income: Amount = Field(alias="Net Income", default=None)
    free_cash_flow: Amount = Field(alias="Free Cash Flow", default=None)
    gross_margin: float | None = Field(alias="Gross Margin (%)", default=None)
    net_margin: float | None = Field(alias="Net Profit Margin (%)", default=None)
    current_ratio: float | None = Field(alias="Current Ratio", default=None)


class Freshness(Output):
    state: str | None
    source_mode: str | None
    last_success: str | None
    latest_filing: str | None
    cache_created_at: str | None
    refresh_attempt_at: str | None
    refresh_failure: str | None
    expires_at: str | None


class CoverageBasis(Output):
    fields_per_period: int
    total: int
    present: int
    includes_derived: bool
    first_end: FiscalDate
    last_end: FiscalDate


class Reconciliation(Output):
    matched: int
    differences: int
    missing_baseline: int


class Captured(Output):
    reported_matches: int
    derived_matches: int
    missing_baseline: int
    differences: list[dict[str, Any]]


class PeriodCheck(Output):
    date: FiscalDate
    missing: list[str]
    equation: Literal["Pass", "Fail", "Unavailable"]
    provenance: dict[str, dict[str, Any]]


class Quality(Output):
    ticker: str
    cik: CIK
    listing_cik: CIK
    predecessor: dict[str, str] | None
    periods: int
    industry_profile: str
    has_archived_reconciliation: bool
    coverage: Literal["partial", "extracted"]
    source: str | None
    source_origin: str | None
    source_mode: str | None
    source_url: str
    freshness: Freshness
    source_revision: str | None
    fetched_at: str | None
    completeness: float = Field(ge=0, le=100, description="Statement fields present, percent")
    coverage_basis: CoverageBasis
    missing_values: int
    accounting_checks_passed: int
    accounting_checks_failed: int
    accounting_checks_unknown: int
    independently_verified: bool
    archived_reconciliation: Reconciliation
    captured_reconciliation: Captured | None
    period_details: list[PeriodCheck]


class Evidence(Output):
    value: int | float | None
    kind: Literal["missing", "historical", "derived_historical", "analyst"]
    source: str | None
    verified: bool | None = None
    filing_url: str | None = None
    fact: dict[str, Any] | None = None
    operands: dict[str, Evidence] | list[Evidence] | None = None


class ShareEligibility(Output):
    eligible: bool
    reported_allowed: bool
    reason_code: str | None
    reason: str | None


class Readiness(Output):
    freshness: Freshness
    source_revision: str | None
    anchor_end: FiscalDate
    anchor_start: FiscalDate | None
    history: dict[str, Evidence]
    defaults: dict[str, Evidence | None]
    missing: list[str]
    blocked: str | None
    share_eligibility: ShareEligibility
    mode: Literal["automated", "unavailable"]
    tax_notice: str


class ProjectedYear(Output):
    """Fiscal year of close and modeled amounts in USD."""
    year: int
    revenue: float
    ebit: float
    operating_tax: float
    nopat: float
    da: float
    gross_capex: float
    working_capital: float
    change_working_capital: float
    fcff: float


class RevenueForecast(Output):
    kind: Literal["statistical_forecast"]
    source: str
    model: str
    values: list[float]


class ProjectedCase(Output):
    mode: Literal["automated", "analyst-assisted", "unavailable"]
    missing: list[str]
    warnings: list[str]
    opening: dict[str, Evidence | None]
    drivers: list[dict[str, Evidence | None]]
    revenue_forecast: RevenueForecast | None
    rows: list[ProjectedYear]


class Units(Output):
    amounts: Literal["USD"]
    rates: Literal["decimal fraction"]


class Projection(Readiness):
    ticker: str
    horizon: int = Field(ge=1, le=5)
    formulas: dict[str, str]
    methodology_version: str
    units: Units
    scenarios: dict[Literal["base", "optimistic", "pessimistic"], ProjectedCase]
    assumptions: ProjectionRequest


ForecastModel = Literal["Linear Regression", "CAGR", "Average Growth", "Naive"]


class ForecastYear(Output):
    model: ForecastModel = Field(alias="Model")
    year: int = Field(alias="Fiscal Year")
    revenue: Amount = Field(alias="Forecast Revenue")


class ForecastScore(Output):
    model: ForecastModel = Field(alias="Model")
    mape: float | None = Field(alias="MAPE (%)")
    mae: Amount = Field(alias="MAE")
    rmse: Amount = Field(alias="RMSE")
    count: int = Field(alias="Test Observations", ge=1)


class ForecastFold(Output):
    model: ForecastModel = Field(alias="Model")
    year: int = Field(alias="Fiscal Year")
    actual: Amount = Field(alias="Actual")
    predicted: Amount = Field(alias="Predicted")
    sample: Literal["Selection", "Holdout"] = Field(alias="Sample")
    training_filed_through: str | None = Field(alias="Training Filed Through")
    absolute_error: Amount = Field(alias="Absolute Error")


class Forecast(Output):
    forecasts: list[ForecastYear]
    backtesting: list[ForecastScore]
    holdout: list[ForecastScore]
    details: list[ForecastFold]
    point_in_time: bool


CSV_RESPONSE = {200: {"content": {"text/csv": {"schema": {"type": "string"}}}}}
