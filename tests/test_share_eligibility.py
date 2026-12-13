import pytest
from fastapi.testclient import TestClient

from backend import data, projection, workstation
from backend.company_directory import Company
from test_valuation_api import frame_for, references


@pytest.mark.parametrize("symbol", ["GOOGM", "GOOGN", "METAM", "goog", "googl", "META", "metam"])
def test_alternate_symbols_cannot_bypass_share_review(symbol, monkeypatch):
    monkeypatch.setattr(data, "_cache", {})
    with TestClient(workstation.app) as client:
        path = f"/api/company/{symbol}/"
        state = client.get(path + "projections").json()
        inputs = references()["AAPL"]["request"]
        inputs["projection"]["anchor_end"] = inputs["bridge"]["anchor_end"] = state["anchor_end"]
        inputs["bridge"].update(ticker=symbol.upper(), source="Synthetic common equity bridge")
        inputs["projection"]["opening_revenue"].update(value=1000000000, source="Synthetic opening revenue")
        result = client.post(path + "valuation", json=inputs)
        assert result.status_code == 200
        body = result.json()
        assert body["dcf"] and body["equity_value"] is not None
        assert body["per_share"] is None
        assert body["bridge"]["shares"]["value"] is None
        assert body["per_share_reason_code"] == "share_class_review"
        assert state["share_eligibility"]["reason_code"] == body["per_share_reason_code"]


def test_enumerate_reviewed_listings_and_unknown_security(monkeypatch):
    inputs = references()["AAPL"]["request"]
    monkeypatch.setattr(workstation, "get_company", lambda *args, **kwargs: frame_for(inputs))
    reviewed = [entry for entry in data.directory.get().values() if entry.cik.lstrip("0") in projection.REVIEWED]
    with TestClient(workstation.app) as client:
        for issuer in reviewed:
            inputs["bridge"]["ticker"] = issuer.ticker
            result = client.post(f"/api/company/{issuer.ticker}/valuation", json=inputs).json()
            eligible = issuer.ticker in {"MSFT", "AMZN", "WMT", "NVDA", "TSLA", "AAPL", "COST", "CVX"}
            assert (result["per_share"] is not None) == eligible, issuer.ticker
        for cik in ("320193", "0000320193", "1652044", "0001652044"):
            assert not projection.share_eligibility(Company("ALIAS", "Test", cik))["eligible"]
        assert not projection.share_eligibility(Company("AAPL", "Test", "0001652044"))["eligible"]
        assert projection.share_eligibility(Company("aapl", "Test", "320193"))["eligible"]
