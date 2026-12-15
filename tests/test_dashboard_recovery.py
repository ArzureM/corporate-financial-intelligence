from pathlib import Path
from streamlit.testing.v1 import AppTest

from backend.data import get_company
from src.benchmark_engine import BenchmarkEngine


def test_dashboard_recovers_and_reuses_populated_data(monkeypatch):
    calls = []
    frames = {ticker: get_company(ticker) for ticker in ("AAPL", "MSFT")}

    def fetch(engine):
        calls.append(1)
        return frames if len(calls) > 1 else {}

    monkeypatch.setattr(BenchmarkEngine, "run_benchmark", fetch)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py"), default_timeout=45)
    app.run()
    assert app.error and not app.exception
    app.button(key="refresh_data").click().run()
    assert not app.error and not app.exception
    app.sidebar.selectbox[0].select("MSFT").run()
    assert not app.exception and "MSFT" in app.header[0].value
    assert len(calls) == 2
