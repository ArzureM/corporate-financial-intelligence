import json
import os
from concurrent.futures import ThreadPoolExecutor
from types import MappingProxyType
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from backend.company_directory import DEFAULTS, directory, seconds
from backend.contracts import CSV_RESPONSE, Forecast, ForecastModel, Overview, Projection, Quality, Readiness
from backend.data import ROOT, freshness, freshness_columns, get_company, normalize, resolve
from backend.derived_cache import AnnualResponseCache, RevisedFiles
from backend.public_api import PublicAdmission, cors_origins, projection_body_limit
from backend.projection import BoundedInput, ProjectionRequest, Whole, readiness, run_model
from backend.valuation import ValuationRequest, ValuationResult, value_company
from src.sec_client import SECClient
from src.issuer import DEMO_CIKS
from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import FinancialProcessor
from src.forecast_engine import ForecastEngine
from src.modeling_metrics import METRICS as MODELING_METRICS
from src.modeling_validation import validate_periods
from src.insights_engine import InsightsEngine
from src.ratio_engine import RatioEngine
from src.scenario_engine import ScenarioEngine
from src.validation_engine import ValidationEngine

PUBLIC = os.getenv("CFI_PUBLIC", "0") == "1"
app = FastAPI(title="Corporate Financial Intelligence API", version="2.0.0",
              docs_url=None if PUBLIC else "/docs", redoc_url=None if PUBLIC else "/redoc",
              openapi_url=None if PUBLIC else "/openapi.json")
if PUBLIC:
    app.middleware("http")(PublicAdmission(allow_projections=True))
app.middleware("http")(projection_body_limit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(PUBLIC),
    allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-CFIE-Revision"],
    expose_headers=["Retry-After", "X-CFIE-Refresh", "X-CFIE-Refresh-Attempt", "X-CFIE-Revision", "Content-Disposition"],
)
DATE = "Fiscal Period End"
STATEMENTS = {
    "income": ["Revenue", "Cost of Revenue", "Gross Profit", "Operating Income", "Net Income"],
    "balance": ["Current Assets", "Total Assets", "Current Liabilities", "Total Liabilities", "Shareholder Equity"],
    "cash": ["Operating Cash Flow", "Capital Expenditures", "Free Cash Flow"],
}
DEFINITIONS = {
    "Profitability": {
        "Gross Margin (%)": "Gross profit / revenue",
        "Operating Margin (%)": "Operating income / revenue",
        "Net Profit Margin (%)": "Net income / revenue",
        "Return on Assets (%)": "Net income / average assets",
        "Return on Equity (%)": "Net income / average positive equity",
    },
    "Liquidity": {"Current Ratio": "Current assets / current liabilities"},
    "Leverage": {
        "Liabilities to Assets (%)": "Total liabilities / total assets",
        "Liabilities to Equity": "Total liabilities / positive equity",
    },
    "Efficiency": {"Asset Turnover": "Revenue / average assets"},
    "Growth": {
        "Revenue Growth (%)": "Change in revenue / positive prior annual revenue",
        "Net Income Growth (%)": "Change in net income / positive prior annual net income",
    },
    "Cash flow": {
        "Operating Cash Flow Margin (%)": "Operating cash flow / revenue",
        "Cash Conversion Ratio": "Operating cash flow / net income",
        "Free Cash Flow Margin (%)": "Free cash flow / revenue",
        "Capital Expenditure Ratio (%)": "Capital expenditures / revenue",
    },
}
RATIOS = [metric for group in DEFINITIONS.values() for metric in group]
METRICS = [metric for group in STATEMENTS.values() for metric in group]
Years = Annotated[int, Query(ge=1, le=20)]
Horizon = Annotated[int, Query(ge=1, le=5)]
Section = Literal["income", "balance", "cash"]


class Company(BaseModel):
    ticker: str
    name: str
    cik: str


