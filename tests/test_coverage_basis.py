import csv
from io import StringIO

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from backend import data, workstation
from validate import coverage_summary


@pytest.mark.parametrize("symbol,missing,statement_missing", [
    ("MSFT", 17, 5), ("AMZN", 19, 5), ("AAPL", 0, 0),
])
def test_snapshot_coverage_denominators_and_units(symbol, missing, statement_missing):
    recent = data.get_company(symbol).tail(5)
    assert recent.shape == (5, 30)
    assert coverage_summary(recent) == (missing, pytest.approx(100 * (150 - missing) / 150))
    with TestClient(workstation.app) as client:
        result = client.get(f"/api/company/{symbol}/validation").json()
        basis = result["coverage_basis"]
        assert basis == {
            "fields_per_period": 13, "present": 65 - statement_missing, "total": 65,
            "includes_derived": True, "first_end": recent.index[0].date().isoformat(),
            "last_end": recent.index[-1].date().isoformat(),
        }
        assert result["completeness"] == pytest.approx(100 * (65 - statement_missing) / 65)
        rows = list(csv.DictReader(StringIO(client.get(f"/api/company/{symbol}/reports/income.csv?years=5").text)))
        assert len(rows) == 5
        assert [float(row["Revenue"]) for row in rows] == recent["Revenue"].tolist()
        assert all(row["Ticker"] == symbol for row in rows)


@pytest.mark.parametrize("query", ["quarter", "ttm", "annual&scope=modeling", "quarter&scope=modeling"])
def test_period_download_requires_rows(query):
    with TestClient(workstation.app) as client:
        url = f"/api/company/AAPL/period-statements?section=cash&period={query}"
        result = client.get(url)
        assert result.status_code == 200 and result.json()["rows"] == []
        download = client.get(url + "&format=csv")
        assert download.status_code == 404
        assert download.json()["detail"] == result.json()["notice"]
        assert "content-disposition" not in download.headers


def test_cli_skips_empty_frames_and_counts_zero():
    assert coverage_summary(pd.DataFrame()) == (0, None)
    assert coverage_summary(pd.DataFrame({"Revenue": [0, None], "Ticker": ["X", "X"]})) == (1, 75)
