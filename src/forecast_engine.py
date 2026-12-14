
import numpy as np
import pandas as pd

from src.financial_processor import FinancialProcessor


class ForecastEngine:

    MODELS = [
        "Linear Regression",
        "CAGR",
        "Average Growth",
        "Naive"
    ]

    def __init__(self, financials):
        self.df = financials.copy()

        # Standardize reporting dates

        self.df.index = pd.to_datetime(
            self.df.index,
            errors="raise"
        )

        self.df = self.df.sort_index()

        if self.df.empty or pd.isna(self.df["Revenue"].iloc[-1]):
            raise ValueError("Latest annual revenue is unavailable.")
        revenue = (
            self.df["Revenue"]
            .dropna()
            .tail(10)
        )

        if len(revenue) < 5:
            raise ValueError(
                "At least five annual observations required."
            )

        day_gaps = np.diff(revenue.index.values).astype("timedelta64[D]").astype(int)
        year_gaps = np.diff(revenue.index.year)
        breaks = np.flatnonzero((day_gaps < 350) | (day_gaps > 380) | (year_gaps != 1))
        if breaks.size:
            revenue = revenue.iloc[breaks[-1] + 1:]
            if len(revenue) < 5:
                raise ValueError("Nonconsecutive fiscal years leave fewer than five recent observations.")

        self.dates = revenue.index
        self.observations = [
            {**record, "end": pd.Timestamp(record["end"])}
            for record in self.df.attrs.get("revenue_observations", [])
        ]
        self.years = revenue.index.year.to_numpy()
        self.revenue = revenue.to_numpy(dtype=float)

        if not np.all(np.isfinite(self.revenue) & (self.revenue > 0)):
            raise ValueError(
                "Revenue must be positive."
            )

    @staticmethod
    def predict(values, model, horizon=1):

        values = np.asarray(values, dtype=float)

        if model == "Naive":
            return np.repeat(values[-1], horizon)
        if model == "Linear Regression":

            x = np.arange(len(values))
            slope, intercept = np.polyfit(x, values, 1)

            future = np.arange(
                len(values),
                len(values) + horizon
            )

            return slope * future + intercept

        if model == "CAGR":

            growth = (
                values[-1] / values[0]
            ) ** (1 / (len(values) - 1)) - 1

        elif model == "Average Growth":

            growth = np.mean(
                values[1:] / values[:-1] - 1
            )

        else:
            raise ValueError("Unknown forecasting model.")

        return np.array([
            values[-1] * (1 + growth) ** year
            for year in range(1, horizon + 1)
        ])

    def evaluation_details(self):
        records = []
        holdout = len(self.revenue) >= 6
        first_filed = {}
        for observation in self.observations:
            end, filed = observation["end"], observation["filed"]
            first_filed[end] = min(filed, first_filed.get(end, filed))
        for i in range(3, len(self.revenue)):
            training, actual = self.revenue[:i], self.revenue[i]
            origin = first_filed.get(self.dates[i - 1])
            if first_filed:
                outcome_date = first_filed.get(self.dates[i])
                if not origin or not outcome_date or outcome_date <= origin:
                    continue
                available = FinancialProcessor.select(self.observations, origin)
                outcome = FinancialProcessor.select(self.observations, outcome_date)
                if self.dates[i] not in outcome or any(end not in available for end in self.dates[:i]):
                    continue
                training = np.array([available[end]["value"] for end in self.dates[:i]])
                actual = outcome[self.dates[i]]["value"]
                if np.any(training <= 0) or actual <= 0:
                    continue
            for model in self.MODELS:
                records.append({
                    "Model": model, "Fiscal Year": self.years[i], "Actual": actual,
                    "Predicted": max(0, self.predict(training, model)[0]),
                    "Sample": "Holdout" if holdout and i == len(self.revenue) - 1 else "Selection",
                    "Training Filed Through": origin,
                })
        details = pd.DataFrame(records, columns=[
            "Model", "Fiscal Year", "Actual", "Predicted", "Sample", "Training Filed Through"
        ])
        details["Absolute Error"] = (details["Predicted"] - details["Actual"]).abs()
        return details

    def backtest(self, sample="Selection", *, details=None):
        if details is None:
            details = self.evaluation_details()
        records = []
        for model, rows in details.loc[details["Sample"].eq(sample)].groupby("Model"):
            errors = rows["Predicted"] - rows["Actual"]
            records.append({
                "Model": model,
                "MAPE (%)": (errors.abs() / rows["Actual"]).mean() * 100,
                "MAE": errors.abs().mean(), "RMSE": np.sqrt((errors ** 2).mean()),
                "Test Observations": len(rows),
            })
        return pd.DataFrame(records, columns=[
            "Model", "MAPE (%)", "MAE", "RMSE", "Test Observations"
        ]).sort_values("MAPE (%)", kind="stable").reset_index(drop=True)

    def forecast(self, horizon=3, model=None, *, details=None):
        scores = self.backtest(details=details)
        best_model = model or ("Naive" if scores.empty else scores.iloc[0]["Model"])
        predictions = np.maximum(self.predict(self.revenue, best_model, horizon), 0)
        years = np.arange(
            self.years[-1] + 1,
            self.years[-1] + horizon + 1
        )

        forecast = pd.DataFrame({
            "Fiscal Year": years,
            "Forecast Revenue": predictions,
            "Model": best_model
        })

        return forecast, scores
