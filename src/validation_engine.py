
import pandas as pd


class ValidationEngine:

    def __init__(self, financials):
        self.df = financials

    def check_missing_values(self):
        return self.df.isna().sum()

    def check_accounting_equation(self):
        df = pd.DataFrame(self.df, copy=False)

        empty = pd.Series(index=df.index, dtype=float)
        consolidated = df.get("Consolidated Equity", empty)
        parent = df["Shareholder Equity"].where(df.get("Noncontrolling Interest", empty).fillna(0).eq(0))
        equity = consolidated.fillna(parent)
        redeemable = df.get("Redeemable Noncontrolling Interest", empty)
        difference = (df["Total Assets"] - df["Total Liabilities"] - equity - redeemable.fillna(0)).abs()

        tolerance = df["Total Assets"].abs() * 0.001

        valid = difference.le(tolerance).astype("boolean")

        valid = valid.mask(
            difference.isna() | tolerance.isna()
        )

        provenance = self.df.attrs.get("provenance", {})
        def reported_inputs(end):
            facts = provenance.get(pd.Timestamp(end).date().isoformat(), {})
            if any(facts.get(name, {}).get("status") == "conflict" for name in
                   ("Consolidated Equity", "Noncontrolling Interest", "Redeemable Noncontrolling Interest")):
                return False
            equity_metric = "Consolidated Equity" if pd.notna(consolidated.loc[end]) else "Shareholder Equity"
            metrics = ["Total Assets", "Total Liabilities", equity_metric]
            if pd.notna(redeemable.loc[end]):
                metrics.append("Redeemable Noncontrolling Interest")
            return all(facts.get(metric, {}).get("derived") is False for metric in metrics)

        reported = pd.Series([reported_inputs(end) for end in df.index], index=df.index, dtype=bool)
        return valid.where(reported)

    def generate_report(self):
        return {
            "Reporting Periods": len(self.df),
            "Missing Values": self.check_missing_values(),
            "Accounting Equation Valid":
                self.check_accounting_equation()
        }