PEER_LIMIT = seconds("CFI_MAX_PEERS", 8, maximum=16)
annual_responses = AnnualResponseCache()


REVISION = "X-CFIE-Revision"


def revision_headers(frame):
    revision = frame.attrs.get("source_revision")
    return {REVISION: revision, "Cache-Control": "no-store"} if revision else {}


class SourceGuard:
    """Load only after input validation. Older clients may omit the expected revision."""

    def __init__(self, request: Request, response: Response,
                 expected: Annotated[str | None, Header(alias=REVISION)] = None):
        self.response = response
        self.expected = [item for item in (expected, request.query_params.get("revision")) if item is not None]

    def load(self, ticker, *, periods=False):
        frame = get_company(ticker, require_period_contexts=True) if periods else get_company(ticker)
        headers = revision_headers(frame)
        if any(expected != headers.get(REVISION) for expected in self.expected):
            raise HTTPException(409, "Financial source changed. Refresh the company before continuing.", headers=headers)
        self.response.headers.update(headers)
        return frame


Guard = Annotated[SourceGuard, Depends()]


def annual_body(frame, kind, parameters, payload):
    revision = frame.attrs.get("revision")

    def render():
        return JSONResponse(payload()).body

    if revision is None:
        return render()
    key = (frame.attrs["cik"], revision, frame.attrs.get("source_revision"), kind, parameters)
    return annual_responses.get(key, render)


def annual_json(frame, kind, parameters, payload):
    return Response(annual_body(frame, kind, parameters, payload), media_type="application/json",
                    headers=revision_headers(frame))


def audited_ticker(company):
    return next((ticker for ticker, cik in BenchmarkEngine.COMPANIES.items()
                 if cik == company.cik), None)


def verified_company(frame, company):
    if frame.attrs.get("cik", company.cik) != company.cik:
        raise HTTPException(503, "Issuer mapping changed. Refresh the company.")
    return company


def industry_fields(frame, section=None):
    profile = frame.attrs.get("industry_profile", "general")
    fields = FinancialProcessor.INDUSTRY_METRICS.get(profile, {})
    return [name for name in fields if section is None
            or section == ("balance" if name in FinancialProcessor.STOCKS else "income")]


class ScenarioInputs(BaseModel):
    horizon: int = Field(3, ge=1, le=5)
    growth: float | None = Field(None, ge=-100, le=200, allow_inf_nan=False)
    profit_margin: float | None = Field(None, ge=-100, le=100, allow_inf_nan=False)
    fcf_margin: float | None = Field(None, ge=-100, le=100, allow_inf_nan=False)

    @model_validator(mode="after")
    def all_assumptions(self):
        count = sum(value is not None for value in (self.growth, self.profit_margin, self.fcf_margin))
        if count not in (0, 3):
            raise ValueError("Supply all three custom assumptions.")
        return self


class CustomScenario(BoundedInput):
    horizon: Whole = Field(3, ge=1, le=5)
    growth: float = Field(ge=-100, le=200)
    profit_margin: float = Field(ge=-100, le=100)
    fcf_margin: float = Field(ge=-100, le=100)


def records(frame):
    # pandas.to_json caps precision at 15 decimal places. Preserve the same
    # round-trip float as CSV, including very small financial ratios.
    values = pd.DataFrame(frame, copy=False).replace([np.inf, -np.inf], np.nan)
    return values.astype(object).where(values.notna(), None).to_dict(orient="records")


def dated(frame):
    return frame.assign(**{DATE: pd.DatetimeIndex(frame.index).strftime("%Y-%m-%d")})


def with_conflicts(frame, result):
    conflicts = frame.attrs.get("filing_conflicts")
    if conflicts:
        return result.assign(**{"Filing conflicts": result[DATE].map(conflicts)})
    return result


