
from pathlib import Path

import pandas as pd

from src.benchmark_engine import BenchmarkEngine
from src.scenario_engine import ScenarioEngine


def main():

    Path("reports").mkdir(exist_ok=True)

    engine = BenchmarkEngine()
    results = engine.run_benchmark()

    all_scenarios = []

    print("\nFINANCIAL SCENARIO ANALYSIS")

    for ticker, financials in results.items():

        print(f"\n{ticker}")
        print("=" * 60)

        try:
            model = ScenarioEngine(financials)

            scenarios = model.generate_scenarios(
                horizon=3
            )

            scenarios["Ticker"] = ticker

            all_scenarios.append(scenarios)

            display = scenarios[[
                "Fiscal Year",
                "Scenario",
                "Revenue",
                "Net Income",
                "Free Cash Flow"
            ]].copy()

            columns = [
                "Revenue",
                "Net Income",
                "Free Cash Flow"
            ]

            display[columns] /= 1e9

            display = display.rename(columns={
                "Revenue": "Revenue ($B)",
                "Net Income": "Net Income ($B)",
                "Free Cash Flow": "FCF ($B)"
            })

            print(
                display.round(2).to_string(index=False)
            )

        except Exception as error:
            print(f"Scenario analysis failed: {error}")

    if not all_scenarios:
        print("No scenarios generated.")
        return

    combined = pd.concat(
        all_scenarios,
        ignore_index=True
    )

    combined.to_csv(
        "reports/scenario_analysis.csv",
        index=False
    )

    print(f"\nScenarios generated: {len(combined)}")
    print("Scenario analysis report saved.")


if __name__ == "__main__":
    main()
