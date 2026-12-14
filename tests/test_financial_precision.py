import csv
from io import StringIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import workstation
from src.insights_engine import dollars


@pytest.mark.parametrize(("value", "expected"), [
    (0, "$0.00"), (.000003, "$3e-06"), (.01, "$0.01"), (1, "$1.00"), (1200, "$1.20K"),
    (-1e6, "−$1.00M"), (1e6, "$1.00M"), (1e9, "$1.00B"), (1e12, "$1.00T"),
])
def test_commentary_amounts(value, expected):
    assert dollars(value) == expected


def test_round_trip_financial_precision():
    values = [1e-18, -7.1811325191916815, 0, None, float("inf")]
    assert [row["amount"] for row in workstation.records(pd.DataFrame({"amount": values}))] == values[:4] + [None]


def test_annual_csv_and_json_numeric_parity():
    with TestClient(workstation.app) as client:
        for ticker in ("AAPL", "MSFT", "GOOGL", "META", "AMZN"):
            for section in ("income", "balance", "cash"):
                path = f"/api/company/{ticker}/"
                response = client.get(path + "financials", params={"section": section})
                assert response.status_code == 200
                report = client.get(path + f"reports/{section}.csv", headers={
                    "X-CFIE-Revision": response.headers["X-CFIE-Revision"]})
                assert report.status_code == 200
                exported = list(csv.DictReader(StringIO(report.text)))
                for row, data in zip(exported, response.json(), strict=True):
                    for key, value in data.items():
                        if isinstance(value, (float, int)):
                            assert float(row[key]) == value
                        else:
                            assert row[key] == (value or "")
