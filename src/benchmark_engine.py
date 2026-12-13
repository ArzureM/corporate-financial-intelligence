
import time
import pandas as pd

from src.sec_client import SECClient
from src.issuer import DEMO_CIKS, canonical_cik, verify_facts
from src.financial_processor import FinancialProcessor, UnsupportedFinancials
from src.ratio_engine import RatioEngine


class BenchmarkEngine:

    COMPANIES = DEMO_CIKS

    def __init__(self):
        self.client = SECClient()
        self.results = {}

    def analyze_company(self, ticker, cik):

        payload = self.client.get_company_facts(cik)
        return self.process_company(ticker, payload, expected_cik=cik)

    @staticmethod
    def process_company(ticker, data, *, expected_cik=None):
        # Standalone uses of a curated symbol have a pinned issuer. API callers
        # pass the issuer resolved from the current directory or succession map.
        expected = expected_cik if expected_cik is not None else DEMO_CIKS.get(ticker.upper())
        if expected is not None:
            verify_facts(data, expected)
        processor = FinancialProcessor(data)
        financials = processor.build_financial_table()

        if financials.empty:
            raise UnsupportedFinancials("No eligible annual US GAAP statements in USD were found.")

        ratios = RatioEngine(financials).calculate_ratios()

        if processor.profile != "general":
            suppressed = ["Current Ratio", "Asset Turnover", "Liabilities to Equity",
                          "Operating Cash Flow Margin (%)", "Cash Conversion Ratio",
                          "Free Cash Flow Margin (%)", "Capital Expenditure Ratio (%)"]
            if processor.profile in ("bank", "insurance"):
                suppressed += ["Gross Margin (%)", "Operating Margin (%)"]
            for metric in suppressed:
                ratios[metric] = float("nan")
            financials["Free Cash Flow"] = float("nan")
            for period in financials.attrs["provenance"].values():
                period.pop("Free Cash Flow", None)
        combined = financials.join(ratios)
        combined.attrs = financials.attrs.copy()
        combined.attrs["cik"] = canonical_cik(data["cik"])

        combined["Company"] = data["entityName"]
        combined["Ticker"] = ticker

        return combined

    def run_benchmark(self):

        for ticker, cik in self.COMPANIES.items():

            print(f"Analyzing {ticker}...")

            try:
                self.results[ticker] = (
                    self.analyze_company(ticker, cik)
                )

                print(f"{ticker}: Successful")

            except Exception as error:
                print(f"{ticker}: Failed - {error}")

            time.sleep(0.5)

        return self.results

    def latest_comparison(self):

        rows = []

        for ticker, data in self.results.items():

            latest = data.iloc[-1].copy()
            latest["Fiscal Period End"] = data.index[-1]

            rows.append(latest)

        if not rows:
            return pd.DataFrame()

        return pd.DataFrame(rows).set_index("Ticker")