def read_archive(path):
    archive = pd.read_csv(path)
    reports = {}
    for company, rows in archive.groupby("company", sort=False):
        status = rows["verification_status"]
        reports[company] = (int(status.str.startswith("Match").sum()), int(status.eq("Difference").sum()),
                            int(status.eq("Missing extracted baseline").sum()), rows.to_csv(index=False))
    return MappingProxyType(reports), archive.iloc[:0].to_csv(index=False)


def read_capture(path):
    try:
        capture = pd.read_csv(path)
    except FileNotFoundError:
        return MappingProxyType({})
    reports = {}
    if not capture.empty:
        for company, rows in capture.groupby("company", sort=False):
            status = rows["verification_status"]
            reports[company] = (int(status.eq("Match").sum()),
                                int(status.eq("Match (filing lines summed)").sum()),
                                int(status.eq("Missing extracted baseline").sum()),
                                JSONResponse(records(rows.loc[status.eq("Difference")])).body)
    return MappingProxyType(reports)


archived_reconciliation = RevisedFiles(read_archive)
captured_reconciliation = RevisedFiles(read_capture)


def statements_frame(frame, section, years):
    columns = (STATEMENTS[section] if section else METRICS) + industry_fields(frame, section)
    # Pandas operations deep-copy attrs. Do the arithmetic on an attrs-free
    # numeric view and keep the original frame and its provenance intact.
    result = pd.DataFrame(frame, copy=False).reindex(columns=columns)
    consecutive = pd.Series(frame.index, index=frame.index).diff().dt.days.between(350, 380)
    for metric in columns:
        result[f"{metric} YoY (%)"] = RatioEngine.growth(result[metric], consecutive)
    return with_conflicts(frame, dated(result.tail(years)))


@app.get("/")
@app.get("/api/health")
async def health():
    if PUBLIC:
        return {"status": "operational"}
    try:
        SECClient.user_agent()
        configured = True
    except ValueError:
        configured = False
    return {"status": "operational", "version": app.version, "live_sec_configured": configured}


@app.get("/api/companies", response_model=list[Company])
@app.get("/api/companies/search", response_model=list[Company])
def companies(q: Annotated[str, Query(max_length=80)] = "",
              limit: Annotated[int, Query(ge=1, le=50)] = 12):
    """Search the directory. An empty query returns the offline demo companies."""
    return [Company(ticker=entry.ticker, name=entry.name, cik=entry.cik)
            for entry in directory.search(q, limit)]


@app.get("/api/directory")
def directory_info():
    entries = directory.get()
    return {"tickers": len(entries), "issuers": len({entry.cik for entry in entries.values()}),
            "max_peers": PEER_LIMIT}


@app.get("/api/company/{ticker}", response_model=Company)
def company_identity(ticker: str):
    company = resolve(ticker)
    return Company(ticker=company.ticker, name=company.name, cik=company.cik)


@app.get("/api/company/{ticker}/overview", response_model=Overview)
def overview(ticker: str, guard: Guard):
    frame = guard.load(ticker)
    company = verified_company(frame, resolve(ticker))
    # Only the current issuer's confirmed aliases. Never infer security equivalence from this list.
    listings = sorted(symbol for symbol, entry in directory.get().items()
                      if entry.cik == company.cik and DEMO_CIKS.get(symbol, entry.cik) == company.cik)
    source = {**freshness_columns(frame), "Source": frame.attrs.get("source"), "Source Origin": frame.attrs.get("source_origin"),
              "Source Mode": frame.attrs.get("source_mode"), "Fetched At": frame.attrs.get("fetched_at"),
              "CIK": frame.attrs.get("cik"), "Issuer Listings": ",".join(listings),
              "Industry Profile": frame.attrs.get("industry_profile", "general")}

    def payload():
        growth = statements_frame(frame, None, 1).filter(like=" YoY (%)")
        latest = pd.DataFrame(frame, copy=False).tail(1).join(growth)
        row = {**records(with_conflicts(frame, dated(latest)))[0], "Directory Name": company.name, **source,
               "Ticker": company.ticker, "CIK": company.cik}
        # The byte cache bypasses FastAPI's response pipeline. Validate once before caching.
        Overview.model_validate(row)
        return row

    return annual_json(frame, "overview", (company.ticker, company.name, *source.values()), payload)


