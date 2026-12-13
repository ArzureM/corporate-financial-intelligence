"""Source identity checks using isolated, synthetic Company Facts documents."""
from concurrent.futures import ThreadPoolExecutor
from shutil import copyfile

import pytest
from fastapi.testclient import TestClient

from backend import data, workstation
from backend.company_directory import Company, CompanyDirectory, parse_directory, write_json
from src import annual_snapshot, sec_audit
from src.sec_client import SECClient
from test_company_coverage import entry, facts


@pytest.fixture
def captures(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "1")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "0")
    return tmp_path / "data"


@pytest.mark.parametrize("bad", [
    {"cik": 9999999}, {"cik": True}, {"cik": 320193.0}, {"cik": " 320193"},
    {"cik": "00000320193"}, {"cik": None}, {"entityName": []}, {"entityName": " "},
    {"_cfie_capture": {"retrieved_at": "spot"}}, {"_cfie_capture": {"retrieved_at": "2026-01-01"}},
    {"_cfie_capture": {"cik": 9999999}}, {"_cfie_capture": "wrong shape"},
])
def test_capture_must_match_issuer_and_have_valid_metadata(captures, bad):
    document = facts(320193)
    document.update(bad)
    if bad.get("cik", 1) is None:
        document.pop("cik")
    write_json(captures / "aapl_companyfacts.json", document)
    with TestClient(workstation.app) as client:
        for route in ("overview", "validation", "reports/income.csv"):
            response = client.get("/api/company/AAPL/" + route)
            assert response.status_code == 503, (route, response.status_code)


def test_bad_capture_can_only_fall_back_to_a_verified_snapshot(captures, monkeypatch):
    write_json(captures / "apple_financials.json", facts(9999999))
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    with TestClient(workstation.app) as client:
        result = client.get("/api/company/AAPL/overview").json()
        assert result["Source Mode"] == "snapshot"
        assert result["Revenue"] == 478834000000
        assert result["CIK"] == "0000320193"
        assert client.get("/api/company/AAPL/validation").json()["source_mode"] == "snapshot"
        csv = client.get("/api/company/AAPL/reports/income.csv").text
        assert "Offline annual filing snapshot" in csv and "Captured" not in csv


def test_aliases_correctly_share_only_verified_captures(captures):
    write_json(captures / "googl_companyfacts.json", facts("0001652044"))
    write_json(captures / "aapl_companyfacts.json", facts(320193, years=6))
    with ThreadPoolExecutor(max_workers=6) as pool:
        tickers = ["GOOG", "aapl", "GOOGL", "googm", "GOOGN"] * 3
        frames = list(pool.map(data.get_company, tickers))
    for ticker, frame in zip(tickers, frames, strict=True):
        assert frame.attrs["source_mode"] == "captured"
        assert frame.attrs["cik"] == data.resolve(ticker).cik
        assert frame["Ticker"].eq(ticker.upper()).all()
        assert frame.iloc[-1]["Revenue"] == (106 if ticker == "aapl" else 105)


def test_corrupt_memory_and_disk_entries_are_not_relabelled(captures):
    write_json(captures / "msft_companyfacts.json", facts(789019))
    data.get_company("MSFT")
    data._cache["0000320193"] = data._cache["0000789019"]
    write_json(data.cache_dir() / "facts" / "0000320193.json", {"saved_at": data.time(), "payload": facts(789019)})
    with TestClient(workstation.app) as client:
        assert client.get("/api/company/AAPL/overview").status_code == 503


def test_stale_or_reassigned_directory_cannot_supply_other_issuers_name_or_archive(captures):
    payload = {"1": entry("AAPL", "Replacement issuer", 5555555)}
    assert parse_directory(payload)["AAPL"].name == "Replacement issuer"
    write_json(data.cache_dir() / "company-directory.json", {"payload": payload, "saved_at": 1})
    assert CompanyDirectory().get()["AAPL"].cik == "0000320193"
    assert workstation.audited_ticker(Company("AAPL", "Replacement issuer", "0005555555")) is None


def test_live_transport_and_disk_require_matching_issuer(captures, monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Test team team@example.invalid")
    monkeypatch.setattr(SECClient, "get_company_facts", lambda *_: facts(789019))
    with TestClient(workstation.app) as client:
        assert client.get("/api/company/AAPL/overview").status_code == 503
    assert not (data.cache_dir() / "facts" / "0000320193.json").exists()


def test_only_mapped_predecessor_before_cutoff():
    company = data.resolve("XOM")
    frame = data.process_facts(company, facts(34088, years=7))
    assert str(frame.index[-1].date()) == "2025-12-31"
    assert frame.attrs["predecessor"]["cik"] == "0000034088"
    assert max(row["end"] for row in frame.attrs["revenue_observations"]) < "2026-07-01"
    assert "period_statements" not in frame.attrs
    with pytest.raises(ValueError):
        data.process_facts(data.resolve("AAPL"), facts(34088))


def test_snapshot_requires_issuer_evidence(monkeypatch, tmp_path):
    f = tmp_path / "reference.csv"
    f.write_text(annual_snapshot.REFERENCE.read_text(encoding="utf-8").replace(
        "/data/320193/", "/data/789019/", 1), encoding="utf-8")
    monkeypatch.setattr(annual_snapshot, "REFERENCE", f)
    with pytest.raises(ValueError):
        annual_snapshot.load_statement_snapshot("AAPL", "Apple")


def test_direct_benchmark_cannot_mislabel_a_curated_capture():
    with pytest.raises(ValueError, match="unexpected company"):
        data.BenchmarkEngine.process_company("aapl", facts(789019))


def test_audit_capture_rechecks_identity(captures, monkeypatch):
    write_json(captures / "aapl_companyfacts.json", facts(789019))
    copyfile(sec_audit.ROOT / "data/apple_financials.csv", captures / "apple_financials.csv")
    monkeypatch.setattr(sec_audit, "ROOT", captures.parent)
    with pytest.raises(ValueError):
        sec_audit.extracted_baseline(live_archives=True)
