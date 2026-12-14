from copy import deepcopy

import pandas as pd
import pytest

from backend import projection, workstation
from backend.company_directory import directory
from src.forecast_engine import ForecastEngine
from test_projection_api import financials, request_body


def counter(monkeypatch):
    original = ForecastEngine.evaluation_details
    calls = []

    def count(engine):
        calls.append(tuple(engine.revenue))
        return original(engine)

    monkeypatch.setattr(ForecastEngine, "evaluation_details", count)
    return calls


@pytest.mark.parametrize("model", [None, "Naive", "CAGR"])
@pytest.mark.parametrize("vintage", [True, False])
def test_one_selection_and_holdout_with_identical_outputs(monkeypatch, model, vintage):
    frame = financials()
    frame.loc[pd.Timestamp("2020-09-26")] = [60]
    frame = frame.sort_index()
    if vintage:
        records = [{"end": str(end.date()), "filed": f"{end.year}-11-01", "value": value,
                    "tag": "Revenues", "form": "10-K", "accn": str(end.year)}
                   for end, value in frame["Revenue"].items()]
        frame.attrs["revenue_observations"] = records + [{**records[0], "value": 105, "filed": "2025-12-28"}]
    engine = ForecastEngine(frame)
    values, scores = engine.forecast(3, model)
    expected = {"forecasts": workstation.records(values), "backtesting": workstation.records(scores),
                "holdout": workstation.records(engine.backtest("Holdout")),
                "details": workstation.records(engine.evaluation_details()), "point_in_time": vintage}
    calls = counter(monkeypatch)
    assert workstation.forecast_payload(frame, 3, model) == expected
    assert len(calls) == 1
    frame.iloc[-1, 0] = 120
    workstation.forecast_payload(frame, 1, "Naive")
    assert len(calls) == 2 and calls[0] != calls[1]
    with pytest.raises(ValueError, match="five annual"):
        workstation.forecast_payload(frame.iloc[:3], 1)
    assert len(calls) == 2


def test_equivalent_scenarios_share_only_same_request_and_preserve_manual_drivers(monkeypatch):
    frame = financials()
    company = directory.get()["AAPL"]
    data = request_body()
    calls = counter(monkeypatch)

    def run():
        request = projection.ProjectionRequest.model_validate(deepcopy(data))
        return projection.run_model(frame, company, request)["scenarios"]

    manual = run()
    assert not calls
    for name in ("base", "optimistic", "pessimistic"):
        data[name]["revenue_method"] = "statistical"
        del data[name]["years"][0]["growth"]
    result = run()
    assert len(calls) == 1
    assert result["optimistic"]["rows"] == result["base"]["rows"] == result["pessimistic"]["rows"]
    result["optimistic"]["revenue_forecast"]["values"].clear()
    assert result["base"]["revenue_forecast"]["values"]
    data["base"] = request_body()["base"]
    assert run()["base"] == manual["base"]
    assert len(calls) == 2
    data["opening_revenue"]["value"] = 99
    mismatch = run()
    assert "same revenue anchor" in mismatch["optimistic"]["missing"][0]
    assert mismatch["base"]["rows"] and len(calls) == 2
