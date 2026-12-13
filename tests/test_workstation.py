import numpy as np
import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from backend import data, workstation
from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import FinancialProcessor
from src.forecast_engine import ForecastEngine
from src.ratio_engine import RatioEngine
from src.scenario_engine import ScenarioEngine
from src.validation_engine import ValidationEngine


def fact(year, amount, stock=False, **updates):
    record = {
        "end": f"{year}-12-31", "filed": f"{year + 1}-02-01",
        "form": "10-K", "val": amount, "accn": f"fixture-{year}",
    }
    if not stock:
        record["start"] = f"{year}-01-01"
    return {**record, **updates}


@pytest.fixture
def sec_facts():
    years = list(range(2018, 2026))
    revenue = [fact(y, 100 + 10 * i) for i, y in enumerate(years)]
    facts = {
        "SalesRevenueNet": revenue + [
            fact(2021, 999, start="2021-10-01"),
            fact(2020, 999, form="10-Q"),
            fact(2020, 140, filed="2024-02-01", form="10-K/A"),
        ],
        "RevenueFromContractWithCustomerExcludingAssessedTax": [fact(2025, 170)],
        "NetIncomeLoss": [fact(y, 20) for y in years],
        "CostOfRevenue": [fact(y, 60) for y in years],
        "Assets": [fact(y, 100, stock=True) for y in years],
        "Liabilities": [fact(2024, 60, stock=True)],
        "StockholdersEquity": [fact(y, 40, stock=True) for y in years],
        "AssetsCurrent": [fact(y, 17, stock=True) for y in years],
        "LiabilitiesCurrent": [fact(y, 0, stock=True) for y in years],
        "NetCashProvidedByUsedInOperatingActivities": [fact(y, 35) for y in years],
        "PaymentsToAcquirePropertyPlantAndEquipment": [fact(y, 10) for y in years],
    }
    return {"cik": 320193, "entityName": "Fixture company", "facts": {
        "us-gaap": {tag: {"units": {"USD": values}} for tag, values in facts.items()}
    }}


@pytest.fixture
def frame(sec_facts, monkeypatch):
    monkeypatch.setattr("src.sec_client.SECClient.get_company_facts", lambda *_: sec_facts)
    result = BenchmarkEngine().analyze_company("AAPL", "0000320193")
    result.attrs["source"] = "Test fixture"
    return result


def test_extraction_periods_fallback_and_amendment(frame):
    assert len(frame) == 8
    assert frame.loc["2020-12-31", "Revenue"] == 140
    assert frame.loc["2021-12-31", "Revenue"] == 130
    assert frame.loc["2025-12-31", "Revenue"] == 170
    provenance = frame.attrs["provenance"]
    assert provenance["2020-12-31"]["Revenue"]["tag"] == "SalesRevenueNet"
    assert provenance["2020-12-31"]["Revenue"]["filed"] == "2024-02-01"
    assert provenance["2025-12-31"]["Revenue"]["tag"].startswith("RevenueFromContract")
    assert frame.iloc[-1]["Free Cash Flow"] == 25
    assert frame.iloc[-1]["Gross Profit"] == 110
    assert np.isnan(frame.iloc[-1]["Operating Income"])


def test_same_day_preferred_tag_wins_and_currency_is_filtered(sec_facts):
    node = sec_facts["facts"]["us-gaap"]["RevenueFromContractWithCustomerExcludingAssessedTax"]
    node["units"]["USD"][0]["val"] = 175
    node["units"]["EUR"] = [fact(2025, 1000)]
    result = FinancialProcessor(sec_facts).build_financial_table()
    assert result.iloc[-1]["Revenue"] == 175


def test_ratios_zero_negative_equity_and_nonconsecutive_periods(frame):
    assert pd.isna(frame.iloc[-1]["Current Ratio"])
    assert frame.iloc[-1]["Gross Margin (%)"] == pytest.approx(110 / 170 * 100)
    sparse = frame.iloc[[0, 2, 3]].copy()
    sparse.loc[sparse.index[-1], "Shareholder Equity"] = -1
    ratios = RatioEngine(sparse).calculate_ratios()
    assert pd.isna(ratios.iloc[1]["Revenue Growth (%)"])
    assert pd.isna(ratios.iloc[-1]["Return on Equity (%)"])
    assert pd.isna(ratios.iloc[-1]["Liabilities to Equity"])


def test_only_reported_accounting_equations_are_checked(frame):
    checks = ValidationEngine(frame).check_accounting_equation()
    assert checks.loc["2024-12-31"]
    assert pd.isna(checks.loc["2025-12-31"])
    frame.loc["2024-12-31", "Total Liabilities"] = 45
    assert not ValidationEngine(frame).check_accounting_equation().loc["2024-12-31"]


def test_backtest_blocks_later_restatement_and_holds_out_terminal_year(frame):
    engine = ForecastEngine(frame)
    details = engine.evaluation_details()
    row = details.loc[details.Model.eq("Naive") & details["Fiscal Year"].eq(2021)].iloc[0]
    assert row["Predicted"] == 120
    assert row["Actual"] == 130
    assert row["Training Filed Through"] == "2021-02-01"
    assert set(details.loc[details.Sample.eq("Holdout"), "Fiscal Year"]) == {2025}
    scores = engine.backtest("Holdout")
    assert (scores["Test Observations"] == 1).all()
    assert scores.loc[scores.Model.eq("Naive"), "MAE"].iloc[0] == 10
    assert scores.loc[scores.Model.eq("Naive"), "RMSE"].iloc[0] == 10
    assert scores.loc[scores.Model.eq("Naive"), "MAPE (%)"].iloc[0] == pytest.approx(1000 / 170)
    predictions, _ = engine.forecast(2, "Naive")
    assert predictions["Forecast Revenue"].tolist() == [170, 170]


