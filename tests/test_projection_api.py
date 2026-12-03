import pytest
from fastapi.testclient import TestClient

from backend import projection, workstation
from backend.company_directory import directory
from src.period_statements import PeriodStatements

import pandas as pd


def financials():
    frame = pd.DataFrame({"Revenue": [70, 80, 76, 90, 100]},
                         index=pd.to_datetime(["2021-09-25", "2022-09-24", "2023-09-30", "2024-09-28", "2025-09-27"]))
    frame.attrs["source"] = "Synthetic annual reference"
    return frame


def request_body():
    def scenario(growth):
        return {"revenue_method": "manual", "source": "Independent synthetic assumptions",
                "years": [{"growth": growth, "operating_margin": -.1, "tax_rate": 0, "da_ratio": 0,
                           "capex_ratio": .2, "working_capital_ratio": -.1}]}
    return {"horizon": 1, "anchor_end": "2025-09-27",
            "opening_revenue": {"value": 100, "source": "Synthetic income statement"},
            "opening_working_capital": {"value": 0, "source": "Explicit synthetic opening zero"},
            "base": scenario(0), "optimistic": scenario(.1), "pessimistic": scenario(-.1)}


def test_endpoints_preserve_provenance_and_block_missing_or_incompatible_inputs(monkeypatch):
    monkeypatch.setattr(workstation, "get_company", lambda ticker, **options: financials())
    path = "/api/company/AAPL/projections"
    with TestClient(workstation.app) as client:
        ready = client.get(path).json()
        assert ready["mode"] == "unavailable"
        assert ready["history"]["Revenue"]["value"] == 100
        assert not ready["history"]["Revenue"]["verified"]
        inputs = request_body()
        answer = client.post(path, json=inputs).json()
        assert answer["assumptions"] == inputs
        assert "NOPAT" in answer["formulas"]["fcff"]
        cases = answer["scenarios"]
        assert cases["base"]["opening"]["opening_working_capital"]["kind"] == "analyst"
        assert cases["base"]["opening"]["opening_working_capital"]["value"] == 0
        assert cases["base"]["mode"] == "analyst-assisted"
        assert cases["base"]["rows"][0]["fcff"] == pytest.approx(-20)
        assert cases["optimistic"]["rows"][0]["revenue"] == pytest.approx(110)
        assert cases["pessimistic"]["rows"][0]["revenue"] == pytest.approx(90)
        del inputs["opening_working_capital"]
        blocked = client.post(path, json=inputs).json()["scenarios"]["base"]
        assert blocked["mode"] == "unavailable" and blocked["rows"] == []
        assert "opening_working_capital" in blocked["missing"]
        assert client.post(path, json={**inputs, "anchor_end": "2025-06-30"}).status_code == 422
        assert client.post(path, json={**inputs, "horizon": 5}).status_code == 422
        assert client.post(path, json=inputs, headers={"Content-Length": "20000"}).status_code == 413
        assert client.post(path, content="invalid").status_code == 415
        assert client.post(path.replace("AAPL", "JPM"), json=inputs).json()["blocked"]
        assert client.post(path.replace("AAPL", "O"), json=inputs).json()["blocked"]
        assert client.post(path.replace("AAPL", "CAT"), json=inputs).json()["blocked"]
        assert client.post(path.replace("AAPL", "NVDA"), json=inputs).status_code == 200


def test_forecast_integration_and_explicit_manual_tax(monkeypatch):
    inputs = request_body()
    base = inputs["base"]
    base["revenue_method"] = "statistical"
    del base["years"][0]["growth"]
    body = projection.ProjectionRequest.model_validate(inputs)
    data = projection.run_model(financials(), directory.get().get("AAPL"), body)
    forecast = data["scenarios"]["base"]
    assert forecast["revenue_forecast"]["kind"] == "statistical_forecast"
    assert forecast["rows"][0]["revenue"] == forecast["revenue_forecast"]["values"][0]
    inputs["opening_revenue"]["value"] = 105
    body = projection.ProjectionRequest.model_validate(inputs)
    incompatible = projection.run_model(financials(), directory.get().get("AAPL"), body)["scenarios"]["base"]
    assert incompatible["mode"] == "unavailable"
    assert "same revenue anchor" in incompatible["missing"][0]


def test_automated_scenario_requires_audited_exact_period_inputs(monkeypatch):
    frame = financials()
    items = {
        "Revenue": 100, "Operating Income": 15, "Income Tax Expense": 3, "Pretax Income": 12,
        "Depreciation and Amortization": 5, "Gross Capital Expenditure": 7,
        "Trade Receivables": 8, "Inventory": 4, "Prepaid Expenses": 1,
        "Trade Payables": 6, "Accrued Liabilities": 3, "Current Contract Liabilities": 2,
    }
    tags = PeriodStatements({"cik": 320193, "facts": {"us-gaap": {}}}, "general", expanded=True).metrics
    accession = "0000320193-25-000001"
    facts = {}
    for name, value in items.items():
        base = {"end": "2025-09-27", "filed": "2025-11-01", "fp": "FY",
                "form": "10-K", "accn": accession, "val": value}
        if name not in (*projection.WC_ASSETS, *projection.WC_LIABILITIES):
            base["start"] = "2024-09-29"
        facts[tags[name][0]] = {"units": {"USD": [base]}}
    frame.attrs["period_statements"] = PeriodStatements({"cik": 320193, "facts": {"us-gaap": facts}}, "general")
    references = {("AAPL", "2025-09-27", name): (value, 0, "fixture", accession.replace("-", ""))
                  for name, value in items.items()}
    monkeypatch.setattr(projection, "audit_references", lambda: references)
    case = {"years": [{}] * 5}
    inputs = projection.ProjectionRequest(anchor_end="2025-09-27", base=case, optimistic=case, pessimistic=case)
    result = projection.run_model(frame, directory.get().get("AAPL"), inputs)
    base = result["scenarios"]["base"]
    assert base["mode"] == "automated"
    assert len(base["rows"]) == 5
    revenue = base["rows"][0]["revenue"]
    assert base["rows"][0]["fcff"] == pytest.approx(revenue*.15*.75 + revenue*.05 - revenue*.07 - (revenue*.02 - 2))
    frame.attrs["source_mode"] = "stale"
    assert projection.run_model(frame, directory.get().get("AAPL"), inputs)["scenarios"]["base"]["mode"] == "unavailable"
