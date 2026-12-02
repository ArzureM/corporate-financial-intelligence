import requests
import pandas as pd
import pytest

from backend import data
from src import sec_client
from src.annual_snapshot import load_statement_snapshot
from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import FinancialProcessor
from src.forecast_engine import ForecastEngine
from src.sec_audit import reconciliation


@pytest.fixture
def sec_clock(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(sec_client, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sec_client, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(sec_client.SECClient, "_next_request", 0.0)
    monkeypatch.setattr(sec_client.SECClient, "_cooldown", 0.0)
    monkeypatch.setenv("SEC_USER_AGENT", "Test Research test@example.invalid")
    return clock


def http_reply(status, retry_after=None):
    response = requests.Response()
    response.status_code = status
    response.url = "https://data.sec.gov/"
    response._content = b'{"cik":320193,"facts":{"us-gaap":{}}}'
    if retry_after:
        response.headers["Retry-After"] = retry_after
    return response


def test_sec_retry_backoff_and_declared_request(sec_clock, monkeypatch):
    responses = iter([requests.Timeout(), http_reply(503), http_reply(200)])
    calls = []

    def request(url, **kwargs):
        calls.append((sec_clock[0], url, kwargs))
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(requests, "get", request)
    assert sec_client.SECClient().get_company_facts("320193")["cik"] == 320193
    assert [call[0] for call in calls] == [100, 101, 103]
    assert calls[0][1].endswith("CIK0000320193.json")
    assert calls[0][2]["headers"]["User-Agent"] == "Test Research test@example.invalid"
    assert calls[0][2]["timeout"] == (3, 6)
    assert calls[0][2]["allow_redirects"] is False


@pytest.mark.parametrize("status, retry_after", [(403, None), (429, "120"), (503, "120")])
def test_sec_restrictions_stop_requests_across_issuers(sec_clock, monkeypatch, status, retry_after):
    called = []
    monkeypatch.setattr(requests, "get",
                        lambda url, **_: called.append(url) or http_reply(status, retry_after))
    with pytest.raises(requests.HTTPError):
        sec_client.SECClient().get_company_facts(320193)
    with pytest.raises(requests.RequestException, match="cooldown"):
        sec_client.SECClient().get_company_facts(789019)
    assert len(called) == 1
    minimum_delay = 120 if retry_after else 60
    assert sec_client.SECClient._cooldown == sec_clock[0] + minimum_delay


def test_invalid_contact_and_unexpected_issuer_are_rejected(sec_clock, monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *_args, **_kwargs: http_reply(200))
    with pytest.raises(ValueError, match="unexpected"):
        sec_client.SECClient().get_company_facts(789019)
    monkeypatch.setenv("SEC_USER_AGENT", "Test Research\npublic@example.invalid")
    with pytest.raises(ValueError, match="organization"):
        sec_client.SECClient().get_company_facts(320193)


def test_cache_expiry_refresh_failure_and_source_labels(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(data, "monotonic", lambda: clock[0])
    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setenv("SEC_USER_AGENT", "Test Research public@example.invalid")
    monkeypatch.setenv("CFI_CACHE_TTL", "10")
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    frame = load_statement_snapshot("MSFT", "Microsoft")
    calls = []

    def fetch(*_):
        calls.append(clock[0])
        if len(calls) > 1:
            raise requests.Timeout()
        return frame

    monkeypatch.setattr(BenchmarkEngine, "analyze_company", fetch)
    live = data.get_company("MSFT")
    assert live.attrs["source_mode"] == "live"
    assert data.get_company("MSFT").attrs["source_mode"] == "cached"
    assert calls == [0.0]
    clock[0] = 11
    stale = data.get_company("MSFT")
    assert stale.attrs["source_mode"] == "stale"
    assert stale.attrs["fetched_at"] == live.attrs["fetched_at"]
    assert data.get_company("MSFT").attrs["source_mode"] == "stale"
    assert calls == [0.0, 11]
    clock[0] = 86401
    snapshot = data.get_company("MSFT")
    assert snapshot.attrs["source_mode"] == "snapshot"
    assert snapshot.attrs["fetched_at"] is None
    assert calls == [0.0, 11, 86401]


def test_captured_archive_precedes_offline_snapshot(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "1")
    monkeypatch.setenv("CFI_ALLOW_SNAPSHOTS", "1")
    monkeypatch.setattr(data, "_cache", {})
    frame = load_statement_snapshot("MSFT", "Microsoft")
    timestamp = "2025-11-01T13:45:00+00:00"
    monkeypatch.setattr(data, "captured_data", lambda _: data.with_source(
        frame, "Captured SEC Company Facts", "captured", timestamp,
    ))
    capture = data.get_company("MSFT")
    assert (capture.attrs["source_mode"], capture.attrs["fetched_at"]) == ("captured", timestamp)
    assert data.get_company("MSFT").attrs["source_mode"] == "captured"

    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    monkeypatch.setattr(data, "_cache", {})
    fallback = data.get_company("MSFT")
    assert (fallback.attrs["source_mode"], fallback.attrs["fetched_at"]) == ("snapshot", None)


def test_annual_period_survives_missing_revenue_when_two_flow_metrics_confirm_it():
    fact = {"start": "2023-01-01", "end": "2023-12-31",
            "filed": "2024-02-01", "form": "10-K", "val": 10}
    tags = {
        "SalesRevenueNet": {"units": {"USD": [
            {**fact, "end": "2022-12-31", "start": "2022-01-01"}, {**fact, "filed": "bad"},
            {**fact, "filed": "2023-02-01"},
        ]}},
        "NetIncomeLoss": {"units": {"USD": [fact]}},
        "OperatingIncomeLoss": {"units": {"USD": [fact]}},
        "Assets": {"units": {"USD": [{"end": "2023-06-30", "filed": "2024-02-01",
                                     "form": "10-K", "val": 20}]}},
    }
    result = FinancialProcessor({"facts": {"us-gaap": tags}}).build_financial_table()
    assert result.index.strftime("%Y-%m-%d").tolist() == ["2022-12-31", "2023-12-31"]
    assert pd.isna(result.iloc[-1]["Revenue"])
    with pytest.raises(ValueError, match="Latest annual revenue"):
        ForecastEngine(result)


def test_holdout_outcome_does_not_change_automatic_model_selection():
    frame = load_statement_snapshot("META", "Meta")
    scores = ForecastEngine(frame).backtest()
    altered = frame.copy()
    altered.iloc[-1, altered.columns.get_loc("Revenue")] *= 10
    engine = ForecastEngine(altered)
    pd.testing.assert_frame_equal(engine.backtest(), scores)
    expected_holdout = ForecastEngine(frame).backtest("Holdout").set_index("Model")
    changed_holdout = engine.backtest("Holdout").set_index("Model")
    assert changed_holdout.loc["Naive", "MAE"] > expected_holdout.loc["Naive", "MAE"]


@pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "GOOGL", "AMZN", "META"])
def test_offline_snapshot_has_ten_actual_consecutive_revenue_periods(ticker):
    frame = load_statement_snapshot(ticker, ticker)
    engine = ForecastEngine(frame)
    assert len(engine.revenue) == 10
    assert engine.backtest("Holdout")["Test Observations"].eq(1).all()
    assert not engine.observations
    latest = frame.index[-1].date().isoformat()
    assert frame.attrs["provenance"][latest]["Revenue"]["filing_url"].startswith("https://www.sec.gov/")


def test_reconciliation_separates_missing_and_reconstructed_values():
    rows = list(reconciliation())
    amazon = next(row for row in rows if row["company"] == "AMZN" and row["fiscal_year"] == "2025"
                  and row["metric"] == "Total Liabilities")
    assert amazon["verification_status"] == "Match (filing lines summed)"
    assert amazon["absolute_difference_usd"] == 0
    assert any(row["verification_status"] == "Missing extracted baseline" for row in rows)



def test_meta_gross_capex_excludes_known_net_comparative():
    gross = dict(start="2022-01-01", end="2022-12-31", form="10-K",
                 filed="2023-02-02", accn="0001326801-23-000013", val=31_431_000_000)
    net = dict(gross, filed="2025-01-30", accn="0001326801-25-000017", val=31_186_000_000)
    tag = "PaymentsToAcquirePropertyPlantAndEquipment"
    data = {"cik": 1326801, "facts": {"us-gaap": {tag: {"units": {"USD": [gross, net]}}}}}
    assert FinancialProcessor(data).extract_metric([tag]).iloc[0] == gross["val"]
    data["facts"]["us-gaap"][tag]["units"]["USD"] = [net]
    assert FinancialProcessor(data).extract_metric([tag]).empty
