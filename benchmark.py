
from pathlib import Path
from src.benchmark_engine import BenchmarkEngine


def main():

    Path("reports").mkdir(exist_ok=True)

    engine = BenchmarkEngine()

    print("CORPORATE FINANCIAL INTELLIGENCE ENGINE")
    print("Multi-Company Benchmarking\n")

    engine.run_benchmark()

    comparison = engine.latest_comparison()

    if comparison.empty:
        print("No benchmark data available.")
        return

    comparison.to_csv(
        "reports/company_benchmark.csv"
    )

    metrics = [
        "Fiscal Period End",
        "Revenue",
        "Net Income",
        "Revenue Growth (%)",
        "Gross Margin (%)",
        "Operating Margin (%)",
        "Net Profit Margin (%)",
        "Return on Assets (%)",
        "Return on Equity (%)",
        "Liabilities to Equity"
    ]

    display = comparison[metrics].copy()

    display["Revenue"] /= 1e9
    display["Net Income"] /= 1e9

    display = display.rename(columns={
        "Revenue": "Revenue ($B)",
        "Net Income": "Net Income ($B)"
    })

    print("\nCOMPANY COMPARISON\n")
    numeric_columns = display.select_dtypes(
        include="number"
    ).columns

    display[numeric_columns] = display[numeric_columns].round(2)
    print(display.to_string())

    print("\nBenchmark report successfully generated.")


if __name__ == "__main__":
    main()
