import csv
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier

from fastapi.testclient import TestClient

from backend import data, workstation
from backend.derived_cache import AnnualResponseCache


def test_annual_responses_compute_once_and_follow_source_revision(monkeypatch):
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    monkeypatch.setattr(workstation, "annual_responses", AnnualResponseCache())
    client = TestClient(workstation.app)
    aapl = "/api/company/AAPL/overview"
    actual = workstation.statements_frame
    calls = []
    start = Barrier(5)

    def instrument(frame, section, years):
        calls.append((frame.attrs["cik"], section, years))
        return actual(frame, section, years)

    def request(_):
        start.wait(timeout=5)
        response = client.get(aapl)
        assert response.status_code == 200
        return response.json()

    monkeypatch.setattr(workstation, "statements_frame", instrument)
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(request, range(5)))
    assert all(row == results[0] for row in results)
    assert calls == [("0000320193", None, 1)]
    results[0]["Revenue"] = -1
    assert client.get(aapl).json()["Revenue"] > 0
    assert client.get("/api/company/MSFT/overview").json()["Ticker"] == "MSFT"

    initial = results[1]["Revenue"]
    data._cache["0000320193"].expires = 0
    snapshot = data.bundled_snapshot

    def refreshed(ticker):
        frame = snapshot(ticker)
        revenue = frame["Revenue"].copy()
        revenue.iloc[-1] += 1000
        return data.with_source(frame.assign(Revenue=revenue), "Updated filing snapshot", "snapshot")

    monkeypatch.setattr(data, "bundled_snapshot", refreshed)
    updated = client.get(aapl).json()
    assert updated["Revenue"] == initial + 1000
    assert updated["Source"] == "Updated filing snapshot"
    base = "/api/company/AAPL/financials"
    income = client.get(base, params={"section": "income", "years": 2}).json()
    balance = client.get(base, params={"section": "balance", "years": 1}).json()
    assert len(income) == 2 and len(balance) == 1
    assert "Revenue" in income[-1] and "Revenue" not in balance[-1]
    exported = list(csv.DictReader(StringIO(client.get("/api/company/AAPL/reports/income.csv?years=2").text)))
    assert [float(row["Revenue"]) for row in exported] == [row["Revenue"] for row in income]
    assert [row[workstation.DATE] for row in exported] == [row[workstation.DATE] for row in income]


def test_live_to_cached_transition_keeps_source_labels(monkeypatch):
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setattr(workstation, "annual_responses", AnnualResponseCache())
    company = data.resolve("AAPL")
    frame = data.label_company(data.bundled_snapshot("AAPL"), company)
    timestamp = "2020-01-01T00:00:00+00:00"
    frame = data.with_source(frame, "Live SEC EDGAR Company Facts", "live", timestamp)
    frame.attrs["revision"] = 0
    monkeypatch.setattr(workstation, "get_company", lambda _: frame)
    client = TestClient(workstation.app)
    route = "/api/company/AAPL/overview"
    assert client.get(route).json()["Source Mode"] == "live"
    monkeypatch.setattr(workstation, "get_company", data.get_company)
    data.remember(company.cik, data.CacheEntry(frame, data.monotonic() + 60))
    cached = client.get(route).json()
    assert cached["Source Mode"] == "cached"
    assert cached["Fetched At"] == timestamp


def test_peer_rendering_respects_listing_revision_freshness_and_expiry(monkeypatch):
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setattr(workstation, "annual_responses", AnnualResponseCache())
    original = workstation.records
    rendered = []

    def count(frame):
        rendered.append(len(frame))
        return original(frame)

    monkeypatch.setattr(workstation, "records", count)
    with TestClient(workstation.app) as client:
        route = "/api/benchmark?years=3&tickers="
        first = client.get(route + "GOOG").json()
        assert first == client.get(route + "GOOG").json() and rendered == [3]
        first[0]["Revenue"] = -1
        assert client.get(route + "GOOG").json()[0]["Revenue"] > 0
        assert client.get(route + "GOOGL").json()[0]["Ticker"] == "GOOGL"
        assert len(client.get("/api/benchmark?tickers=GOOG").json()) == 1
        assert rendered == [3, 3, 1]
        item = data._cache["0001652044"]
        item.frame.attrs["refresh_failure"] = "timeout"
        assert client.get(route + "GOOG").json()[0]["Freshness"] == "fallback"
        item.expires = 0
        assert client.get(route + "GOOG").json()[0]["Freshness"] == "offline"
        assert rendered == [3, 3, 1, 3, 3]
        item = data._cache["0001652044"]
        item.frame.attrs["cik"] = "0000320193"
        assert client.get(route + "GOOG").json()[0]["Ticker"] == "GOOG"
        assert rendered == [3, 3, 1, 3, 3, 3]


def test_reconciliation_tracks_file_replacement_and_removed_capture(monkeypatch, tmp_path):
    research = tmp_path / "research"
    research.mkdir()
    archive = research / "financial_reconciliation.csv"
    capture = research / "captured_reconciliation.csv"
    header = "company,verification_status\n"
    archive.write_text(header + "AAPL,Match\n")
    capture.write_text(header + "AAPL,Match\n")
    monkeypatch.setattr(workstation, "ROOT", tmp_path)
    client = TestClient(workstation.app)
    route = "/api/company/AAPL/validation"
    before = client.get(route).json()
    assert before["archived_reconciliation"]["matched"] == 1
    assert before["captured_reconciliation"]["reported_matches"] == 1
    update = research / "update.csv"
    update.write_text(header + "AAPL,Difference\n")
    update.replace(archive)
    capture.unlink()
    after = client.get(route).json()
    assert after["archived_reconciliation"] == {"matched": 0, "differences": 1, "missing_baseline": 0}
    assert after["captured_reconciliation"] is None
    assert "AAPL,Difference" in client.get("/api/company/AAPL/reconciliation.csv").text


def test_response_cache_bounds_entries_and_oversized_bodies():
    cache = AnnualResponseCache(max_entries=2, max_response_bytes=2)
    assert cache.get("a", lambda: b"a") == b"a"
    assert cache.get("b", lambda: b"b") == b"b"
    assert cache.get("a", lambda: b"z") == b"a"
    assert cache.get("c", lambda: b"c") == b"c"
    assert cache.get("b", lambda: b"d") == b"d"
    assert cache.get("large", lambda: b"large") == b"large"
    assert cache.get("large", lambda: b"ok") == b"ok"
