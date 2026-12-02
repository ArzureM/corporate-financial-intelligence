
import json

import pandas as pd

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.data import get_company
from backend.workstation import benchmark as workstation_benchmark, companies as workstation_companies
from src.insights_engine import InsightsEngine
from src.forecast_engine import ForecastEngine
from src.scenario_engine import ScenarioEngine
from src.validation_engine import ValidationEngine


app = FastAPI(
    title="Corporate Financial Intelligence API",
    description="Corporate financial research and analytics",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"]
)


def serialize(df):

    return json.loads(
        df.to_json(
            orient="records",
            date_format="iso"
        )
    )


@app.get("/")
def root():

    return {
        "name": "Corporate Financial Intelligence API",
        "version": "1.0.0",
        "status": "operational"
    }


@app.get("/api/companies")
def companies(q: str = Query("", max_length=80)):
    return workstation_companies(q)


@app.get("/api/company/{ticker}/overview")
def overview(ticker: str):

    df = get_company(ticker)

    latest = df.tail(1).copy()

    latest["Fiscal Period End"] = latest.index

    return serialize(latest)[0]


@app.get("/api/company/{ticker}/financials")
def financials(
    ticker: str,
    years: int = Query(5, ge=3, le=20)
):

    df = get_company(ticker).tail(years)

    df["Fiscal Period End"] = df.index

    return serialize(df)


@app.get("/api/company/{ticker}/insights")
def insights(ticker: str):

    df = get_company(ticker)

    return InsightsEngine(df).generate_insights()


@app.get("/api/company/{ticker}/forecast")
def forecast(
    ticker: str,
    horizon: int = Query(3, ge=1, le=5)
):

    df = get_company(ticker)

    try:

        predictions, scores = (
            ForecastEngine(df).forecast(
                horizon=horizon
            )
        )

        return {
            "forecasts": serialize(predictions),
            "backtesting": serialize(scores)
        }

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )


@app.get("/api/company/{ticker}/scenarios")
def scenarios(
    ticker: str,
    horizon: int = Query(3, ge=1, le=5)
):

    df = get_company(ticker)

    try:

        results = ScenarioEngine(
            df
        ).generate_scenarios(
            horizon=horizon
        )

        return serialize(results)

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )


@app.get("/api/benchmark")
def benchmark():
    return workstation_benchmark()


@app.get("/api/company/{ticker}/validation")
def validation(ticker: str):

    df = get_company(ticker).tail(5)

    numeric = df.select_dtypes(
        include="number"
    )

    missing = int(
        numeric.isna().sum().sum()
    )

    total = numeric.size

    checks = ValidationEngine(
        df
    ).check_accounting_equation()

    return {
        "ticker": ticker.upper(),
        "periods": len(df),
        "completeness": (
            (total - missing) / total * 100
            if total else None
        ),
        "missing_values": missing,
        "accounting_checks_passed": int(
            checks.eq(True).sum()
        ),
        "accounting_checks_failed": int(
            checks.eq(False).sum()
        ),
        "accounting_checks_unknown": int(
            checks.isna().sum()
        ),
        "independently_verified": False
    }