@app.get("/api/company/{ticker}/financials")
def financials(ticker: str, guard: Guard, years: Years = 10, section: Section | None = None):
    frame = guard.load(ticker)

    def payload():
        statement = statements_frame(frame, section, years)
        if section:
            return records(statement)
        growth = statement.filter(like=" YoY (%)")
        return records(with_conflicts(frame, dated(pd.DataFrame(frame, copy=False).tail(years).join(growth))))

    return annual_json(frame, "financials", (ticker.upper(), years, section), payload)


@app.get("/api/company/{ticker}/period-statements", responses=CSV_RESPONSE)
def period_statements(ticker: str, guard: Guard, period: Literal["annual", "quarter", "ttm"], section: Section,
                      limit: Annotated[int, Query(ge=1, le=20)] = 5,
                      format: Literal["json", "csv"] = "json",
                      scope: Literal["standard", "modeling"] = "standard"):
    if period == "annual" and scope != "modeling":
        raise HTTPException(422, "Use the annual financials route or request modeling scope.")
    frame = guard.load(ticker, periods=True)
    engine = frame.attrs.get("period_statements")
    metrics = [*STATEMENTS[section], *industry_fields(frame, section)]
    definitions = None
    if scope == "modeling":
        engine = engine.modeling if engine else None
        definitions = {name: spec.definition for name, spec in MODELING_METRICS.items() if spec.section == section}
        metrics = list(definitions)
    rows = engine.rows(period, metrics, limit) if engine else []
    notice = None if rows else ("Modeling filing contexts are unavailable for this source."
                                if definitions is not None else "Quarterly filing contexts are unavailable for this source.")
    if format == "csv":
        if not rows:
            raise HTTPException(404, notice, headers=revision_headers(frame))
        export = [
            {"Period": period, "Start": row["start"], DATE: row["end"], "Fiscal Quarter": row["quarter"],
             "Metric": metric, "Status": cell["status"], "Provenance": json.dumps(cell, ensure_ascii=True),
             **({"Value": cell["value"], "Unit": cell["unit"]} if scope == "modeling"
                 else {"Value (USD)": cell["value"]})}
            for row in rows for metric, cell in row["cells"].items()
        ]
        columns = ["Period", "Start", DATE, "Fiscal Quarter", "Metric", "Value (USD)", "Status", "Provenance"]
        if scope == "modeling":
            columns[5:6] = ["Value", "Unit"]
        output = pd.DataFrame(export, columns=columns).assign(
            Ticker=normalize(ticker), CIK=frame.attrs.get("cik"), Source=frame.attrs.get("source"),
            **{"SEC Retrieved At": frame.attrs.get("fetched_at"), **freshness_columns(frame)})
        return Response(output.to_csv(index=False), media_type="text/csv",
                        headers={**revision_headers(frame), "Content-Disposition": f'attachment; filename="{normalize(ticker)}-{section}-{period}.csv"'})
    return {"period": period, "source_revision": frame.attrs.get("source_revision"), "freshness": freshness(frame), "source": frame.attrs.get("source"), "source_mode": frame.attrs.get("source_mode"),
            "fetched_at": frame.attrs.get("fetched_at"), "notice": notice, "rows": rows,
            **({"definitions": definitions} if definitions is not None else {})}


@app.get("/api/company/{ticker}/validation/modeling")
def modeling_validation(ticker: str, guard: Guard, period: Literal["annual", "quarter"] = "annual"):
    frame = guard.load(ticker, periods=True)
    engine = frame.attrs.get("period_statements")
    rows = validate_periods(engine.modeling, period, 5) if engine else []
    return {"period": period, "rows": rows,
            "notice": None if rows else "Filing contexts are unavailable for these checks."}


