from copy import deepcopy
from csv import DictReader
from io import StringIO
from itertools import permutations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import data, workstation
from src.financial_processor import FinancialProcessor
from src.forecast_engine import ForecastEngine
from src.period_statements import PeriodStatements
from test_company_coverage import facts
from test_period_statements import filings  # shared four-quarter fixture


def annual_document(years=5):
    payload = facts(320193, years=years)
    for spec in payload["facts"]["us-gaap"].values():
        for row in spec["units"]["USD"]:
            row.update(accn=f'0000320193-{row["end"][2:4]}-000001', fp="FY")
    revenue = payload["facts"]["us-gaap"]["RevenueFromContractWithCustomerIncludingAssessedTax"]["units"]["USD"]
    return payload, revenue


def test_annual_overview_csv_and_model_conflicts_are_order_independent(monkeypatch):
    payload, revenue = annual_document()
    original = revenue[-1]
    observed = []
    for pair in permutations((original, dict(original, val=205))):
        revenue[4:] = pair
        frame = data.process_facts(data.resolve("AAPL"), payload)
        monkeypatch.setattr(workstation, "get_company", lambda *a, **kw: frame)
        with TestClient(workstation.app) as client:
            path = "/api/company/AAPL/"
            overview = client.get(path + "overview").json()
            csv = list(DictReader(StringIO(client.get(path + "reports/income.csv").text)))[-1]
            cell = frame.attrs["period_statements"].modeling.rows("annual", ["Revenue"], 1)[0]["cells"]["Revenue"]
            assert overview["Filing conflicts"] == csv["Filing conflicts"] == "Revenue"
            observed.append((overview["Revenue"], csv["Revenue"], cell["value"]))
    assert observed == [(None, "", None)] * 2
    assert frame.attrs["provenance"]["2025-12-31"]["Revenue"]["status"] == "conflict"
    assert "conflict" in cell["reason"].lower()
    assert pd.isna(frame.iloc[-1]["Revenue Growth (%)"])


@pytest.mark.parametrize("different_accession", [True, False])
def test_equal_priority_facts_cannot_be_resolved_by_input_order_or_accession(different_accession):
    document, revenue = annual_document(8)
    original = revenue[3]
    conflict = dict(original, val=991)
    if different_accession:
        conflict["accn"] = "0000320193-24-999999"
    amendment = dict(original, val=222, form="10-K/A", filed="2025-04-01", accn="0000320193-25-000100")
    prior = deepcopy(revenue)
    for order in permutations((original, conflict, amendment)):
        revenue[:] = prior[:3] + list(order) + prior[4:]
        parser = FinancialProcessor(document)
        records = parser.observations(parser.METRICS["Revenue"])
        end = pd.Timestamp("2024-12-31")
        assert end not in parser.select(records, "2025-02-01")
        assert parser.select(records)[end]["value"] == 222
        result = ForecastEngine(parser.build_financial_table()).evaluation_details()
        assert 2024 not in result["Fiscal Year"].tolist()
        assert 2025 not in result["Fiscal Year"].tolist()


def test_equal_values_and_same_day_amendment_preserve_provenance():
    doc, revenue = annual_document()
    row = revenue[-1]
    outputs = []
    for order in permutations((row, dict(row, form="10-K/A", val=150, accn="b"),
                               dict(row, form="10-K/A", val=150, accn="a"))):
        revenue[4:] = order
        frame = FinancialProcessor(doc).build_financial_table()
        assert frame.iloc[-1]["Revenue"] == 150
        outputs.append(frame.attrs["provenance"]["2025-12-31"]["Revenue"])
    assert all(item == outputs[0] for item in outputs)


def test_conflicting_quarter_is_unavailable_even_when_ytd_can_fill_it(filings):
    revenue = filings["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    revenue.extend([dict(revenue[1], val=900), dict(revenue[1], start=revenue[0]["start"], val=30)])
    results = []
    for _ in range(2):
        engine = PeriodStatements(filings, "general")
        for scope in (engine, engine.modeling):
            q2 = scope.rows("quarter", ["Revenue"], 4)[1]["cells"]["Revenue"]
            ttm = scope.rows("ttm", ["Revenue"], 1)[0]["cells"]["Revenue"]
            assert q2["value"] is None and "conflict" in q2["reason"].lower()
            assert ttm["value"] is None and "conflict" in ttm["reason"].lower()
            results.append((q2, ttm))
        revenue.reverse()
    assert results[:2] == results[2:]


def test_conflicting_reported_liabilities_cannot_be_filled_by_derivation():
    payload, _ = annual_document()
    liabilities = payload["facts"]["us-gaap"]["Liabilities"]["units"]["USD"]
    liabilities.append(dict(liabilities[-1], val=301))
    frame = FinancialProcessor(payload).build_financial_table()
    assert pd.isna(frame.iloc[-1]["Total Liabilities"])


def test_scope_unit_duration_and_concept_precedence():
    document, revenue = annual_document()
    row = revenue[-1]
    tags = document["facts"]["us-gaap"]
    tags["Revenues"] = {"units": {"USD": [dict(row, val=90)], "EUR": [dict(row, val=20)]}}
    later = dict(row, filed="2026-03-01", val=900)
    tags["Revenues"]["units"]["USD"].extend([
        dict(later, dimensions={"Business": "Cloud"}), dict(later, scope="parent"),
        dict(later, segment="Retail"), dict(later, consolidated=False),
        dict(later, form="8-K"), dict(later, start="2025-10-01"),
    ])
    for _ in range(2):
        frame = FinancialProcessor(document).build_financial_table()
        assert frame.iloc[-1]["Revenue"] == 90
        assert frame.attrs["provenance"]["2025-12-31"]["Revenue"]["tag"] == "Revenues"
        for spec in tags.values():
            spec["units"]["USD"].reverse()


def test_overlapping_annual_starts_and_conflicting_ytd_are_withheld(filings):
    tags = filings["facts"]["us-gaap"]
    revenue = tags["Revenues"]["units"]["USD"]
    revenue.append(dict(revenue[-1], start="2024-09-30", val=999))
    cash = tags["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
    cash.append(dict(cash[1], val=40))
    for _ in range(2):
        frame = FinancialProcessor(filings).build_financial_table()
        assert pd.isna(frame.iloc[-1]["Revenue"])
        engine = PeriodStatements(filings, "general").modeling
        assert engine.rows("annual", ["Revenue"], 1)[0]["cells"]["Revenue"]["conflict"]
        q2 = engine.rows("quarter", ["Operating Cash Flow"], 4)[1]["cells"]["Operating Cash Flow"]
        assert q2["value"] is None and q2["conflict"]
        revenue.reverse()
        cash.reverse()
