
import numpy as np
import pandas as pd


class RatioEngine:

    def __init__(self, financials):
        self.df = financials.copy().sort_index()

    @staticmethod
    def safe_divide(numerator, denominator):
        return numerator / denominator.replace(0, np.nan)

    @staticmethod
    def growth(values, consecutive):
        prior = values.shift(1)
        return ((values - prior) / prior.where(prior > 0) * 100).where(consecutive)

    def calculate_ratios(self):
        df = self.df
        dates = pd.Series(pd.to_datetime(df.index), index=df.index)
        consecutive = dates.diff().dt.days.between(350, 380)
        ratios = pd.DataFrame(index=df.index)

        # Growth metrics
        ratios["Revenue Growth (%)"] = (
            self.growth(df["Revenue"], consecutive)
        )

        ratios["Net Income Growth (%)"] = (
            self.growth(df["Net Income"], consecutive)
        )

        # Profitability metrics
        ratios["Gross Margin (%)"] = self.safe_divide(
            df["Gross Profit"], df["Revenue"]
        ) * 100

        ratios["Operating Margin (%)"] = self.safe_divide(
            df["Operating Income"], df["Revenue"]
        ) * 100

        ratios["Net Profit Margin (%)"] = self.safe_divide(
            df["Net Income"], df["Revenue"]
        ) * 100

        # Average balance sheet values
        average_assets = (
            df["Total Assets"] +
            df["Total Assets"].shift(1)
        ) / 2

        average_equity = (
            df["Shareholder Equity"] +
            df["Shareholder Equity"].shift(1)
        ) / 2

        # Efficiency metrics
        ratios["Return on Assets (%)"] = self.safe_divide(
            df["Net Income"], average_assets.where(consecutive & (average_assets > 0))
        ) * 100

        ratios["Return on Equity (%)"] = self.safe_divide(
            df["Net Income"], average_equity.where(consecutive & (df["Shareholder Equity"] > 0) & (df["Shareholder Equity"].shift(1) > 0))
        ) * 100

        ratios["Asset Turnover"] = self.safe_divide(
            df["Revenue"], average_assets.where(consecutive & (average_assets > 0))
        )

        # Financial leverage
        ratios["Liabilities to Assets (%)"] = self.safe_divide(
            df["Total Liabilities"], df["Total Assets"]
        ) * 100

        ratios["Liabilities to Equity"] = self.safe_divide(
            df["Total Liabilities"], df["Shareholder Equity"].where(df["Shareholder Equity"] > 0)
        )

        # Cash flow quality
        ratios["Operating Cash Flow Margin (%)"] = (
            self.safe_divide(
                df["Operating Cash Flow"], df["Revenue"]
            ) * 100
        )

        ratios["Cash Conversion Ratio"] = self.safe_divide(
            df["Operating Cash Flow"], df["Net Income"].where(df["Net Income"] > 0)
        )

        # Liquidity
        ratios["Current Ratio"] = self.safe_divide(
            df["Current Assets"],
            df["Current Liabilities"]
        )

        # Cash flow performance
        ratios["Free Cash Flow Margin (%)"] = (
            self.safe_divide(
                df["Free Cash Flow"],
                df["Revenue"]
            ) * 100
        )

        ratios["Capital Expenditure Ratio (%)"] = (
            self.safe_divide(
                df["Capital Expenditures"],
                df["Revenue"]
            ) * 100
        )

        return ratios