@app.get("/api/company/{ticker}/projections", response_model=Readiness, response_model_exclude_unset=True)
def projection_readiness(ticker: str, guard: Guard):
    company = resolve(ticker)
    frame = guard.load(ticker, periods=True)
    return readiness(frame, verified_company(frame, company))


@app.post("/api/company/{ticker}/projections", response_model=Projection, response_model_exclude_unset=True)
def projections(ticker: str, guard: Guard, inputs: ProjectionRequest):
    company = resolve(ticker)
    frame = guard.load(ticker, periods=True)
    verified_company(frame, company)
    try:
        return run_model(frame, company, inputs)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.exception_handler(RequestValidationError)
async def validation_errors(request, error):
    if request.method != "POST" and not request.url.path.endswith("/scenarios"):
        return await request_validation_exception_handler(request, error)
    issues = []
    for item in error.errors()[:32]:
        # Extra field names and union discriminator text can themselves contain user input.
        location = list(item["loc"])
        if item["type"] == "extra_forbidden" and location:
            location[-1] = "unknown_field"
        message = ("Select a supported method." if item["type"].startswith("union_tag_")
                   else "Invalid JSON body." if item["type"] == "json_invalid" else item["msg"])
        issue = {"loc": location, "type": item["type"], "msg": message}
        limits = {key: value for key, value in item.get("ctx", {}).items()
                  if key in {"le", "ge", "lt", "gt", "min_length", "max_length"} and type(value) in (int, float)}
        if limits:
            issue["ctx"] = limits
        issues.append(issue)
    return JSONResponse({"detail": issues}, status_code=422)


@app.post("/api/company/{ticker}/valuation")
def valuation(ticker: str, guard: Guard, inputs: ValuationRequest) -> ValuationResult:
    company = resolve(ticker)
    frame = guard.load(ticker, periods=True)
    verified_company(frame, company)
    try:
        return value_company(frame, company, inputs)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/company/{ticker}/ratios")
def ratios(ticker: str, guard: Guard, years: Years = 10):
    return {"definitions": DEFINITIONS, "history": records(dated(guard.load(ticker).tail(years).reindex(columns=RATIOS)))}


@app.get("/api/company/{ticker}/insights")
def insights(ticker: str, guard: Guard) -> dict[str, str]:
    return InsightsEngine(guard.load(ticker)).generate_insights()


def forecast_payload(frame, horizon, model=None):
    engine = ForecastEngine(frame)
    details = engine.evaluation_details()
    prediction, scores = engine.forecast(horizon=horizon, model=model, details=details)
    return {
        "forecasts": records(prediction), "backtesting": records(scores),
        "holdout": records(engine.backtest("Holdout", details=details)),
        "details": records(details), "point_in_time": bool(engine.observations),
    }


@app.get("/api/company/{ticker}/forecast", response_model=Forecast)
@app.get("/api/company/{ticker}/backtest", response_model=Forecast)
def forecast(ticker: str, guard: Guard, horizon: Horizon = 3, model: ForecastModel | None = None):
    try:
        return forecast_payload(guard.load(ticker), horizon, model)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/company/{ticker}/scenarios")
def custom_scenario(ticker: str, guard: Guard, inputs: CustomScenario):
    return scenarios(ticker, guard, ScenarioInputs(**inputs.model_dump()))


@app.get("/api/company/{ticker}/scenarios")
def scenarios(ticker: str, guard: Guard, inputs: Annotated[ScenarioInputs, Query()]):
    try:
        engine = ScenarioEngine(guard.load(ticker))
        if inputs.growth is not None and inputs.profit_margin is not None and inputs.fcf_margin is not None:
            return records(engine.custom(inputs.horizon, inputs.growth / 100,
                                         inputs.profit_margin / 100, inputs.fcf_margin / 100))
        return records(engine.generate_scenarios(horizon=inputs.horizon))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/benchmark")
