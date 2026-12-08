import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import projection, workstation
from backend.public_api import PublicAdmission
from backend.valuation import reported_shares


def references():
    return json.loads((Path(__file__).parent / "fixtures/phase2b-valuations.json").read_text())


def frame_for(inputs):
    model = inputs["projection"]
    return pd.DataFrame({"Revenue": [model["opening_revenue"]["value"]]}, index=pd.to_datetime([model["anchor_end"]]))


@pytest.mark.parametrize("ticker", ["AAPL", "COST", "TSLA"])
@pytest.mark.parametrize("scenario", projection.SCENARIOS)
def test_independent_filing_anchored_valuation(ticker, scenario, monkeypatch):
    ref = references()[ticker]
    inputs = ref["request"]
    inputs["scenario"] = scenario
    calls = []
    def lookup(symbol, *, require_period_contexts):
        calls.append((symbol, require_period_contexts))
        return frame_for(inputs)
    monkeypatch.setattr(workstation, "get_company", lookup)
    with TestClient(workstation.app) as client:
        response = client.post(f"/api/company/{ticker}/valuation", json=inputs)
    assert response.status_code == 200, response.text
    result = response.json()
    assert calls == [(ticker, True)]
    assert result["mode"] == result["projection_mode"] == "analyst-assisted"
    assert result["missing"] == result["equity_missing"] == []
    assert result["assumptions"]["terminal"] == inputs["terminal"]
    assert result["model_provenance"]["opening"]["opening_revenue"]["source"].startswith("https://www.sec.gov/")
    wacc = result["wacc"]
    assert wacc["rate"] == pytest.approx(ref["rate"], abs=1e-12, rel=0)
    if inputs["wacc"]["mode"] == "components":
        assert wacc["cost_of_equity"] == pytest.approx(ref["capm"])
        assert wacc["after_tax_debt_cost"] == pytest.approx(ref["after_tax_cost"])
        assert [wacc["weights"][key] for key in ("equity", "debt", "preferred")] == pytest.approx(ref["weights"])
    expected = ref["expected"][scenario]
    dcf = result["dcf"]
    for i, year in enumerate(dcf["schedule"]):
        assert year["year"] == int(inputs["projection"]["anchor_end"][:4]) + i + 1
        assert year["fcff"] == pytest.approx(expected["flows"][i], rel=0, abs=.01)
        assert year["discount_factor"] == pytest.approx(expected["factors"][i], rel=0, abs=1e-12)
        assert year["present_value"] == pytest.approx(expected["discounted"][i], rel=0, abs=.01)
    for field in ("terminal_metric", "terminal_value", "pv_terminal", "pv_fcff", "enterprise_value", "terminal_share"):
        assert dcf[field] == pytest.approx(expected[field], rel=0, abs=1e-12 if field == "terminal_share" else .01)
    for field in ("equity_value", "per_share"):
        assert result[field] == pytest.approx(expected[field], rel=0, abs=.01 if field == "equity_value" else 1e-8)
    assert result["bridge"]["other_claims"]["value"] == 0
    for cell, known in zip(result["sensitivity"], expected["sensitivity"], strict=True):
        assert cell["reason"] is None and cell["base"] == (known == expected["sensitivity"][4])
        for field in known:
            assert cell[field] == pytest.approx(known[field], abs=.01 if field == "enterprise_value" else 1e-12, rel=0)


def test_bridge_scope_negative_residual_and_blocked_issuers(monkeypatch):
    inputs = references()["AAPL"]["request"]
    monkeypatch.setattr(workstation, "get_company", lambda *args, **kwargs: frame_for(inputs))
    path = "/api/company/AAPL/valuation"
    with TestClient(workstation.app) as client:
        inputs["bridge"]["debt"] = 1e15
        data = client.post(path, json=inputs).json()
        assert data["per_share"] < 0 and any("signed residual" in w for w in data["warnings"])
        del inputs["bridge"]["shares"]
        data = client.post(path, json=inputs).json()
        assert data["equity_value"] < 0 and data["per_share"] is None and "period-end" in data["per_share_reason"]
        del inputs["bridge"]["cash"]
        data = client.post(path, json=inputs).json()
        assert data["dcf"] and data["equity_value"] is None and data["equity_missing"] == ["cash"]
        inputs["bridge"]["anchor_end"] = "2000-01-01"
        data = client.post(path, json=inputs).json()
        assert data["dcf"] and len(data["equity_missing"]) == 6
        assert any("excluded" in w for w in data["warnings"])
        for ticker in ("JPM", "O", "CAT"):
            blocked = client.post(path.replace("AAPL", ticker), json=inputs).json()
            assert blocked["mode"] == "unavailable" and blocked["dcf"] is None and blocked["missing"]
        inputs["bridge"].update(ticker="V", anchor_end=inputs["projection"]["anchor_end"], shares=100, cash=0)
        data = client.post(path.replace("AAPL", "V"), json=inputs).json()
        assert data["equity_value"] < 0 and data["per_share"] is None
        inputs["projection"]["base"]["years"][-1]["operating_margin"] = -1
        data = client.post(path, json=inputs).json()
        assert data["dcf"] is None and "positive final FCFF" in data["missing"][0]


