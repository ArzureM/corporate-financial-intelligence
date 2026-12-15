from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend import workstation
from src.financial_processor import FinancialProcessor
from src.period_statements import PeriodStatements


@pytest.fixture
def filings():
    quarters = [
        ("2024-09-29", "2024-12-28", "2025-01-30", "Q1", 10, 4, 100),
        ("2024-12-29", "2025-03-29", "2025-05-01", "Q2", 20, 11, 110),
        ("2025-03-30", "2025-06-28", "2025-07-31", "Q3", 30, 21, 120),
        ("2025-06-29", "2025-09-27", "2025-10-30", "FY", 40, 34, 130),
    ]
    facts = {tag: {"units": {"USD": []}} for tag in (
        "Revenues", "NetCashProvidedByUsedInOperatingActivities", "Assets",
    )}
    for i, (start, end, filed, ordinal, revenue, cash, assets) in enumerate(quarters):
        base = {"end": end, "filed": filed, "form": "10-K" if ordinal == "FY" else "10-Q",
                "fp": ordinal, "accn": f"0000320193-25-00000{i}"}
        facts["Revenues"]["units"]["USD"].append({**base, "start": start, "val": revenue})
        if ordinal == "FY":
            facts["Revenues"]["units"]["USD"].append({**base, "start": "2024-09-29", "val": 100})
        facts["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"].append(
            {**base, "start": "2024-09-29", "val": cash})
        facts["Assets"]["units"]["USD"].append({**base, "val": assets})
    return {"cik": 320193, "entityName": "Synthetic issuer", "facts": {"us-gaap": facts}}


METRICS = ["Revenue", "Operating Cash Flow", "Total Assets", "Free Cash Flow"]


def rows(filings, period="quarter", profile="general"):
    return [row["cells"] for row in PeriodStatements(filings, profile).rows(period, METRICS, 20)]


def test_collisions_cash_flow_and_ttm(filings):
    annual = FinancialProcessor(filings).build_financial_table()
    assert annual["Revenue"].tolist() == [100]
    result = rows(filings)
    assert [row["Revenue"]["value"] for row in result] == [10, 20, 30, 40]
    assert [row["Operating Cash Flow"]["value"] for row in result] == [4, 7, 10, 13]
    assert result[1]["Operating Cash Flow"]["operands"][1]["filed"] == "2025-01-30"
    assert result[3]["Operating Cash Flow"]["status"] == "derived"
    assert result[3]["Free Cash Flow"]["status"] == "missing"
    ttm = rows(filings, "ttm")[-1]
    assert [ttm[key]["value"] for key in METRICS[:3]] == [100, 34, 130]
    assert ttm["Total Assets"]["status"] == "reported"
    assert rows(filings, "ttm", "bank")[-1]["Free Cash Flow"]["status"] == "inapplicable"


def test_q4_standalone_derivation_and_53_week_calendar(filings):
    metrics = filings["facts"]["us-gaap"]
    revenues = metrics["Revenues"]["units"]["USD"]
    revenues.pop(3)
    for tag in metrics.values():
        for entry in tag["units"]["USD"]:
            if entry["fp"] == "FY":
                entry["end"] = "2025-10-04"
    q4 = rows(filings)[-1]["Revenue"]
    assert q4["status"] == "derived"
    assert q4["value"] == 40
    assert [item["value"] for item in q4["operands"]] == [100, 10, 20, 30]
    assert rows(filings, "ttm")[-1]["Revenue"]["value"] == 100


def test_missing_quarter_and_incompatible_start(filings):
    metrics = filings["facts"]["us-gaap"]
    missing = deepcopy(filings)
    for item in missing["facts"]["us-gaap"].values():
        item["units"]["USD"] = [entry for entry in item["units"]["USD"] if entry["fp"] != "Q2"]
    assert rows(missing, "ttm")[-1]["Operating Cash Flow"]["value"] is None
    metrics["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"][1]["start"] = "2024-10-01"
    assert rows(filings)[1]["Operating Cash Flow"]["value"] is None
    assert rows(filings)[-1]["Operating Cash Flow"]["value"] is None


