import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import workstation
from backend.public_api import PublicAdmission, projection_body_limit
from test_valuation_api import references, frame_for

PATH = "/api/company/AAPL/"
PRIVATE = "Private synthetic research source"


@pytest.fixture
def client(monkeypatch):
    item = references()["AAPL"]["request"]
    frame = frame_for(item)
    real = workstation.get_company
    monkeypatch.setattr(workstation, "get_company", lambda ticker, **kw: frame if kw else real(ticker))
    monkeypatch.setenv("CFI_PUBLIC_BURST", "600")
    app = FastAPI()
    app.middleware("http")(PublicAdmission(allow_projections=True))
    app.middleware("http")(projection_body_limit)
    app.mount("/", workstation.app)
    with TestClient(app) as c:
        yield c


def rejected(response):
    assert response.status_code == 422, response.status_code
    assert PRIVATE not in response.text
    for issue in response.json()["detail"]:
        assert set(issue) <= {"loc", "msg", "type", "ctx"}
        assert set(issue.get("ctx", {})) <= {"le", "ge", "gt", "lt", "min_length", "max_length"}
    assert response.headers["cache-control"] == "no-store"
    return response.json()["detail"][0]


def test_projection_and_valuation_sanitize_errors_and_reject_boolean_numbers(client):
    for route in ("projections", "valuation"):
        for value in (True, False, 1.1, 0, 1):
            item = references()["AAPL"]["request"]
            model = item["projection"]
            model["base"]["source"] = PRIVATE
            model["base"]["years"][0]["tax_rate"] = value
            response = client.post(PATH + route, json=model if route == "projections" else item)
            if type(value) is int:
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
            else:
                issue = rejected(response)
                assert issue["loc"][-4:] == ["base", "years", 0, "tax_rate"]
                if value == 1.1:
                    assert issue["ctx"] == {"le": 1}
        model["horizon"] -= 1
        rejected(client.post(PATH + route, json=model if route == "projections" else item))


def test_nested_input_bounds_and_unknown_fields_are_private(client):
    for branch, key in (("projection", "horizon"), ("bridge", "shares"), ("bridge", "preferred"),
                        ("grid", "terminal_steps"), ("grid", "wacc_increment"), ("terminal", "value"),
                        ("wacc", "tax"), ("wacc", "beta"), ("wacc", "debt")):
        for value in (True, False):
            item = references()["AAPL"]["request"]
            item[branch][key] = value
            item["terminal"]["source"] = PRIVATE
            rejected(client.post(PATH + "valuation", json=item))
    item = references()["AAPL"]["request"]
    item["wacc"]["mode"] = PRIVATE
    item["projection"][PRIVATE] = PRIVATE
    rejected(client.post(PATH + "valuation", json=item))
    item["terminal"]["value"] = float("nan")
    rejected(client.post(PATH + "valuation", content=json.dumps(item), headers={"Content-Type": "application/json"}))


def test_custom_scenario_json_and_compatibility(client):
    route = PATH + "scenarios"
    inputs = dict(growth=0, profit_margin=1, fcf_margin=-1.5, horizon=3)
    result = client.post(route, json=inputs)
    assert result.status_code == 200 and result.json() == client.get(route, params=inputs).json()
    assert result.headers["cache-control"] == "no-store"
    for key in inputs:
        rejected(client.post(route, json={**inputs, key: True}))
    rejected(client.post(route, json={"growth": 0}))
    rejected(client.post(route, json={**inputs, "growth": 201, "source": PRIVATE}))
    assert client.post(route, content="{}").status_code == 415
    assert client.post(route, content="x" * 16385).status_code == 413
    assert client.post(PATH + "overview", json={}).status_code == 405
