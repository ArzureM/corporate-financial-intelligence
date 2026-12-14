import csv
from io import StringIO
from itertools import count

import pytest
from fastapi.testclient import TestClient

from backend import data, workstation
from src.sec_client import SECClient
from test_company_coverage import facts
from test_valuation_api import references

HEADER = "X-CFIE-Revision"
PATH = "/api/company/AAPL/"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    monkeypatch.setenv("CFI_PREFER_SNAPSHOTS", "1")
    monkeypatch.setattr(data, "_cache", {})
    with TestClient(workstation.app) as session:
        yield session


def test_source_upgrade_cannot_mix_header_calculations_and_downloads(monkeypatch, client):
    monkeypatch.setenv("SEC_USER_AGENT", "Synthetic team test@example.invalid")
    monkeypatch.setattr(SECClient, "get_company_facts", lambda _, cik: facts(int(cik)))
    header = client.get(PATH + "overview")
    old = header.headers[HEADER]
    assert header.json()["Source Revision"] == old
    assert header.json()["Fiscal Period End"] == "2026-09-26"
    paths = ["projections", "period-statements?period=quarter&section=income", "validation", "financials",
             "validation/modeling", "ratios", "insights", "forecast", "scenarios", "backtest",
             "reports/research.csv", "reports/balance.csv", "reconciliation.csv"]
    for route in paths:
        response = client.get(PATH + route, headers={HEADER: old})
        assert response.status_code == 409, (route, response.text[:100])
        assert response.headers[HEADER] != old and "Revenue" not in response.text
    assert client.get(PATH + "reports/cash.csv?revision=" + old).status_code == 409
    body = references()["AAPL"]["request"]
    for route, model in [("projections", body["projection"]), ("valuation", body),
                         ("scenarios", {"growth": 0, "profit_margin": 0, "fcf_margin": 0})]:
        assert client.post(PATH + route, headers={HEADER: old}, json=model).status_code == 409
    refreshed = client.get(PATH + "overview")
    new = refreshed.headers[HEADER]
    assert refreshed.json()["Fiscal Period End"] == "2025-12-31"
    assert new != old and len(new) == 64
    assert client.get(PATH + "projections").json()["source_revision"] == new
    for route in paths:
        response = client.get(PATH + route, headers={HEADER: new})
        assert response.headers[HEADER] == new and response.status_code == 200, route
    csv_rows = list(csv.DictReader(StringIO(client.get(PATH + "reports/income.csv?revision=" + new).text)))
    assert all(r["Source Revision"] == new and r["Ticker"] == "AAPL" for r in csv_rows)
    assert client.get(PATH + "reports/income.csv").status_code == 200
    assert client.get("/api/company/MSFT/financials", headers={HEADER: new}).status_code == 409


def test_same_close_replacement_and_repeatable_after_restart(monkeypatch, client):
    first = client.get(PATH + "overview")
    initial = first.headers[HEADER]
    snapshot = data.bundled_snapshot
    for change in (False, True):
        data._cache.clear()
        monkeypatch.setattr(data, "_revisions", count(1))
        def replacement(symbol):
            frame = snapshot(symbol)
            if change:
                frame.loc[frame.index[-1], "Revenue"] += 1
            return frame
        monkeypatch.setattr(data, "bundled_snapshot", replacement)
        result = client.get(PATH + "overview")
        assert result.json()["Fiscal Period End"] == first.json()["Fiscal Period End"]
        assert (result.headers[HEADER] != initial) == change
        assert result.json()["Revenue"] == first.json()["Revenue"] + int(change)
        assert client.get(PATH + "reports/research.csv", headers={HEADER: initial}).status_code == (409 if change else 200)


def test_revision_covers_period_context_and_provenance_changes():
    payload = facts(320193)
    company = data.resolve("AAPL")
    first = data.process_facts(company, payload)
    before = data.source_revision(first)
    payload["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(
        dict(val=123, form="10-Q", accn="new", fp="Q1", start="2025-01-01", end="2025-03-31", filed="2025-05-01"))
    second = data.process_facts(company, payload)
    before_evidence_change = data.source_revision(second)
    assert before != before_evidence_change
    second.attrs["provenance"]["2025-12-31"]["Revenue"]["accession"] = "amendment"
    assert before_evidence_change != data.source_revision(second)
