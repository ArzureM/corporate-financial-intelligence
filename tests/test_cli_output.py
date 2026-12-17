import runpy

import pytest

from backend.company_directory import ROOT
from src.benchmark_engine import BenchmarkEngine
from src.cli_output import output_path
from src.sec_client import SECClient


OUTPUTS = {
    "main": {"data/apple_financials.json", "data/apple_financials.csv", "reports/apple_ratios.csv"},
    "benchmark": {"reports/company_benchmark.csv"},
    "analyze": {"reports/financial_insights.md"},
    "forecast": {"reports/revenue_forecasts.csv", "reports/model_backtesting.csv"},
    "scenario": {"reports/scenario_analysis.csv"},
    "validate": {"reports/data_validation.csv"},
    "inspect_tags": set(),
}


def company_facts(cik):
    flows = {"Revenues": 100, "NetIncomeLoss": 20, "OperatingIncomeLoss": 25,
             "GrossProfit": 45, "NetCashProvidedByUsedInOperatingActivities": 35,
             "PaymentsToAcquirePropertyPlantAndEquipment": 10}
    stocks = {"Assets": 150, "Liabilities": 60, "StockholdersEquity": 90}
    facts = {}
    for tag, amount in (flows | stocks).items():
        observations = []
        for year in range(2016, 2025):
            item = {"end": f"{year}-12-31", "filed": f"{year+1}-02-01", "form": "10-K",
                    "val": amount * (year - 2000) * 1_000_000}
            if tag in flows:
                item["start"] = f"{year}-01-01"
            observations.append(item)
        facts[tag] = {"units": {"USD": observations}}
    return {"cik": cik, "entityName": "Synthetic issuer", "facts": {"us-gaap": facts}}


@pytest.fixture
def checkout(tmp_path):
    reference_files = set().union(*OUTPUTS.values(), {"research/filing_reference.csv", "tests/fixture.csv",
                                                     "docs/evidence/reference.csv", "src/financial_processor.py"})
    for relative in reference_files:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"retained reference\n")
    return tmp_path, reference_files


@pytest.mark.parametrize("command", OUTPUTS)
def test_cli_output_isolation(command, checkout, monkeypatch, capsys):
    root, reference_files = checkout
    monkeypatch.chdir(root)
    monkeypatch.delenv("CFI_OUTPUT_DIR", raising=False)
    monkeypatch.setattr(SECClient, "get_company_facts", lambda self, cik: company_facts(cik))
    monkeypatch.setattr(BenchmarkEngine, "COMPANIES", {"AAPL": "0000320193"})
    runpy.run_path(str(ROOT / f"{command}.py"), run_name="__main__")

    output = root / "generated"
    files = {path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()}
    assert files == OUTPUTS[command]
    assert all((output / name).stat().st_size > 0 for name in files)
    assert all((root / name).read_bytes() == b"retained reference\n" for name in reference_files)
    if command == "inspect_tags":
        assert "PaymentsToAcquirePropertyPlantAndEquipment" in capsys.readouterr().out


def test_cli_output_rejects_historical_targets(checkout, monkeypatch):
    root, reference_files = checkout
    monkeypatch.setenv("CFI_OUTPUT_DIR", str(root))
    for name in reference_files - {"src/financial_processor.py"}:
        with pytest.raises(ValueError, match="reference files"):
            output_path(name)
    assert all((root / name).read_bytes() == b"retained reference\n" for name in reference_files)

    monkeypatch.setenv("CFI_OUTPUT_DIR", str(root / "custom"))
    path = output_path("reports/report.csv")
    assert path == root / "custom" / "reports" / "report.csv"
    with pytest.raises(ValueError, match="inside CFI_OUTPUT_DIR"):
        output_path("../reports/company_benchmark.csv")
