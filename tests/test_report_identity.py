from fastapi.testclient import TestClient

from backend import workstation


def test_overview_and_benchmark_group_by_cik():
    with TestClient(workstation.app) as client:
        first = client.get("/api/company/GOOG/overview").json()
        second = client.get("/api/company/GOOGL/overview").json()
        assert first["CIK"] == second["CIK"] == "0001652044"
        assert first["Issuer Listings"] == second["Issuer Listings"]
        assert {"GOOG", "GOOGL"} <= set(first["Issuer Listings"].split(","))
        assert "MSFT" not in first["Issuer Listings"].split(",")
        assert first["Ticker"] == "GOOG" and second["Ticker"] == "GOOGL"
        rows = client.get("/api/benchmark?tickers=GOOG,GOOGL,MSFT&years=1").json()
        assert [(row["Ticker"], row["CIK"]) for row in rows] == [
            ("GOOG", "0001652044"), ("MSFT", "0000789019"),
        ]
