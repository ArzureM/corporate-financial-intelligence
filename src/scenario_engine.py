
import pandas as pd

from src.forecast_engine import ForecastEngine


class ScenarioEngine:

    SCENARIOS = {
        "Pessimistic": {
            "growth_adjustment": -0.03,
            "profit_adjustment": -0.02,
            "fcf_adjustment": -0.03
        },
        "Base Case": {
            "growth_adjustment": 0.00,
            "profit_adjustment": 0.00,
            "fcf_adjustment": 0.00
        },
        "Optimistic": {
            "growth_adjustment": 0.03,
            "profit_adjustment": 0.02,
            "fcf_adjustment": 0.03
        }
    }

    def __init__(self, financials):
        self.df = financials.copy()

        self.df.index = pd.to_datetime(self.df.index)
        self.df = self.df.sort_index()

        self.latest = self.df.iloc[-1]

    def custom(self, horizon, growth, profit_margin, fcf_margin):
        revenue = self.latest["Revenue"]
        if pd.isna(revenue) or revenue <= 0:
            raise ValueError("Latest annual revenue must be positive.")
        rows = []
        for step in range(1, horizon + 1):
            revenue *= 1 + growth
            rows.append({
                "Fiscal Year": self.df.index[-1].year + step, "Scenario": "Custom",
                "Revenue": revenue, "Net Income": revenue * profit_margin,
                "Free Cash Flow": revenue * fcf_margin,
                "Revenue Growth (%)": growth * 100,
                "Net Profit Margin (%)": profit_margin * 100,
                "Free Cash Flow Margin (%)": fcf_margin * 100,
            })
        return pd.DataFrame(rows)

    def generate_scenarios(self, horizon=3):

        forecast, _ = ForecastEngine(self.df).forecast(
            horizon=horizon
        )

        latest_revenue = self.latest["Revenue"]

        profit_margin = (
            self.df["Net Profit Margin (%)"]
            .tail(3).mean() / 100
        )

        fcf_margin = (
            self.df["Free Cash Flow Margin (%)"]
            .tail(3).mean() / 100
        )

        records = []

        for scenario, assumptions in self.SCENARIOS.items():

            previous_base = latest_revenue
            previous_scenario = latest_revenue

            for _, row in forecast.iterrows():

                base_revenue = row["Forecast Revenue"]

                base_growth = (
                    base_revenue / previous_base - 1 if previous_base > 0 else 0
                )

                adjusted_growth = (
                    base_growth
                    + assumptions["growth_adjustment"]
                )

                projected_revenue = max(
                    previous_scenario
                    * (1 + adjusted_growth),
                    0
                )

                adjusted_profit_margin = (
                    profit_margin
                    + assumptions["profit_adjustment"]
                )

                adjusted_fcf_margin = (
                    fcf_margin
                    + assumptions["fcf_adjustment"]
                )

                projected_income = (
                    projected_revenue
                    * adjusted_profit_margin
                )

                projected_fcf = (
                    projected_revenue
                    * adjusted_fcf_margin
                )

                records.append({
                    "Fiscal Year": row["Fiscal Year"],
                    "Scenario": scenario,
                    "Revenue": projected_revenue,
                    "Net Income": projected_income,
                    "Free Cash Flow": projected_fcf,
                    "Revenue Growth (%)":
                        adjusted_growth * 100,
                    "Net Profit Margin (%)":
                        adjusted_profit_margin * 100,
                    "Free Cash Flow Margin (%)":
                        adjusted_fcf_margin * 100,
                    "Forecast Model": row["Model"]
                })

                previous_base = base_revenue
                previous_scenario = projected_revenue

        return pd.DataFrame(records)
