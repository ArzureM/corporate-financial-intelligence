
import pandas as pd


class InsightsEngine:

    def __init__(self, financials):
        self.df = financials.sort_index()
        self.latest = self.df.iloc[-1]
        self.previous = (
            self.df.iloc[-2]
            if len(self.df) > 1 else None
        )

    def analyze_growth(self):
        growth = self.latest["Revenue Growth (%)"]

        if pd.isna(growth):
            return "Insufficient revenue growth data."

        if growth >= 15:
            assessment = "Strong revenue growth"
        elif growth >= 5:
            assessment = "Moderate revenue growth"
        elif growth >= 0:
            assessment = "Slow revenue growth"
        else:
            assessment = "Revenue contraction"

        return f"{assessment}: {growth:.2f}% YoY."

    def analyze_profitability(self):
        margin = self.latest["Net Profit Margin (%)"]

        if pd.isna(margin):
            return "Insufficient profitability data."

        insight = f"Net profit margin is {margin:.2f}%."

        if self.previous is not None:
            previous_margin = self.previous[
                "Net Profit Margin (%)"
            ]

            change = margin - previous_margin

            if pd.notna(change):
                direction = (
                    "increased" if change > 0
                    else "decreased" if change < 0
                    else "remained unchanged"
                )

                insight += (
                    f" Margin {direction} by "
                    f"{abs(change):.2f} percentage points."
                )

        return insight

    def analyze_liquidity(self):
        ratio = self.latest["Current Ratio"]

        if pd.isna(ratio):
            return "Insufficient liquidity data."

        if ratio >= 1.5:
            assessment = "Substantial current asset coverage"
        elif ratio >= 1:
            assessment = "Current assets cover current liabilities"
        else:
            assessment = "Current liabilities exceed current assets"

        return f"{assessment}. Current ratio: {ratio:.2f}x."

    def analyze_leverage(self):
        ratio = self.latest["Liabilities to Equity"]

        if self.latest["Shareholder Equity"] <= 0:
            return "Nonpositive equity limits ratio interpretation."

        if pd.isna(ratio):
            return "Insufficient leverage data."

        insight = f"Liabilities-to-equity ratio: {ratio:.2f}x."

        if self.previous is not None:
            previous_ratio = self.previous[
                "Liabilities to Equity"
            ]

            if pd.notna(previous_ratio):
                change = ratio - previous_ratio

                if change < 0:
                    insight += " Financial leverage has declined."
                elif change > 0:
                    insight += " Financial leverage has increased."
                else:
                    insight += " Financial leverage is unchanged."

        return insight

    def analyze_cash_flow(self):
        fcf = self.latest["Free Cash Flow"]
        margin = self.latest["Free Cash Flow Margin (%)"]

        if pd.isna(fcf) or pd.isna(margin):
            return "Insufficient free cash flow data."

        insight = (
            f"Free cash flow: ${fcf / 1e9:.2f}B. "
            f"Free cash flow margin: {margin:.2f}%."
        )

        if fcf < 0:
            insight += " Capital spending exceeds operating cash flow."

        return insight

    def analyze_efficiency(self):
        roa = self.latest["Return on Assets (%)"]
        turnover = self.latest["Asset Turnover"]

        if pd.isna(roa) or pd.isna(turnover):
            return "Insufficient asset efficiency data."

        return (
            f"Return on assets: {roa:.2f}%. "
            f"Each dollar of average assets generated "
            f"${turnover:.2f} in annual revenue."
        )

    def generate_insights(self):
        return {
            "Revenue Growth": self.analyze_growth(),
            "Profitability": self.analyze_profitability(),
            "Liquidity": self.analyze_liquidity(),
            "Financial Leverage": self.analyze_leverage(),
            "Cash Flow": self.analyze_cash_flow(),
            "Asset Efficiency": self.analyze_efficiency()
        }
