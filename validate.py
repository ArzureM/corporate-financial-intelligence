
from pathlib import Path

import pandas as pd

from src.benchmark_engine import BenchmarkEngine
from src.validation_engine import ValidationEngine


def main():
    Path("reports").mkdir(exist_ok=True)

    engine = BenchmarkEngine()
    results = engine.run_benchmark()

    summaries = []

    print("\nFINANCIAL DATA VALIDATION\n")

    for ticker, financials in results.items():

        recent = financials.tail(5)
        validator = ValidationEngine(recent)
        report = validator.generate_report()

        checks = report["Accounting Equation Valid"]

        passed = int(checks.sum())
        failed = int(checks.eq(False).sum())
        unknown = int(checks.isna().sum())

        missing = int(recent.isna().sum().sum())
        total = recent.size

        completeness = (
            (total - missing) / total * 100
        )

        summaries.append({
            "Ticker": ticker,
            "Periods": len(recent),
            "Completeness (%)": completeness,
            "Accounting Checks Passed": passed,
            "Accounting Checks Failed": failed,
            "Accounting Checks Unknown": unknown,
            "Missing Values": missing
        })

        print(f"\n{ticker}")
        print("-" * 40)

        print(
            f"Data completeness: {completeness:.2f}%"
        )

        print(f"Accounting checks passed: {passed}")
        print(f"Accounting checks failed: {failed}")
        print(f"Accounting checks unknown: {unknown}")

        missing_metrics = recent.isna().sum()
        missing_metrics = missing_metrics[
            missing_metrics > 0
        ]

        if not missing_metrics.empty:
            print("\nMissing metrics:")
            print(missing_metrics.to_string())

    if not summaries:
        print("No data available for validation.")
        return

    summary = pd.DataFrame(summaries)

    summary.to_csv(
        "reports/data_validation.csv",
        index=False
    )

    print("\nVALIDATION SUMMARY\n")
    print(summary.round(2).to_string(index=False))

    print("\nValidation report saved.")


if __name__ == "__main__":
    main()