def benchmark(tickers: Annotated[str | None, Query(max_length=336)] = None, years: Years = 1):
    symbols = list(DEFAULTS[:PEER_LIMIT]) if tickers is None else tickers.split(",")
    if len(symbols) > PEER_LIMIT:
        raise HTTPException(422, f"Select at most {PEER_LIMIT} peers.")
    selected = {}
    for symbol in symbols:
        company = resolve(symbol.strip())
        selected.setdefault(company.cik, company)

    def load(company):
        try:
            frame = get_company(company.ticker)
            verified_company(frame, company)
        except HTTPException as error:
            if error.status_code not in (422, 503):
                raise
            return [{"Ticker": company.ticker, "Company": company.name, "Source": "Unavailable", "Availability": error.detail}]
        labels = {"CIK": company.cik, "Source": frame.attrs.get("source"), **freshness_columns(frame),
                  "Source Mode": frame.attrs.get("source_mode"), "Fetched At": frame.attrs.get("fetched_at"),
                  "Industry Profile": frame.attrs.get("industry_profile", "general")}

        def render():
            rows = records(dated(pd.DataFrame(frame, copy=False).tail(years)))
            return [{**row, **labels} for row in rows]

        # Always resolve and validate the frame before accessing the bounded byte cache.
        key = (company.ticker, years, *labels.values())
        return json.loads(annual_body(frame, "peer", key, render))

    peer_workers = seconds("CFI_PEER_WORKERS", 4, maximum=4)
    if peer_workers == 1 or len(selected) == 1:
        return JSONResponse([row for company in selected.values() for row in load(company)])
    with ThreadPoolExecutor(max_workers=min(peer_workers, len(selected))) as executor:
        return JSONResponse([row for series in executor.map(load, selected.values()) for row in series])


@app.get("/api/company/{ticker}/validation", response_model=Quality)
def validation(ticker: str, guard: Guard):
    company = resolve(ticker)
    baseline = audited_ticker(company)
    frame = guard.load(ticker).tail(5)
    verified_company(frame, company)
    statements = pd.DataFrame(frame, copy=False).reindex(columns=METRICS).replace([np.inf, -np.inf], np.nan)
    missing = int(statements.isna().sum().sum())
    checks = ValidationEngine(frame).check_accounting_equation()
    provenance = frame.attrs.get("provenance", {})
    archive, _ = archived_reconciliation.get(ROOT / "research" / "financial_reconciliation.csv")
    matched, differences, missing_baseline, _ = archive.get(baseline, (0, 0, 0, ""))
    capture = captured_reconciliation.get(ROOT / "research" / "captured_reconciliation.csv")
    capture_summary = None
    if baseline in capture:
        reported, derived, capture_missing, capture_differences = capture[baseline]
        capture_summary = {
            "reported_matches": reported, "derived_matches": derived,
            "missing_baseline": capture_missing, "differences": json.loads(capture_differences),
        }
    predecessor = frame.attrs.get("predecessor")
    facts_cik = predecessor["cik"] if predecessor else company.cik
    return {
        "ticker": company.ticker, "cik": facts_cik, "listing_cik": company.cik,
        "predecessor": predecessor, "periods": len(frame),
        "industry_profile": frame.attrs.get("industry_profile", "general"),
        "has_archived_reconciliation": baseline in archive,
        "coverage": "partial" if missing else "extracted", "source": frame.attrs.get("source"),
        "source_origin": frame.attrs.get("source_origin"), "freshness": freshness(frame),
        "source_revision": frame.attrs.get("source_revision"),
        "source_mode": frame.attrs.get("source_mode"), "fetched_at": frame.attrs.get("fetched_at"),
        "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{facts_cik}.json",
        "completeness": (1 - missing / statements.size) * 100,
        "coverage_basis": {"fields_per_period": len(METRICS), "total": int(statements.size),
                           "present": int(statements.size) - missing, "includes_derived": True,
                           "first_end": frame.index[0].date().isoformat(), "last_end": frame.index[-1].date().isoformat()},
        "missing_values": missing,
        "accounting_checks_passed": int(checks.eq(True).sum()),
        "accounting_checks_failed": int(checks.eq(False).sum()),
        "accounting_checks_unknown": int(checks.isna().sum()),
        "independently_verified": False,
        "captured_reconciliation": capture_summary,
        "archived_reconciliation": {
            "matched": matched, "differences": differences, "missing_baseline": missing_baseline,
        },
        "period_details": [
            {"date": end.date().isoformat(),
             "missing": statements.columns[statements.loc[end].isna()].tolist(),
             "equation": "Unavailable" if pd.isna(checks.loc[end]) else ("Pass" if checks.loc[end] else "Fail"),
             "provenance": provenance.get(end.date().isoformat(), {})}
            for end in frame.index[::-1]
        ],
    }


