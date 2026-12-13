import csv
from concurrent.futures import ThreadPoolExecutor
from io import StringIO

import pytest
import requests
from fastapi.testclient import TestClient

from backend import data, workstation
from src.sec_client import SECClient
from test_company_coverage import facts


@pytest.fixture
def source(monkeypatch):
    clock = [1770000000.]
    monkeypatch.setenv("SEC_USER_AGENT", "Synthetic team fixture@example.invalid")
    monkeypatch.setenv("CFI_CACHE_TTL", "10")
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "0")
    monkeypatch.setenv("CFI_PREFER_SNAPSHOTS", "0")
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setattr(data, "time", lambda: clock[0])
    monkeypatch.setattr(data, "monotonic", lambda: clock[0])
    calls = []
    failures = []

    def fetch(_, cik):
        calls.append(cik)
        if failures:
            raise failures[0]
        return facts(int(cik))

    monkeypatch.setattr(SECClient, "get_company_facts", fetch)
    with TestClient(workstation.app) as client:
        yield client, clock, calls, failures


def test_refresh_timeline_exports_and_recovery(source):
    client, clock, calls, failures = source
    path = "/api/company/AAPL/"
    first = client.get(path + "overview").json()
    assert first["Freshness"] == "live"
    assert first["Fetched At"] and first["Refresh Attempt At"]
    assert first["Last Filing Date"] != first["Fiscal Period End"]
    assert client.get(path + "overview").json()["Freshness"] == "cached"
    failures.append(requests.Timeout("details should stay private"))
    clock[0] += 12
    with ThreadPoolExecutor(6) as pool:
        states = list(pool.map(lambda _: client.get(path + "validation").json()["freshness"], range(6)))
    assert len(calls) == 2
    assert all(state == states[0] for state in states)
    state = states[0]
    assert state["state"] == "stale" and state["refresh_failure"] == "timeout"
    assert state["last_success"] == first["Fetched At"] == state["cache_created_at"]
    assert state["last_success"] < state["refresh_attempt_at"] < state["expires_at"]
    current = client.get(path + "overview").json()
    assert current["Revenue"] == first["Revenue"]
    assert current["Refresh Failure"] == "timeout"
    assert client.get(path + "projections").json()["freshness"] == state
    period = client.get(path + "period-statements?period=quarter&section=income")
    assert period.json()["freshness"] == state
    report = client.get(path + "reports/research.csv").text
    assert "private" not in report
    rows = {r["Metric"]: r["Value"] for r in csv.DictReader(StringIO(report))}
    assert rows["Freshness"] == "stale" and rows["Refresh Failure"] == "timeout"
    assert rows["Last Filing Date"] == state["latest_filing"]
    assert rows["Cache Created At"] == first["Cache Created At"]
    assert rows["Refresh Attempt At"] == state["refresh_attempt_at"]
    assert next(csv.DictReader(StringIO(client.get(path + "reports/income.csv").text)))["Refresh Failure"] == "timeout"
    clock[0] += 61
    failures.clear()
    fresh = client.get(path + "overview").json()
    assert fresh["Freshness"] == "live" and fresh["Refresh Failure"] is None
    assert fresh["Fetched At"] > first["Fetched At"] and len(calls) == 3


@pytest.mark.parametrize("code,label", [(429, "rate_limited"), (503, "upstream_unavailable")])
def test_unavailable_failure_and_separate_snapshot_fallback(monkeypatch, source, code, label):
    client, clock, calls, failures = source
    response = requests.Response()
    response.status_code = code
    failures.append(requests.HTTPError("no private details", response=response))
    for _ in range(2):
        missing = client.get("/api/company/AMD/overview")
        assert missing.status_code == 503 and missing.headers["X-CFIE-Refresh"] == label
        assert missing.headers["X-CFIE-Refresh-Attempt"] and "private" not in missing.text
    assert len(calls) == 1
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    retained = client.get("/api/company/AAPL/overview").json()
    assert retained["Source Mode"] == "snapshot" and retained["Freshness"] == "fallback"
    assert retained["Refresh Failure"] == label and retained["Fetched At"] is None
    assert retained["Last Filing Date"] and retained["Refresh Attempt At"]
    period = client.get("/api/company/AAPL/period-statements?period=quarter&section=income")
    assert period.json()["freshness"]["state"] == "fallback" and len(calls) == 2
    monkeypatch.delenv("SEC_USER_AGENT")
    offline = client.get("/api/company/MSFT/overview").json()
    assert offline["Freshness"] == "offline" and offline["Refresh Failure"] is None
    assert offline["Refresh Attempt At"] is None


def test_stale_retention_never_extends_past_one_day(source):
    client, clock, _, failures = source
    path = "/api/company/AMD/overview"
    assert client.get(path).status_code == 200
    failures.append(requests.ConnectionError())
    clock[0] += 86395
    assert client.get(path).json()["Freshness"] == "stale"
    clock[0] += 6
    assert client.get(path).status_code == 503


def test_disk_cache_age_uses_original_timestamp_and_rejects_future_clock(source):
    client, clock, _, failures = source
    path = "/api/company/AMD/overview"
    first = client.get(path).json()
    clock[0] += 2
    data._cache.clear()
    second = client.get(path).json()
    assert second["Freshness"] == "cached"
    assert second["Cache Created At"] == first["Cache Created At"]
    assert second["Fetched At"] == first["Fetched At"]
    failures.append(requests.ConnectionError())
    clock[0] -= 100
    data._cache.clear()
    assert client.get(path).status_code == 503
