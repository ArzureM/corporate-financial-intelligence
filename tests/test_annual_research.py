from decimal import Decimal
import json
import runpy
import sys

import pytest
from pydantic import ValidationError

from backend.annual_research import AnnualResearch, analyze_annual_inputs
from backend.company_directory import Company


def balance(end, assets, equity, debt, current_assets, current_liabilities):
    return {"end": end, "source": "Synthetic balance evidence", "assets": assets, "common_equity": equity,
            "current_assets": current_assets, "current_liabilities": current_liabilities,
            "total_long_term_debt_including_current": debt, "operating_assets": 120, "operating_liabilities": 20,
            "interest_bearing_debt": debt, "cash_and_equivalents": 10, "liquid_short_term_investments": 8,
            "trade_receivables": 12}


@pytest.fixture
def body():
    return {"ticker": "AAPL", "cik": "0000320193", "currency": "USD", "basis": "us-gaap-general-corporate",
            "scope_source": "Synthetic consolidated annual scope",
            "opening": balance("2022-09-24", 120, 50, 50, 48, 24),
            "years": [
                {"end": balance("2023-09-30", 130, 56, 50, 60, 30), "source": "2023 synthetic fiscal year",
                 "revenue": 80, "gross_profit": 32, "net_income_before_extraordinary_items": 8,
                 "operating_cash_flow": 10, "issued_common_equity": False},
                {"end": balance("2024-09-28", 140, 64, 45, 80, 32), "source": "2024 synthetic fiscal year",
                 "revenue": 100, "gross_profit": 45, "operating_ebit": 24, "operating_cash_taxes": 6,
                 "compatible_pretax_income": 22, "common_net_income": 15, "net_income_before_extraordinary_items": 16,
                 "operating_cash_flow": 20, "depreciation_amortization": 4, "gross_interest_expense": 2,
                 "issued_common_equity": False},
            ]}


def calculate(payload):
    issuer = Company("AAPL", "Apple Inc.", "0000320193")
    return analyze_annual_inputs(AnnualResearch.model_validate_json(json.dumps(payload)), {issuer.ticker: issuer})


def test_annual_analytics_reconcile_to_independent_calculations(body):
    initial, current = calculate(body)["years"]
    # 2023 has enough source balances for current signals, but no prior income statement.
    assert initial["health"]["score"] is None
    assert current["health"]["score"] == 9
    dupont = current["dupont"]
    for name in ("common_roe", "three_part_roe", "five_part_roe"):
        assert dupont[name] == pytest.approx(float(Decimal(15) / ((Decimal(56) + 64) / 2)))
    assert current["capital_efficiency"]["roic"] == pytest.approx(float((Decimal(24) - 6) / 100))
    assert current["ratios"]["quick_ratio"] == pytest.approx(float(Decimal(30) / 32))
    assert current["ratios"]["interest_coverage"] == 12
    assert current["ratios"]["net_debt_to_ebitda"] == pytest.approx(float(Decimal(35) / 28))


def test_annual_missing_and_zero_are_distinct_and_unsafe_denominators_are_withheld(body):
    row = body["years"][-1]
    row["gross_profit"] = 40
    row["gross_interest_expense"] = 0
    row["issued_common_equity"] = None
    row["end"]["common_equity"] = -15
    row["end"]["operating_assets"] = 15
    row["end"].pop("liquid_short_term_investments")
    row["operating_cash_taxes"] = 0
    result = calculate(body)["years"][-1]
    assert result["health"]["signals"]["improving_gross_margin"] == 0
    assert result["health"]["missing_signals"] == ["no_common_issuance"]
    assert result["health"]["score"] is None
    assert result["dupont"]["three_part_roe"] is None
    assert result["capital_efficiency"]["roic"] is None
    assert result["capital_efficiency"]["nopat_usd"] == 24
    assert result["ratios"]["quick_ratio"] is None
    assert result["ratios"]["interest_coverage"] is None


def test_annual_rejects_gapped_years_and_mismatched_issuer(body):
    body["cik"] = "0000789019"
    assert calculate(body)["mode"] == "unavailable"
    body["years"][1]["end"]["end"] = "2025-09-28"
    with pytest.raises(ValidationError, match="consecutive fiscal years"):
        calculate(body)


def test_local_annual_research_command(body, tmp_path, monkeypatch, capsys):
    source = tmp_path / "annual.json"
    source.write_text(json.dumps(body), encoding="utf8")
    monkeypatch.setattr(sys, "argv", ["annual_research", str(source)])
    runpy.run_module("scripts.annual_research", run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert report == calculate(body)