def test_amendment_preferred_and_unpaired_restatement_blocks_derivation(filings):
    metrics = filings["facts"]["us-gaap"]
    revenue = metrics["Revenues"]["units"]["USD"]
    revenue.append({**revenue[1], "val": 22, "form": "10-Q/A", "filed": "2025-05-06", "accn": "0000320193-25-000050"})
    cash = metrics["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
    cash.append({**cash[1], "val": 12, "form": "10-Q/A", "filed": "2025-05-06", "accn": "0000320193-25-000050"})
    result = rows(filings)
    assert result[1]["Revenue"]["value"] == 22
    assert result[1]["Revenue"]["form"] == "10-Q/A"
    assert result[2]["Operating Cash Flow"]["value"] is None
    assert rows(filings, "ttm")[-1]["Operating Cash Flow"]["value"] is None


def test_period_endpoint_export_and_annual_snapshot(filings, monkeypatch):
    frame = FinancialProcessor(filings).build_financial_table()
    monkeypatch.setattr(workstation, "get_company", lambda ticker, **kwargs: frame)
    with TestClient(workstation.app) as client:
        url = "/api/company/AAPL/period-statements?period=ttm&section=cash"
        assert client.get(url).json()["rows"] == []
        frame.attrs["period_statements"] = PeriodStatements(filings, "general")
        response = client.get(url + "&limit=1")
        assert response.status_code == 200
        assert response.json()["rows"][0]["cells"]["Operating Cash Flow"]["value"] == 34
        assert client.get(url + "&limit=21").status_code == 422
        assert client.get(url + "&format=csv").headers["content-type"].startswith("text/csv")
        assert client.get("/api/company/AAPL/financials?section=income").json()[0]["Revenue"] == 100


def test_explicit_period_request_refreshes_preferred_snapshot_once(filings, monkeypatch, tmp_path):
    import requests

    from backend import data
    from src.sec_client import SECClient

    monkeypatch.setenv("CFI_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("CFI_PREFER_SNAPSHOTS", "1")
    monkeypatch.setenv("CFI_ALLOW_CAPTURES", "0")
    monkeypatch.setenv("SEC_USER_AGENT", "Synthetic contact team@example.invalid")
    monkeypatch.setattr(data, "_cache", {})
    calls = []

    def fetch(_, cik):
        calls.append(cik)
        raise requests.ConnectionError("synthetic outage")

    monkeypatch.setattr(SECClient, "get_company_facts", fetch)
    assert data.get_company("AAPL").attrs["source_mode"] == "snapshot"
    assert not calls
    for _ in range(2):
        assert data.get_company("AAPL", require_period_contexts=True).attrs["source_mode"] == "snapshot"
    assert calls == ["0000320193"]

    def available(_, cik):
        assert cik == "0000320193"
        return filings

    monkeypatch.setattr(data, "_cache", {})
    monkeypatch.setattr(SECClient, "get_company_facts", available)
    assert data.get_company("AAPL", require_period_contexts=True).attrs["period_statements"].quarters

@pytest.mark.parametrize("period", ["quarter", "ttm"])
@pytest.mark.parametrize("section", ["income", "balance", "cash"])
def test_period_csv_round_trips_json_provenance(filings, monkeypatch, period, section):
    import csv
    import io
    import json
    from decimal import Decimal

    frame = FinancialProcessor(filings).build_financial_table()
    frame.attrs.update(
        period_statements=PeriodStatements(filings, "bank"),
        source="Fixture Company Facts",
        source_mode="captured",
        fetched_at="2025-11-01T00:00:00+00:00",
    )
    monkeypatch.setattr(workstation, "get_company", lambda ticker, **kwargs: frame)
    url = f"/api/company/AAPL/period-statements?period={period}&section={section}&limit=2"

    def leaves(cell):
        if cell["status"] == "reported":
            yield cell
        for operand in cell.get("operands", []):
            yield from leaves(operand)

    with TestClient(workstation.app) as client:
        response = client.get(url)
        assert response.status_code == 200
        body = response.json()
        assert body["period"] == period
        assert body["source"] == frame.attrs["source"]
        assert body["source_mode"] == "captured"
        assert body["fetched_at"] == frame.attrs["fetched_at"]
        assert body["notice"] is None
        assert [(row["end"], row["quarter"]) for row in body["rows"]] == [
            ("2025-06-28", 3), ("2025-09-27", 4),
        ]
        export = client.get(url + "&format=csv")
        assert export.status_code == 200
        assert export.headers["content-disposition"] == f'attachment; filename="AAPL-{section}-{period}.csv"'
        exported = list(csv.DictReader(io.StringIO(export.text)))
        expected = [(row, metric, cell) for row in body["rows"] for metric, cell in row["cells"].items()]
        assert len(exported) == len(expected)
        for line, (row, metric, cell) in zip(exported, expected, strict=True):
            assert line["Period"] == period
            assert line["Fiscal Period End"] == row["end"]
            assert line["Start"] == (row["start"] or "")
            assert line["Fiscal Quarter"] == str(row["quarter"])
            assert line["Metric"] == metric
            assert line["Status"] == cell["status"]
            assert json.loads(line["Provenance"]) == cell
            value = line["Value (USD)"]
            assert (Decimal(value) if value else None) == cell["value"]
            for leaf in leaves(cell):
                assert leaf["unit"] == "USD"
                assert leaf["tag"] and leaf["filed"] >= leaf["end"]
                assert leaf["accession"].replace("-", "") in leaf["filing_url"]
        last = body["rows"][-1]["cells"]
        if section == "balance":
            assert last["Total Assets"]["value"] == 130
            assert last["Total Assets"]["status"] == "reported"
            assert last["Current Assets"]["status"] == "missing"
        if section == "cash":
            assert last["Operating Cash Flow"]["status"] == "derived"
            assert last["Free Cash Flow"]["status"] == "inapplicable"

    with TestClient(workstation.app) as client:
        for key, value in [("period", "annual"), ("section", "other"), ("format", "xml"), ("limit", 0)]:
            params = {"period": period, "section": section, key: value}
            assert client.get("/api/company/AAPL/period-statements", params=params).status_code == 422


def test_incompatible_capex_concepts_prevent_quarter_and_ttm_derivation(filings):
    facts = filings["facts"]["us-gaap"]
    cash = facts["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
    facts["PaymentsToAcquirePropertyPlantAndEquipment"] = {
        "units": {"USD": [{**cash[0], "val": 2}, {**cash[3], "val": 64}]},
    }
    facts["PaymentsToAcquireProductiveAssets"] = {
        "units": {"USD": [{**cash[1], "val": 5}, {**cash[2], "val": 9}]},
    }
    engine = PeriodStatements(filings, "general")
    quarter = [row["cells"]["Capital Expenditures"]
               for row in engine.rows("quarter", ["Capital Expenditures"], 4)]
    assert [cell["value"] for cell in quarter] == [2, None, 4, None]
    ttm = engine.rows("ttm", ["Capital Expenditures"], 1)[0]["cells"]["Capital Expenditures"]
    assert ttm["value"] is None
    assert ttm["status"] == "missing"


def test_modeling_periods_preserve_units_zero_and_nonadditive_shares(filings):
    facts = filings["facts"]["us-gaap"]
    revenue = facts["Revenues"]["units"]["USD"]
    cash = facts["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
    balance = facts["Assets"]["units"]["USD"]
    facts["OperatingIncomeLoss"] = {"units": {"USD": [{**revenue[-1], "val": 60}]}}
    facts["InterestExpenseNonoperating"] = {"units": {"USD": [{**revenue[-1], "val": 4}]}}
    facts["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"] = {
        "units": {"USD": [{**revenue[-1], "val": 56}]},
    }
    facts["WeightedAverageNumberOfSharesOutstandingBasic"] = {
        "units": {"shares": [{**cash[0], "val": 10}, {**cash[1], "val": 11}, {**cash[3], "val": 14}]},
    }
    facts["CommonStockSharesOutstanding"] = {"units": {"shares": [{**balance[-1], "val": 17}]}}
    facts["PreferredStockValue"] = {"units": {"USD": [{**balance[-1], "val": 0}]}}
    facts["DepreciationDepletionAndAmortization"] = {
        "units": {"USD": [{**entry, "val": val} for entry, val in zip(cash, [2, 5, 9, 14], strict=True)]},
    }
    facts["IncomeTaxExpenseBenefit"] = {"units": {"EUR": [{**cash[-1], "val": 29}]}}
    names = ["Operating Income", "EBIT", "Interest Expense", "Basic Weighted-Average Shares",
             "Period-End Shares Outstanding", "Preferred Equity", "Depreciation and Amortization", "Income Tax Expense"]
    engine = PeriodStatements(filings, "general").modeling
    annual = engine.rows("annual", names, 1)[0]["cells"]
    assert annual["Operating Income"]["value"] == annual["EBIT"]["value"] == 60
    assert annual["EBIT"]["status"] == "derived"
    assert annual["Interest Expense"]["tag"] == "InterestExpenseNonoperating"
    assert annual["Basic Weighted-Average Shares"]["unit"] == "shares"
    assert annual["Preferred Equity"]["value"] == 0
    assert annual["Preferred Equity"]["status"] == "reported"
    assert annual["Income Tax Expense"]["value"] is None
    assert engine.rows("quarter", names, 4)[1]["cells"]["Basic Weighted-Average Shares"]["status"] == "missing"
    assert engine.rows("quarter", names, 1)[0]["cells"]["Depreciation and Amortization"]["value"] == 5
    ttm = engine.rows("ttm", names, 1)[0]["cells"]
    assert ttm["Basic Weighted-Average Shares"]["value"] == 14
    assert ttm["Period-End Shares Outstanding"]["value"] == 17
    assert ttm["Depreciation and Amortization"]["value"] == 14
    bank = PeriodStatements(filings, "bank").modeling.rows("annual", names, 1)[0]["cells"]
    assert bank["Operating Income"]["status"] == bank["EBIT"]["status"] == "inapplicable"


def test_validation_evidence_and_modeling_api_exports(filings, monkeypatch):
    import csv
    import io

    facts = filings["facts"]["us-gaap"]
    base = facts["Assets"]["units"]["USD"][-1]
    flow = facts["Revenues"]["units"]["USD"][-1]
    for tag, entry, value in [
        ("Liabilities", base, 100), ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", base, 30),
        ("LongTermDebt", base, 30), ("LongTermDebtCurrent", base, 8), ("LongTermDebtNoncurrent", base, 19),
        ("CostOfRevenue", flow, 40), ("GrossProfit", flow, 60), ("CashAndCashEquivalentsAtCarryingValue", base, 7),
        ("NetCashProvidedByUsedInInvestingActivities", flow, -20),
        ("NetCashProvidedByUsedInFinancingActivities", flow, -5),
        ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", flow, 0),
        ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect",
         flow, 9),
    ]:
        facts[tag] = {"units": {"USD": [{**entry, "val": value}]}}
    facts["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append({**base, "val": 8})
    facts["CommonStockSharesOutstanding"] = {"units": {"shares": [{**base, "val": 123}]}}
    frame = FinancialProcessor(filings).build_financial_table()
    frame.attrs["period_statements"] = PeriodStatements(filings, "general")
    monkeypatch.setattr(workstation, "get_company", lambda ticker, **kwargs: frame)
    with TestClient(workstation.app) as client:
        result = client.get("/api/company/AAPL/validation/modeling")
        assert result.status_code == 200
        checks = {check["name"]: check["status"] for check in result.json()["rows"][-1]["checks"]}
        assert checks["Balance sheet identity"] == "passed"
        assert checks["Long-term debt components"] == "failed"
        assert checks["Gross profit reconciliation"] == "passed"
        assert checks["Cash flow activity reconciliation"] == "passed"
        assert checks["Duplicate fact conflicts"] == "failed"
        assert checks["Cash flow cash balance rollforward"] == "unavailable"
        assert checks["Annual and quarterly revenue"] == "passed"
        assert checks["Annual and quarterly operating cash flow"] == "unavailable"
        assert client.get("/api/company/AAPL/validation/modeling?period=quarter").status_code == 200
        url = "/api/company/AAPL/period-statements?period=annual&scope=modeling&section=balance"
        body = client.get(url).json()
        cells = body["rows"][-1]["cells"]
        assert cells["Period-End Shares Outstanding"]["value"] == 123
        assert cells["Cash and Cash Equivalents"]["status"] == "missing"
        exported = list(csv.DictReader(io.StringIO(client.get(url + "&format=csv").text)))
        shares = next(row for row in exported if row["Metric"] == "Period-End Shares Outstanding")
        assert shares["Unit"] == "shares"
        assert float(shares["Value"]) == 123
        assert "Period-End Shares Outstanding" in body["definitions"]


def test_modeling_validation_detects_overlap_units_and_vintage(filings):
    from src.modeling_validation import validate_periods

    facts = filings["facts"]["us-gaap"]
    revenue = facts["Revenues"]["units"]["USD"]
    revenue.append({**revenue[1], "start": "2024-12-30"})
    revised = {**revenue[1], "val": 22, "form": "10-Q/A", "filed": "2025-05-06",
               "accn": "0000320193-25-000050"}
    revenue.append(revised)
    facts["IncomeTaxExpenseBenefit"] = {"units": {"EUR": [{**revenue[1], "val": 7}]}}
    rows = validate_periods(PeriodStatements(filings, "bank").modeling, "quarter", 4)
    checks = {check["name"]: check for check in rows[1]["checks"]}
    assert checks["Overlapping duration contexts"]["status"] == "failed"
    assert checks["Restatement and filing lineage"]["status"] == "unavailable"
    assert "EUR" in checks["Selected units and currency"]["detail"]
    assert checks["Gross profit reconciliation"]["status"] == "inapplicable"


def test_reclassification_and_disposal_group_do_not_create_false_failures(filings):
    from src.modeling_validation import validate_periods

    facts = filings["facts"]["us-gaap"]
    base = facts["Assets"]["units"]["USD"][-1]
    flow = facts["Revenues"]["units"]["USD"][-1]
    for tag, entry, value in [
        ("DebtCurrent", base, 100), ("ShortTermBorrowings", base, 20),
        ("LongTermDebtCurrent", base, 35), ("ShortTermDebtRefinancedAmount", flow, 80),
        ("NetCashProvidedByUsedInInvestingActivities", flow, -20),
        ("NetCashProvidedByUsedInFinancingActivities", flow, -5),
        ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", flow, 0),
        ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect",
         flow, 6),
        ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffectDisposalGroupIncludingDiscontinuedOperations",
         flow, 9),
    ]:
        facts[tag] = {"units": {"USD": [{**entry, "val": value}]}}
    engine = PeriodStatements(filings, "general").modeling
    debt = engine.rows("annual", ["Current Debt"], 1)[0]["cells"]["Current Debt"]
    assert debt["status"] == "missing"
    assert {cell["value"] for cell in debt["operands"]} == {100, 80}
    checks = {check["name"]: check["status"] for check in validate_periods(engine, "annual", 1)[0]["checks"]}
    assert checks["Current debt components"] == "unavailable"
    assert checks["Cash flow activity reconciliation"] == "passed"


def test_audited_cash_bridge_and_issuer_mapping_require_exact_scope(filings):
    facts = filings["facts"]["us-gaap"]
    close = facts["Assets"]["units"]["USD"][-1]
    annual = facts["Revenues"]["units"]["USD"][-1]
    for tag, value in [
        ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", 7285),
        ("RestrictedCashCurrent", 174), ("RestrictedCashNoncurrent", 818),
    ]:
        facts[tag] = {"units": {"USD": [{**close, "val": value}]}}
    tag = "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"
    facts[tag] = {"units": {"USD": [{**annual, "val": 321}]}}
    metrics = ["Cash and Cash Equivalents", "Pretax Income"]
    other = PeriodStatements(filings, "general").modeling.rows("annual", metrics, 1)[0]["cells"]
    assert all(cell["value"] is None for cell in other.values())
    filings["cik"] = 93410
    result = PeriodStatements(filings, "general").modeling.rows("annual", metrics, 1)[0]["cells"]
    assert result["Pretax Income"]["value"] == 321
    assert result["Cash and Cash Equivalents"]["value"] == 6293
    assert result["Cash and Cash Equivalents"]["status"] == "derived"
    assert len(result["Cash and Cash Equivalents"]["operands"]) == 3
    facts["RestrictedCashNoncurrent"]["units"]["USD"][0]["accn"] = "0000093410-26-000099"
    assert PeriodStatements(filings, "general").modeling.rows("annual", metrics, 1)[0]["cells"][
        "Cash and Cash Equivalents"
    ]["status"] == "missing"


def test_costco_modeling_supports_evidenced_sixteen_week_fourth_quarter():
    fiscal_start = "2025-09-01"
    rows = [
        ("2025-09-01", "2025-11-23", "2025-12-01", "Q1", 15),
        ("2025-11-24", "2026-02-15", "2026-03-01", "Q2", 20),
        ("2026-02-16", "2026-05-10", "2026-06-01", "Q3", 30),
        (fiscal_start, "2026-08-30", "2026-10-01", "FY", 100),
    ]
    revenue = []
    cash = []
    for index, (start, end, filed, fp, value) in enumerate(rows):
        context = {"start": start, "end": end, "filed": filed, "fp": fp,
                   "form": "10-K" if fp == "FY" else "10-Q", "accn": f"0000909832-26-00000{index}"}
        revenue.append({**context, "val": value})
        cash.append({**context, "start": fiscal_start, "val": sum(x[-1] for x in rows[:index+1]) if fp != "FY" else 100})
    filings = {"cik": 909832, "facts": {"us-gaap": {
        "Revenues": {"units": {"USD": revenue}},
        "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": cash}},
    }}}
    engine = PeriodStatements(filings, "general")
    unexpanded = engine.rows("ttm", ["Operating Cash Flow"], 1)[0]["cells"]["Operating Cash Flow"]
    assert unexpanded["value"] is None
    final = engine.modeling.rows("quarter", ["Operating Cash Flow"], 1)[0]
    assert final["start"] == "2026-05-11"
    assert final["cells"]["Operating Cash Flow"]["value"] == 35
    assert engine.modeling.rows("ttm", ["Operating Cash Flow"], 1)[0]["cells"]["Operating Cash Flow"]["value"] == 100

def test_rolling_ttm_after_fiscal_year_end(filings):
    facts = filings["facts"]["us-gaap"]
    base = {"end": "2025-12-27", "filed": "2026-01-29", "form": "10-Q",
            "fp": "Q1", "accn": "0000320193-26-000001"}
    for tag, amount in (("Revenues", 15), ("NetCashProvidedByUsedInOperatingActivities", 6), ("Assets", 141)):
        entry = {**base, "val": amount}
        if tag != "Assets":
            entry["start"] = "2025-09-28"
        facts[tag]["units"]["USD"].append(entry)
    latest = PeriodStatements(filings, "general").rows("ttm", METRICS, 20)[-1]
    assert latest["end"] == "2025-12-27"
    cells = latest["cells"]
    assert cells["Revenue"]["value"] == 100 + 15 - 10
    assert cells["Operating Cash Flow"]["value"] == 34 + 6 - 4
    assert cells["Total Assets"]["value"] == 141
    assert cells["Total Assets"]["accession"] == base["accn"]