@pytest.mark.parametrize(("section", "key", "value"), [
    ("terminal", "value", 1), ("terminal", "method", "ev_sales"), ("grid", "wacc_steps", 6),
    ("grid", "terminal_increment", 0), ("wacc", "tax", -1), ("wacc", "rate", .5),
    ("bridge", "shares", 0), ("bridge", "currency", "EUR"), ("bridge", "share_basis", "weighted_diluted"),
    ("projection", "anchor_end", "2000-01-01"), ("wacc", "preferred_cost", None),
])
def test_server_validation(section, key, value, monkeypatch):
    inputs = references()["AAPL"]["request"]
    frame = frame_for(inputs)
    monkeypatch.setattr(workstation, "get_company", lambda *args, **kwargs: frame)
    inputs[section][key] = value
    with TestClient(workstation.app) as client:
        assert client.post("/api/company/AAPL/valuation", json=inputs).status_code == 422


def test_public_input_limits_and_read_isolation(monkeypatch):
    inputs = references()["AAPL"]["request"]
    monkeypatch.setattr(workstation, "get_company", lambda *args, **kwargs: frame_for(inputs))
    path = "/api/company/AAPL/valuation"
    with TestClient(workstation.app) as client:
        assert client.post(path, content=b"x" * 16385).status_code == 413
        assert client.post(path, content=b"x").status_code == 415
        bad = {**inputs, "wacc": dict(mode="direct", rate=float("nan"), source="Test")}
        assert client.post(path, content=json.dumps(bad), headers={"Content-Type": "application/json"}).status_code == 422
        def fetch(rate):
            body = {**inputs, "wacc": dict(mode="direct", rate=rate, source="Test")}
            return client.post(path, json=body).json()["dcf"]["enterprise_value"]
        with ThreadPoolExecutor(4) as pool:
            a, b, c, d = pool.map(fetch, [.08, .1, .08, .1])
        assert a == c > b == d
    monkeypatch.setenv("CFI_PUBLIC_BURST", "4")
    outer = FastAPI()
    outer.middleware("http")(PublicAdmission(allow_projections=True))
    outer.mount("/", workstation.app)
    with TestClient(outer) as client:
        assert client.post(path + "/extra", json=inputs).status_code == 405
        assert client.post(path, json=inputs).status_code == 200
        assert client.post(path, json=inputs).status_code == 429


def test_reported_shares_require_matching_filing_instant_and_units(monkeypatch):
    inputs = references()["AAPL"]["request"]
    frame = frame_for(inputs)
    close = inputs["projection"]["anchor_end"]
    accession = "0000320193-26-000026"
    cell = dict(status="reported", start=None, end=close, value=100, unit="shares", accession=accession, cik="320193")
    row = {"end": frame.index[-1], "cells": {"Period-End Shares Outstanding": cell}}
    frame.attrs["period_statements"] = SimpleNamespace(modeling=SimpleNamespace(annual=[row]))
    model = dict(anchor_end=close, history={"Revenue": dict(verified=True, fact={"accession": accession})})
    issuer = SimpleNamespace(ticker="AAPL", cik="0000320193")
    monkeypatch.setattr(projection, "audit_references", lambda: {("AAPL", close, "Period-End Shares Outstanding"):
                                                               (100, 0, "filing", accession.replace("-", ""))})
    assert reported_shares(frame, issuer, model).kind == "reported"
    for key, val in [("unit", "USD"), ("end", "2026-11-01"), ("start", "2025-09-28"),
                     ("cik", "1"), ("accession", "other"), ("value", 101)]:
        row["cells"]["Period-End Shares Outstanding"] = {**cell, key: val}
        assert reported_shares(frame, issuer, model) is None
