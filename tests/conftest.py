import pytest

from backend.company_directory import ROOT, CompanyDirectory, directory, read_json
from src.sec_client import SECClient


@pytest.fixture(autouse=True)
def isolated_directory_and_disk(monkeypatch, tmp_path):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.setenv("CFI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(CompanyDirectory, "start_refresh", CompanyDirectory.refresh)
    monkeypatch.setattr(directory, "entries", {})
    monkeypatch.setattr(directory, "expires", 0.0)
    monkeypatch.setattr(SECClient, "get_company_directory",
                        lambda self: read_json(ROOT / "data" / "sec-tickers.json"))
