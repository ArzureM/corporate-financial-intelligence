from calendar import monthrange
from datetime import date
from decimal import Decimal
import json
import runpy
import sys

import pytest
from pydantic import ValidationError

from backend.company_directory import ROOT, parse_directory, read_json
from backend.market_research import MarketResearch, compare_market_inputs


AS_OF = "2025-02-04"


def evidence(ticker, cik, price):
    return {
        "ticker": ticker, "cik": cik,
        "quote": {"date": AS_OF, "close_time": AS_OF + "T16:00:00-05:00", "raw_close_usd": price,
                  "source": "Synthetic unadjusted close"},
        "shares": {"date": AS_OF, "available": AS_OF + "T20:00:00Z", "count": 10,
                   "single_class_source": "Synthetic close share count"},
        "ttm": {"start": "2024-01-01", "end": "2024-12-31", "filed": "2025-02-03", "source": "Synthetic filing",
                "revenue": 100, "ebit": 20, "depreciation_amortization": 5, "earnings_attributable_to_common": 10},
        "adjustments": {"date": AS_OF, "source": "Synthetic adjustments", "cash": 20, "nonoperating_assets": 0,
                        "debt": 40, "preferred": 0, "nci": 5, "other_claims": 0},
    }


@pytest.fixture
def request_body():
    return {"as_of": AS_OF, "currency": "USD", "basis": "us-gaap-general-corporate", "peer_selection": "Synthetic cohort",
            "subject": evidence("AAPL", "0000320193", 10),
            "peers": [evidence("MSFT", "0000789019", 12), evidence("AMZN", "0001018724", 16),
                      evidence("COST", "0000909832", 20)]}


def research(body):
    directory = parse_directory(read_json(ROOT / "data" / "sec-tickers.json"))
    return compare_market_inputs(MarketResearch.model_validate_json(json.dumps(body)), directory)


def test_peer_quartiles_and_enterprise_to_equity_bridge(request_body):
    result = research(request_body)
    assert result["subject"]["market_equity_usd"] == 100
    assert result["subject"]["enterprise_value_usd"] == 125
    assert result["inputs"] == {**request_body, "beta_inputs": None}
    for method, denominator in {"ev_revenue": 100, "ev_ebit": 20, "ev_ebitda": 25}.items():
        row = result["implied"][method]
        assert row["sample"] == 3
        for quartile, ev in {"lower_quartile": 165, "median": 185, "upper_quartile": 205}.items():
            assert row["multiples"][quartile] == pytest.approx(float(Decimal(ev) / Decimal(denominator)))
            assert row["enterprise_usd"][quartile] == pytest.approx(ev)
            assert row["equity_usd"][quartile] == pytest.approx(ev - 25)
    earnings = result["implied"]["price_earnings"]
    assert earnings["enterprise_usd"] is None
    assert earnings["equity_usd"] == {"lower_quartile": 140, "median": 160, "upper_quartile": 180}


def test_market_exclusions_and_partial_subject_bridge(request_body):
    request_body["subject"]["adjustments"].pop("debt")
    request_body["peers"][0]["ttm"]["earnings_attributable_to_common"] = -1
    result = research(request_body)
    assert result["implied"]["ev_revenue"]["enterprise_usd"]["median"] == 185
    assert result["implied"]["ev_revenue"]["equity_usd"] is None
    assert result["implied"]["price_earnings"]["sample"] == 2
    assert result["implied"]["price_earnings"]["equity_usd"] is None
    request_body["peers"][0]["quote"]["date"] = "2025-02-03"
    request_body["peers"][1]["ttm"]["filed"] = AS_OF
    request_body["peers"] += [request_body["peers"][2], evidence("GOOGL", "0001652044", 99),
                              evidence("AAPL", "0000320193", 10), evidence("TSLA", "0000320193", 90)]
    result = research(request_body)
    assert all(entry["sample"] == 0 for entry in result["implied"].values())
    assert all(result["peers"][i]["reasons"].get(key) for i, key in enumerate(
        ["market_equity", "ttm", "sample", "sample", "market_equity", "sample", "issuer"]))


def test_market_beta_matches_known_returns_and_rejects_unpaired_series(request_body):
    stock, market = [], []
    stock_price, market_price = Decimal(100), Decimal(100)
    for i in range(25):
        year, month_index = divmod(2023 * 12 + i, 12)
        month = month_index + 1
        point = date(year, month, monthrange(year, month)[1]).isoformat()
        change = Decimal("0.01") if i % 2 else Decimal("-0.02")
        stock_price *= 1 + 2 * change
        market_price *= 1 + change
        stock.append({"date": point, "adjusted_close": float(stock_price)})
        market.append({"date": point, "adjusted_close": float(market_price)})
    request_body["beta_inputs"] = {"ticker": "AAPL", "basis": "monthly-dividend-and-split-adjusted",
                                   "benchmark": "Synthetic broad market", "instrument_source": "Test", "benchmark_source": "Test",
                                   "instrument": stock, "market": market}
    assert research(request_body)["beta"]["value"] == pytest.approx(2, abs=1e-12)
    market.pop(12)
    beta = research(request_body)["beta"]
    assert beta["value"] is None
    assert beta["pairs"] == 22
    market.insert(12, {"date": stock[12]["date"], "adjusted_close": 100})
    for row in market:
        row["adjusted_close"] = 100
    assert "variance" in research(request_body)["beta"]["reason"]


def test_market_contract_prohibits_boolean_numbers_and_adjusted_valuation_prices(request_body):
    request_body["subject"]["shares"]["count"] = True
    request_body["peers"][0]["quote"]["adjusted_close"] = 1
    with pytest.raises(ValidationError) as failure:
        research(request_body)
    assert {error["type"] for error in failure.value.errors()} == {"int_type", "extra_forbidden"}


def test_market_refuses_share_evidence_published_after_same_day_close(request_body):
    request_body["peers"][0]["shares"]["available"] = AS_OF + "T21:01:00Z"
    assert research(request_body)["implied"]["ev_revenue"]["sample"] == 2
    request_body["peers"][0]["shares"]["available"] = AS_OF + "T21:00:00Z"
    assert research(request_body)["implied"]["ev_revenue"]["sample"] == 3


def test_local_market_research_command(request_body, tmp_path, monkeypatch, capsys):
    source = tmp_path / "market.json"
    source.write_text(json.dumps(request_body), encoding="utf8")
    monkeypatch.setattr(sys, "argv", ["market_research", str(source)])
    runpy.run_module("scripts.market_research", run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert report == research(request_body)