def test_forecast_formula_and_missing_annual_period(frame):
    values = [100, 110, 121]
    assert ForecastEngine.predict(values, "CAGR", 2) == pytest.approx([133.1, 146.41])
    assert ForecastEngine.predict(values, "Average Growth", 2) == pytest.approx([133.1, 146.41])
    assert ForecastEngine.predict([10, 20, 30], "Linear Regression", 2) == pytest.approx([40, 50])
    with pytest.raises(ValueError, match="Nonconsecutive"):
        ForecastEngine(frame.drop(frame.index[3]))


def test_scenario_compounds_and_preset_order(frame):
    engine = ScenarioEngine(frame)
    custom = engine.custom(2, 0.1, 0.2, 0.3)
    assert custom["Revenue"].tolist() == pytest.approx([187, 205.7])
    assert custom["Net Income"].iloc[1] == pytest.approx(41.14)
    assert custom["Free Cash Flow"].iloc[1] == pytest.approx(61.71)
    presets = engine.generate_scenarios(3)
    terminal = presets.loc[presets["Fiscal Year"].eq(2028)].set_index("Scenario")
    assert terminal.loc["Optimistic", "Revenue"] > terminal.loc["Base Case", "Revenue"] > terminal.loc["Pessimistic", "Revenue"]


@pytest.fixture
def client(frame, monkeypatch):
    changed = frame.copy()
    changed.loc[changed.index[-1], "Operating Income"] = np.inf
    def lookup(ticker):
        company = data.resolve(ticker)
        result = changed.assign(Ticker=company.ticker)
        result.attrs["cik"] = company.cik
        return result

    monkeypatch.setattr(workstation, "get_company", lookup)
    return TestClient(workstation.app)


def test_endpoints_and_downloads(client):
    assert client.get("/api/health").json()["status"] == "operational"
    assert len(client.get("/api/companies").json()) == 5
    matches = client.get("/api/companies/search?q=alphabet").json()
    assert {"GOOG", "GOOGL"} <= {company["ticker"] for company in matches}
    prefix = "/api/company/aapl"
    assert client.get(prefix + "/overview").json()["Operating Income"] is None
    assert len(client.get(prefix + "/financials?section=balance&years=2").json()) == 2
    assert "Cash flow" in client.get(prefix + "/ratios").json()["definitions"]
    assert "Revenue Growth" in client.get(prefix + "/insights").json()
    assert client.get(prefix + "/backtest?model=Naive").json()["point_in_time"]
    assert len(client.get(prefix + "/scenarios?horizon=2").json()) == 6
    assert client.get(prefix + "/scenarios?growth=10&profit_margin=20&fcf_margin=30").json()[0]["Revenue"] == pytest.approx(187)
    assert client.get(prefix + "/validation").json()["missing_values"] == 5
    assert len(client.get("/api/benchmark?tickers=AAPL,MSFT&years=2").json()) == 4
    report = client.get(prefix + "/reports/research.csv")
    assert report.status_code == 200 and "attachment" in report.headers["content-disposition"]
    assert "Forecast revenue (USD)" in report.text and "Commentary" in report.text
    assert "Net Income YoY (%)" in client.get(prefix + "/reports/income.csv").text


@pytest.mark.parametrize("url,status", [
    ("/api/company/NOT-AN-ISSUER-000/overview", 404),
    ("/api/company/AAPL/financials?years=0", 422),
    ("/api/company/AAPL/financials?section=other", 422),
    ("/api/company/AAPL/forecast?model=other", 422),
    ("/api/company/AAPL/forecast?horizon=8", 422),
    ("/api/company/AAPL/scenarios?growth=10", 422),
    ("/api/company/AAPL/scenarios?growth=nan&profit_margin=1&fcf_margin=2", 422),
    ("/api/company/AAPL/scenarios?growth=-101&profit_margin=1&fcf_margin=2", 422),
    ("/api/benchmark?tickers=AAPL,NOT-AN-ISSUER-000", 404),
])
def test_invalid_inputs(client, url, status):
    assert client.get(url).status_code == status


def test_cache_avoids_duplicate_sec_requests(frame, monkeypatch):
    calls = []
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture example@example.com")
    monkeypatch.setattr(BenchmarkEngine, "analyze_company", lambda self, ticker, cik: calls.append(ticker) or frame)
    assert data.get_company("AAPL").attrs["source_mode"] == "live"
    assert data.get_company("aapl").attrs["source_mode"] == "cached"
    assert data.get_company("aapl").iloc[-1]["Revenue"] == 170
    assert calls == ["AAPL"]


def test_upstream_failure_returns_clear_status(monkeypatch):
    def offline(*_):
        raise requests.Timeout()

    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture example@example.com")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "0")
    monkeypatch.setattr(BenchmarkEngine, "analyze_company", offline)
    client = TestClient(workstation.app)
    assert client.get("/api/company/AAPL/overview").status_code == 503
    assert client.get("/api/benchmark?tickers=AAPL").json()[0]["Source"] == "Unavailable"