@app.get("/api/company/{ticker}/reconciliation.csv", response_class=Response, responses=CSV_RESPONSE)
def reconciliation_report(ticker: str, guard: Guard):
    archive, empty = archived_reconciliation.get(ROOT / "research" / "financial_reconciliation.csv")
    company = resolve(ticker)
    ticker = company.ticker
    pinned = revision_headers(guard.load(ticker)) if guard.expected else {}
    audit = archive.get(audited_ticker(company))
    return Response(audit[3] if audit else empty, media_type="text/csv",
                    headers={**pinned, "Content-Disposition": f'attachment; filename="{ticker}-reconciliation.csv"'})


@app.get("/api/company/{ticker}/reports/{kind}.csv", response_class=Response, responses=CSV_RESPONSE)
def download(ticker: str, guard: Guard, kind: Literal["financials", "income", "balance", "cash", "ratios", "research"], years: Years = 10):
    frame = guard.load(ticker)
    if kind == "research":
        latest = records(dated(frame.tail(1)))[0]
        rows = [("Latest annual results", metric, latest.get(metric)) for metric in [DATE, *METRICS, *industry_fields(frame), *RATIOS]]
        rows.extend((
            ("Data source", "Ticker", normalize(ticker)), ("Data source", "CIK", frame.attrs.get("cik")),
            ("Data source", "Source", frame.attrs.get("source")),
            ("Data source", "SEC retrieval time", frame.attrs.get("fetched_at")),
        ))
        rows.extend(("Data source", key, value) for key, value in freshness_columns(frame).items())
        rows.extend(("Unresolved filing conflicts", end, names)
                    for end, names in frame.attrs.get("filing_conflicts", {}).items())
        rows.extend(("Commentary", key, value)
                    for key, value in InsightsEngine(frame).generate_insights().items())
        try:
            projections = forecast_payload(frame, 3)["forecasts"]
            rows.extend(("Forecast revenue (USD)", str(row["Fiscal Year"]), row["Forecast Revenue"]) for row in projections)
        except ValueError:
            rows.append(("Forecast", "Availability", "Insufficient eligible history"))
        report = pd.DataFrame(rows, columns=["Section", "Metric", "Value"])
    elif kind == "ratios":
        report = with_conflicts(frame, dated(frame.tail(years).reindex(columns=RATIOS)))
    else:
        report = statements_frame(frame, None if kind == "financials" else kind, years)
    if kind != "research":
        report = report.assign(Ticker=normalize(ticker), CIK=frame.attrs.get("cik"), Source=frame.attrs.get("source"),
                               **{"SEC Retrieved At": frame.attrs.get("fetched_at"), **freshness_columns(frame)})
    return Response(report.replace([np.inf, -np.inf], np.nan).to_csv(index=False),
                    media_type="text/csv",
                    headers={**revision_headers(frame), "Content-Disposition": f'attachment; filename="{normalize(ticker)}-{kind}.csv"'})
