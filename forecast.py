
from pathlib import Path

import pandas as pd

from src.benchmark_engine import BenchmarkEngine
from src.forecast_engine import ForecastEngine


def main():

    Path("reports").mkdir(exist_ok=True)

    engine = BenchmarkEngine()
    results = engine.run_benchmark()

    all_forecasts = []
    all_scores = []

    print("\nFINANCIAL FORECASTING ENGINE")

    for ticker, financials in results.items():

        print(f"\n{ticker}")
        print("=" * 60)

        try:
            model = ForecastEngine(financials)

            forecast, scores = model.forecast(
                horizon=3
            )

            forecast["Ticker"] = ticker
            scores["Ticker"] = ticker

            all_forecasts.append(forecast)
            all_scores.append(scores)

            print("\nModel Backtesting Results:")
            print(
                scores.round(2).to_string(index=False)
            )

            display = forecast.copy()

            display["Forecast Revenue ($B)"] = (
                display.pop("Forecast Revenue") / 1e9
            )

            print("\nThree-Year Revenue Forecast:")
            print(
                display.round(2).to_string(index=False)
            )

        except Exception as error:
            print(f"Forecast failed: {error}")

    if not all_forecasts:
        print("No forecasts generated.")
        return

    pd.concat(
        all_forecasts,
        ignore_index=True
    ).to_csv(
        "reports/revenue_forecasts.csv",
        index=False
    )

    pd.concat(
        all_scores,
        ignore_index=True
    ).to_csv(
        "reports/model_backtesting.csv",
        index=False
    )

    print("\nForecast reports successfully generated.")


if __name__ == "__main__":
    main()
