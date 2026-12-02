from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from backend import data, workstation
from backend.company_directory import CompanyDirectory, parse_directory
from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import UnsupportedFinancials
from src.forecast_engine import ForecastEngine
from src.sec_client import SECClient


def entry(ticker, title, cik):
    return {"ticker": ticker, "title": title, "cik_str": cik}


def test_five_bundled_issuers_survive_sec_outage_and_empty_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("CFI_PUBLIC", "1")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    monkeypatch.setenv("CFI_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setattr(data, "_cache", {})

    def unavailable(*_):
        raise requests.ConnectionError("fixture outage")

    monkeypatch.setattr(SECClient, "get_company_facts", unavailable)
    monkeypatch.setattr(SECClient, "get_company_directory", unavailable)
    client = TestClient(workstation.app)
    for ticker in ("AAPL", "MSFT", "GOOGL", "AMZN", "META"):
        response = client.get(f"/api/company/{ticker}/overview")
        assert response.status_code == 200
        assert response.json()["Source Mode"] == "snapshot"
        assert response.json()["Revenue"] > 0
    assert client.get("/api/company/AMD/overview").status_code == 503
    assert not (tmp_path / "facts").exists()


def test_preferred_snapshots_skip_live_sec_only_for_bundled_issuers(monkeypatch, tmp_path):
    monkeypatch.setenv("CFI_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("CFI_PREFER_SNAPSHOTS", "1")
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setattr(data, "_cache", {})
    calls = []

    def fetch(_, cik):
        calls.append(cik)
        return facts(int(cik))

    monkeypatch.setattr(SECClient, "get_company_facts", fetch)
    assert data.get_company("AAPL").attrs["source_mode"] == "snapshot"
    assert calls == []
    assert data.get_company("AMD").attrs["source_mode"] == "live"
    assert calls == ["0000002488"]


def facts(cik, profile="general", years=5, currency="USD"):
    tags = {}

    def add(tag, year, value, stock=False, unit=currency, form="10-K"):
        obs = {"val": value, "end": f"{year}-12-31", "filed": f"{year + 1}-02-01",
               "form": form, "accn": "0000000001-25-000001"}
        if not stock:
            obs["start"] = f"{year}-01-01"
        tags.setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(obs)

    for year in range(2021, 2021 + years):
        add("Assets", year, 500, stock=True)
        add("Liabilities", year, 300, stock=True)
        add("StockholdersEquity", year, 200, stock=True)
        add("OperatingLeaseLeaseIncome", year, 45)
        add("RevenueFromContractWithCustomerIncludingAssessedTax", year, 100 + year - 2020)
        add("NetIncomeLoss", year, -5)
        add("NetCashProvidedByUsedInOperatingActivities", year, 12)
        if profile == "bank":
            add("Deposits", year, 200, stock=True)
            add("RevenuesNetOfInterestExpense", year, 120 + year - 2020)
            add("InterestIncomeExpenseNet", year, 57)
        if profile == "insurance":
            add("Revenues", year, 120 + year - 2020)
            add("PremiumsEarnedNet", year, 80)
        if profile == "real estate":
            add("Revenues", year, 120 + year - 2020)
            add("RealEstateGrossAtCarryingValue", year, 300, stock=True)
    return {"cik": cik, "entityName": "Fixture Corp", "facts": {"us-gaap": tags}}


def test_directory_search_and_identity():
    client = TestClient(workstation.app)
    stats = client.get("/api/directory").json()
    assert stats["tickers"] > stats["issuers"] > 5
    for ticker in ("NVDA", "TSLA", "WMT", "COST", "KO", "XOM", "UNH", "JPM", "V", "CAT", "VZ", "O"):
        assert client.get("/api/companies/search", params={"q": ticker.lower()}).json()[0]["ticker"] == ticker
    results = client.get("/api/companies/search", params={"q": "realty income"}).json()
    assert any(row["ticker"] == "O" for row in results)
    assert client.get("/api/company/goog").json()["cik"] == client.get("/api/company/GOOGL").json()["cik"]
    assert client.get("/api/companies/search?q=totally-unlisted-test-name").json() == []
    assert client.get("/api/company/not-a-ticker-000/overview").status_code == 404
    missing = client.get("/api/company/NVDA/overview")
    assert missing.status_code == 503 and "No local financial data" in missing.json()["detail"]
    with pytest.raises(ValueError, match="Ambiguous"):
        parse_directory({"1": entry("AB", "A", 123), "2": entry("AB", "B", 456)})


def test_directory_refresh_and_stale_disk(monkeypatch):
    from backend import company_directory as module
    clock = [1000.]
    monkeypatch.setattr(module, "time", lambda: clock[0])
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setenv("CFI_DIRECTORY_TTL", "10")
    hits = []

    def refresh(_):
        hits.append(1)
        if len(hits) == 1:
            return {"0": entry("NEW", "New Research", 123)}
        raise requests.Timeout()

    monkeypatch.setattr(SECClient, "get_company_directory", refresh)
    assert list(CompanyDirectory().get()) == ["NEW"]
    assert list(CompanyDirectory().get()) == ["NEW"]
    assert len(hits) == 1
    clock[0] += 11
    maintained = CompanyDirectory()
    assert maintained.search("research", 2)[0].ticker == "NEW"
    assert len(hits) == 2


@pytest.mark.parametrize(("profile", "field", "expected"), [
    ("general", "Revenue", 105), ("bank", "Net Interest Income", 57),
    ("insurance", "Net Premiums Earned", 80), ("real estate", "Operating Lease Income", 45),
])
def test_taxonomy_profiles_and_negative_earnings(profile, field, expected):
    frame = BenchmarkEngine.process_company("TEST", facts(1, profile))
    assert frame.attrs["industry_profile"] == profile
    assert frame.iloc[-1][field] == expected
    assert frame.iloc[-1]["Net Income"] == -5
    assert pd.isna(frame.iloc[-1]["Cash Conversion Ratio"])
    if profile != "general":
        assert pd.isna(frame.iloc[-1]["Asset Turnover"])
        assert pd.isna(frame.iloc[-1]["Free Cash Flow"])
    assert len(ForecastEngine(frame).revenue) == 5


def test_unsupported_data_and_forecast_history():
    for payload, detail in (({"facts": {"ifrs-full": {"x": {}}}}, "IFRS"),
                            ({"facts": {}}, "No eligible"),
                            (facts(1, currency="EUR"), "other than USD")):
        with pytest.raises(UnsupportedFinancials, match=detail):
            BenchmarkEngine.process_company("TEST", payload)
    frame = BenchmarkEngine.process_company("TEST", facts(1, years=4))
    with pytest.raises(ValueError, match="five"):
        ForecastEngine(frame)
    assert pd.isna(frame.iloc[-1]["Capital Expenditures"])


def test_concurrent_share_classes_disk_reuse_and_expiry(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setenv("CFI_CACHE_TTL", "5")
    monkeypatch.setattr(data, "_cache", {})
    clock = [1000.]
    monkeypatch.setattr(data, "time", lambda: clock[0])
    monkeypatch.setattr(data, "monotonic", lambda: clock[0])
    calls = []
    gate = Barrier(2)
    lock = Lock()

    def download(_, cik):
        with lock:
            calls.append(cik)
        if clock[0] > 1000:
            raise requests.Timeout()
        return facts(int(cik))

    def select(ticker):
        gate.wait()
        return data.get_company(ticker)

    monkeypatch.setattr(SECClient, "get_company_facts", download)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(select, ("GOOG", "GOOGL")))
    assert [frame.iloc[-1]["Ticker"] for frame in results] == ["GOOG", "GOOGL"]
    assert calls == ["0001652044"]
    monkeypatch.setattr(data, "_cache", {})
    assert data.get_company("GOOG").attrs["source_mode"] == "cached"
    assert len(calls) == 1
    clock[0] += 6
    assert data.get_company("GOOG").attrs["source_mode"] == "stale"
    assert len(calls) == 2
    with TestClient(workstation.app) as client:
        response = client.get("/api/benchmark?tickers=GOOG,GOOGL")
        assert response.status_code == 200 and len(response.json()) == 1
        assert client.get("/api/benchmark", params={"tickers": ",".join(["GOOG"] * (workstation.PEER_LIMIT + 1))}).status_code == 422


def test_new_company_all_research_routes_and_no_independent_claim(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setattr(SECClient, "get_company_facts", lambda _, cik: facts(int(cik), "bank"))
    client = TestClient(workstation.app)
    for route in ("overview", "financials?section=income", "ratios", "forecast", "scenarios", "insights",
                  "validation", "reports/research.csv", "reconciliation.csv"):
        assert client.get("/api/company/JPM/" + route).status_code == 200, route
    financials = client.get("/api/company/JPM/financials?section=balance").json()
    assert financials[-1]["Deposits"] == 200
    quality = client.get("/api/company/JPM/validation").json()
    assert quality["coverage"] == "partial"
    assert quality["accounting_checks_passed"] == 5
    assert not quality["independently_verified"] and not quality["has_archived_reconciliation"]
    assert quality["captured_reconciliation"] is None


def test_xom_predecessor_preserves_listing_identity_and_provenance(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setattr(data, "_cache", {})
    calls = []

    def download(_, cik):
        calls.append(cik)
        return facts(int(cik)) if cik == "0000034088" else {"cik": int(cik), "facts": {}}

    monkeypatch.setattr(SECClient, "get_company_facts", download)
    client = TestClient(workstation.app)
    identity = client.get("/api/company/XOM").json()
    assert identity["cik"] == "0002115436"
    overview = client.get("/api/company/XOM/overview").json()
    assert overview["CIK"] == identity["cik"]
    assert overview["Source Mode"] == "live" and "predecessor" in overview["Source"]
    assert calls == ["0002115436", "0000034088"]
    monkeypatch.setattr(data, "_cache", {})
    quality = client.get("/api/company/XOM/validation").json()
    assert quality["listing_cik"] == "0002115436" and quality["cik"] == "0000034088"
    assert quality["source_url"].endswith("/CIK0000034088.json")
    assert quality["fetched_at"] == overview["Fetched At"]
    assert quality["source_mode"] == "cached"
    assert quality["source_origin"] == overview["Source Origin"] == "SEC EDGAR Company Facts (predecessor annual filings)"
    assert quality["predecessor"]["effective"] == "2026-07-01"
    assert calls == ["0002115436", "0000034088"]


def test_xom_prefers_eligible_successor_annual_statements(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Fixture team public@example.invalid")
    monkeypatch.setattr(data, "_cache", {})
    calls = []

    def download(_, cik):
        calls.append(cik)
        return facts(int(cik))

    monkeypatch.setattr(SECClient, "get_company_facts", download)
    result = data.get_company("XOM")
    assert not result.attrs.get("predecessor")
    assert calls == ["0002115436"]


def test_liability_derivation_accounts_for_consolidated_and_redeemable_equity():
    from src.validation_engine import ValidationEngine

    document = facts(1)
    tags = document["facts"]["us-gaap"]
    liability_facts = tags.pop("Liabilities")
    periods = tags["StockholdersEquity"]["units"]["USD"]
    tags["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"] = {
        "units": {"USD": [dict(item, val=225) for item in periods]},
    }
    tags["RedeemableNoncontrollingInterestEquityCarryingAmount"] = {
        "units": {"USD": [dict(item, val=15) for item in periods]},
    }
    frame = BenchmarkEngine.process_company("TEST", document)
    assert frame.iloc[-1]["Total Liabilities"] == 260
    assert frame.iloc[-1]["Shareholder Equity"] == 200
    assert ValidationEngine(frame).check_accounting_equation().isna().all()
    for record in liability_facts["units"]["USD"]:
        record["val"] = 260
    tags["Liabilities"] = liability_facts
    reported = BenchmarkEngine.process_company("TEST", document)
    assert ValidationEngine(reported).check_accounting_equation().all()
