from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from backend import api, workstation
from backend.contracts import Forecast, Overview, Projection, Quality, Readiness
from test_projection_api import request_body

PREFIX = "/api/company/{ticker}/"


def test_openapi_declares_json_and_csv_media():
    paths = workstation.app.openapi()["paths"]

    def content(path, method="get"):
        return paths[PREFIX + path][method]["responses"]["200"]["content"]

    for path, method, model in [
        ("overview", "get", Overview), ("validation", "get", Quality),
        ("projections", "get", Readiness), ("projections", "post", Projection),
        ("forecast", "get", Forecast), ("backtest", "get", Forecast),
    ]:
        assert content(path, method)["application/json"]["schema"]["$ref"].endswith("/" + model.__name__)
    for path in ("reports/{kind}.csv", "reconciliation.csv"):
        assert set(content(path)) == {"text/csv"}
    assert set(content("period-statements")) == {"application/json", "text/csv"}


def test_wire_payloads_nullable_industry_and_status():
    with TestClient(workstation.app) as client:
        path = PREFIX.format(ticker="AAPL")
        original = client.get(path + "overview")
        overview = original.json()
        assert original.headers["X-CFIE-Revision"] == overview["Source Revision"]
        assert original.content == client.get(path + "overview").content
        bank = {**overview, "Industry Profile": "bank", "Revenue": None, "Deposits": 4000}
        assert Overview.model_validate(bank).model_dump(by_alias=True, exclude_unset=True) == bank
        with pytest.raises(ValidationError):
            Overview.model_validate({**overview, "Revenue": True})
        for endpoint, contract in (("validation", Quality), ("projections", Readiness)):
            data = client.get(path + endpoint).json()
            assert contract.model_validate(data).model_dump(exclude_unset=True) == data
        forecast = client.get(path + "forecast").json()
        assert Forecast.model_validate(forecast).model_dump(by_alias=True) == forecast
        assert client.get(path + "backtest").json() == forecast
        with pytest.raises(ValidationError):
            Forecast.model_validate({**forecast, "forecasts": [{**forecast["forecasts"][0], "Forecast Revenue": True}]})
        request = {**request_body(), "anchor_end": overview["Fiscal Period End"]}
        result = client.post(path + "projections", json=request).json()
        assert Projection.model_validate(result).model_dump(exclude_unset=True) == result
        assert result["units"] == {"amounts": "USD", "rates": "decimal fraction"}
        assert result["scenarios"]["base"]["rows"][0]["fcff"] == -20
        request["base"]["years"][0]["tax_rate"] = False
        error = client.post(path + "projections", json=request)
        assert error.status_code == 422 and "input" not in error.json()["detail"][0]
        for endpoint in ("reports/research.csv", "reconciliation.csv"):
            assert client.get(path + endpoint).headers["content-type"].startswith("text/csv")


def test_legacy_nine_get_operations_still_serve_annual_research():
    paths = api.app.openapi()["paths"]
    assert len(paths) == 9
    with TestClient(api.app) as client:
        for path in paths:
            assert "get" in paths[path]
            response = client.get(path.format(ticker="AAPL"))
            assert response.status_code == 200, path
            assert response.json()
