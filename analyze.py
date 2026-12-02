
from pathlib import Path

from src.benchmark_engine import BenchmarkEngine
from src.insights_engine import InsightsEngine


def main():

    Path("reports").mkdir(exist_ok=True)

    engine = BenchmarkEngine()
    results = engine.run_benchmark()

    report = [
        "# Corporate Financial Intelligence Report",
        "",
        "Source: SEC EDGAR Company Facts",
        "",
        "Analysis: Latest available annual reporting periods",
        "",
        "Note: Companies have different fiscal year-end dates.",
        "Growth and liquidity thresholds are illustrative.",
        "Results require verification against annual filings.",
        ""
    ]

    for ticker, financials in results.items():

        company = financials.iloc[-1]["Company"]
        period = financials.index[-1].date()

        insights = InsightsEngine(
            financials
        ).generate_insights()

        report.append(f"## {company} ({ticker})")
        report.append(f"Fiscal period ending: {period}")
        report.append("")

        print(f"\n{company} ({ticker})")
        print(f"Fiscal period ending: {period}")
        print("=" * 60)

        for category, insight in insights.items():

            print(f"{category}: {insight}")

            report.append(
                f"**{category}:** {insight}"
            )

            report.append("")

        report.append("---")
        report.append("")

    output = Path("reports/financial_insights.md")

    output.write_text(
        "\n".join(report),
        encoding="utf-8"
    )

    print("\nFinancial insights report generated.")
    print(f"Saved to: {output}")


if __name__ == "__main__":
    main()
