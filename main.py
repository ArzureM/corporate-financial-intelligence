
import json
from pathlib import Path

from src.sec_client import SECClient
from src.financial_processor import FinancialProcessor
from src.ratio_engine import RatioEngine


def main():
    client = SECClient()

    print("Retrieving financial data...")
    data = client.get_company_facts("0000320193")

    print("Company:", data["entityName"])

    Path("data").mkdir(exist_ok=True)
    Path("reports").mkdir(exist_ok=True)

    with open(
        "data/apple_financials.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(data, file, indent=4)

    print("\nProcessing financial statements...")

    processor = FinancialProcessor(data)
    financials = processor.build_financial_table()

    # Calculate ratios before limiting reporting periods
    engine = RatioEngine(financials)
    ratios = engine.calculate_ratios()

    financials = financials.tail(5)
    ratios = ratios.reindex(financials.index)

    financials.to_csv("data/apple_financials.csv")
    ratios.to_csv("reports/apple_ratios.csv")

    print("\nFinancial Summary (USD Billions):\n")
    print((financials / 1e9).round(2).to_string())

    print("\nFinancial Ratio Analysis:\n")
    print(ratios.round(2).to_string())

    print("\nReports successfully generated.")


if __name__ == "__main__":
    main()
