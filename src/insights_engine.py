
import pandas as pd


def precise(value):
    if 0 < abs(value) < .01:
        return format(value, ".3g")
    return format(value, ".2f")


def dollars(value):
    magnitude = abs(value)
    divisor, suffix = next(((size, suffix) for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"))
                            if magnitude >= size), (1, ""))
    return ("−" if value < 0 else "") + "$" + precise(magnitude / divisor) + suffix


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

        return f"{assessment}: {precise(growth)}% YoY."

    def analyze_profitability(self):
        margin = self.latest["Net Profit Margin (%)"]

        if pd.isna(margin):
            return "Insufficient profitability data."

        insight = f"Net profit margin is {precise(margin)}%."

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
                    f"{precise(abs(change))} percentage points."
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

        return f"{assessment}. Current ratio: {precise(ratio)}x."

    def analyze_leverage(self):
        ratio = self.latest["Liabilities to Equity"]

        if self.latest["Shareholder Equity"] <= 0:
            return "Nonpositive equity limits ratio interpretation."

        if pd.isna(ratio):
            return "Insufficient leverage data."

        insight = f"Liabilities-to-equity ratio: {precise(ratio)}x."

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
            f"Free cash flow: {dollars(fcf)}. "
            f"Free cash flow margin: {precise(margin)}%."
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
            f"Return on assets: {precise(roa)}%. "
            f"Each dollar of average assets generated "
            f"{dollars(turnover)} in annual revenue."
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
