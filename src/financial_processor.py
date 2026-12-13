
from collections import defaultdict
from datetime import date
from math import isfinite

import pandas as pd


class UnsupportedFinancials(ValueError):
    """The issuer cannot be represented by the current annual USD engine."""


def observation_order(row):
    """Canonical order for evidence with equivalent accounting priority."""
    return (row["filed"], not row["accession"], row["accession"] or "", row["tag"], row["form"],
            row.get("start") or "", row.get("fp") or "", str(row.get("end")), row["value"], repr(row["value"]))


def select_observation(records):
    """Resolve one metric and period. An accession identifies evidence, never a higher value priority."""
    if not records:
        return None
    if len(records) == 1:
        return records[0]

    def rank(row):
        return row["filed"], -row["priority"], row["form"].endswith("/A")

    best = max(map(rank, records))
    candidates = [row for row in records if rank(row) == best]
    contexts = {(r["start"], r["tag"], r.get("unit", "USD"), r["value"]) for r in candidates}
    if len(contexts) != 1:
        return {"status": "conflict", "value": None, "filed": best[0],
                "unit": candidates[0].get("unit", "USD"),
                "reason": "Conflicting equally ranked filing observations.",
                "accessions": sorted({r["accession"] for r in candidates if r["accession"]})}
    return min(candidates, key=observation_order)


class FinancialProcessor:

    METRICS = {
        "Revenue": [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax"
        ],
        "Net Income": ["NetIncomeLoss"],
        "Gross Profit": ["GrossProfit"],
        "Operating Income": ["OperatingIncomeLoss"],
        "Total Assets": ["Assets"],
        "Total Liabilities": ["Liabilities"],
        "Shareholder Equity": ["StockholdersEquity"],
        "Operating Cash Flow": [
            "NetCashProvidedByUsedInOperatingActivities"
        ],
        "Cost of Revenue": [
            "CostOfRevenue",
            "CostOfGoodsAndServicesSold",
            "CostOfGoodsSold"
        ],
        "Current Assets": ["AssetsCurrent"],
        "Current Liabilities": ["LiabilitiesCurrent"],
        "Capital Expenditures": [
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PaymentsToAcquireProductiveAssets",
        ]
    }

    ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
    INDUSTRY_METRICS = {
        "bank": {"Net Interest Income": ["InterestIncomeExpenseNet"], "Deposits": ["Deposits"]},
        "insurance": {"Net Premiums Earned": ["PremiumsEarnedNet"]},
        "real estate": {"Operating Lease Income": ["OperatingLeaseLeaseIncome"]},
    }

    BALANCE_CONTEXT = {
        "Consolidated Equity": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
        "Noncontrolling Interest": ["MinorityInterest"],
        "Redeemable Noncontrolling Interest": ["RedeemableNoncontrollingInterestEquityCarryingAmount"],
    }
    STOCKS = {"Total Assets", "Total Liabilities", "Shareholder Equity",
              "Current Assets", "Current Liabilities", "Deposits", *BALANCE_CONTEXT}


    def __init__(self, data):
        taxonomies = data.get("facts", {})
        self.facts = taxonomies.get("us-gaap", {})
        if not self.facts:
            if taxonomies.get("ifrs-full"):
                raise UnsupportedFinancials("This issuer reports IFRS. CFIE currently supports annual US GAAP in USD.")
            raise UnsupportedFinancials("No eligible annual US GAAP financial statements were found.")
        self.cik = str(data.get("cik", "")).lstrip("0")
        anchor = self.observations(["Assets"], stock=True)
        self.latest_year = max((record["end"].year for record in anchor), default=date.today().year)
        self.profile = self.industry_profile()

    def comparable_values(self, name, stock=False):
        return {end: record["value"] for end, record in self.select(self.observations([name], stock)).items()
                if end.year >= self.latest_year - 2}

    def material_share(self, numerator, denominator, minimum, stock=False):
        values = self.comparable_values(numerator, stock)
        total = self.comparable_values(denominator, stock)
        return any(total.get(end, 0) > 0 and value >= minimum * total[end]
                   for end, value in values.items())

    def industry_profile(self):
        if self.comparable_values("RevenuesNetOfInterestExpense") and self.material_share("Deposits", "Assets", .10, stock=True):
            return "bank"
        if (self.material_share("PremiumsEarnedNet", "Revenues", .20)
                or (self.comparable_values("AssetsHeldByInsuranceRegulators", stock=True)
                    and self.material_share("RevenueNotFromContractWithCustomer", "Revenues", .20))):
            return "insurance"
        if self.material_share("RealEstateGrossAtCarryingValue", "Assets", .45, stock=True):
            return "real estate"
        return "general"

    def observations(self, tags, stock=False, *, all_periods=False, unit="USD", retail_q4=False):
        records = []
        forms = self.ANNUAL_FORMS | {"10-Q", "10-Q/A"} if all_periods else self.ANNUAL_FORMS
        for priority, tag in enumerate(tags):
            for entry in self.facts.get(tag, {}).get("units", {}).get(unit, []):
                if (not isinstance(entry, dict) or entry.get("segment") or entry.get("dimensions")
                        or entry.get("scope") not in (None, "consolidated") or entry.get("consolidated") is False
                        or any(entry.get(key) is not None and not isinstance(entry[key], str)
                               for key in ("accn", "fp", "form"))):
                    continue
                if entry.get("form") not in forms:
                    continue
                if not all(entry.get(key) for key in ("end", "filed")):
                    continue
                try:
                    end = pd.Timestamp(date.fromisoformat(entry["end"]))
                    filed = date.fromisoformat(entry["filed"])
                    start = pd.Timestamp(date.fromisoformat(entry["start"])) if entry.get("start") else None
                except (TypeError, ValueError):
                    continue
                if filed < end.date():
                    continue
                if stock != (start is None):
                    continue
                kind = "instant"
                if start is not None:
                    days = (end - start).days
                    if 350 <= days <= 380 and entry["form"] in self.ANNUAL_FORMS:
                        kind = "annual"
                    elif all_periods and unit == "shares" and 350 <= days <= 380:
                        kind = "reported-twelve-month"
                    elif all_periods and (69 <= days <= 109 or (
                            retail_q4 and days in (111, 118) and entry["form"] in self.ANNUAL_FORMS)):
                        kind = "quarter"
                    elif all_periods and 150 <= days <= 218:
                        kind = "q2-ytd"
                    elif all_periods and 234 <= days <= 310:
                        kind = "q3-ytd"
                    else:
                        continue
                if type(entry.get("val")) not in (int, float) or not isfinite(entry["val"]):
                    continue
                # Meta's FY2024 comparative uses net purchases for FY2022 under
                # the same tag. Retain the earlier gross-purchase observations.
                if (self.cik == "1326801"
                        and tag == "PaymentsToAcquirePropertyPlantAndEquipment"
                        and entry.get("accn") == "0001326801-25-000017"
                        and entry["end"] == "2022-12-31"
                        and entry["val"] == 31_186_000_000):
                    continue
                records.append({
                    "end": end, "value": entry["val"], "filed": filed.isoformat(),
                    "priority": priority, "tag": tag, "start": start.date().isoformat() if start is not None else None,
                    "accession": entry.get("accn") or None, "form": entry["form"],
                    "derived": False,
                })
                if all_periods:
                    records[-1].update(kind=kind, fp=entry.get("fp") or None, unit=unit)
        return records

    @staticmethod
    def select(records, as_of=None, *, include_conflicts=False):
        by_end = defaultdict(list)
        for record in records:
            if as_of is None or record["filed"] <= as_of:
                by_end[record["end"]].append(record)
        selected = {}
        for end, group in by_end.items():
            choice = select_observation(group)
            if include_conflicts or choice["value"] is not None:
                selected[end] = choice
        return selected

    def extract_metric(self, tags, stock=None):
        if stock is None:
            stock_tags = {tag for metric in self.STOCKS if metric in self.METRICS for tag in self.METRICS[metric]}
            stock = all(tag in stock_tags for tag in tags)
        selected = self.select(self.observations(tags, stock))
        return pd.Series({end: r["value"] for end, r in selected.items()}, dtype=float)

    @classmethod
    def statement_metrics(cls, profile):
        metrics = {**cls.METRICS, **cls.BALANCE_CONTEXT, **cls.INDUSTRY_METRICS.get(profile, {})}
        if profile == "bank":
            metrics["Revenue"] = ["RevenuesNetOfInterestExpense", "Revenues"]
        elif profile in ("insurance", "real estate"):
            # Customer-contract revenue can exclude premiums or rental income.
            metrics["Revenue"] = ["Revenues"]
        return metrics

    def build_financial_table(self):
        facts = {}
        for metric, tags in self.statement_metrics(self.profile).items():
            facts[metric] = self.observations(tags, metric in self.STOCKS)
        if self.profile == "bank":
            net_revenue_dates = {record["end"] for record in facts["Revenue"] if record["tag"] == "RevenuesNetOfInterestExpense"}
            facts["Revenue"] = [record for record in facts["Revenue"]
                                if record["tag"] == "RevenuesNetOfInterestExpense" or record["end"] not in net_revenue_dates]
        selected = {metric: self.select(records, include_conflicts=True) for metric, records in facts.items()}
        conflicts = {metric: {end for end, r in entries.items() if r.get("status") == "conflict"}
                     for metric, entries in selected.items()}
        df = pd.DataFrame({
            metric: pd.Series({end: r["value"] for end, r in records.items()}, dtype=float)
            for metric, records in selected.items()
        }).sort_index()
        if df.empty:
            currencies = {unit for tag in self.METRICS["Revenue"]
                          for unit in self.facts.get(tag, {}).get("units", {})}
            if currencies - {"USD"}:
                raise UnsupportedFinancials("Annual revenue is reported in a currency other than USD. CFIE does not convert it.")
            return df
        # Require annual duration evidence to exclude balance-sheet-only dates.
        # Two independent flow metrics can preserve periods with missing revenue.
        supporting = df[["Net Income", "Operating Income", "Operating Cash Flow"]].notna().sum(axis=1)
        df = df.loc[df["Revenue"].notna() | supporting.ge(2) | df.index.isin(conflicts["Revenue"])].copy()
        formulas = {
            "Gross Profit": ("Revenue", "Cost of Revenue"),
            "Free Cash Flow": ("Operating Cash Flow", "Capital Expenditures"),
        }
        consolidated = df["Consolidated Equity"]
        parent = df["Shareholder Equity"].where(df["Noncontrolling Interest"].fillna(0).eq(0))
        equity = consolidated.fillna(parent)
        redeemable = df["Redeemable Noncontrolling Interest"].fillna(0)
        liabilities = df["Total Assets"] - equity - redeemable
        disputed = conflicts["Total Liabilities"].union(*(conflicts[key] for key in self.BALANCE_CONTEXT))
        liabilities = liabilities.mask(df.index.isin(disputed))
        for end in df.index[df["Total Liabilities"].isna() & liabilities.notna()]:
            equity_name = "Consolidated Equity" if pd.notna(consolidated.loc[end]) else "Shareholder Equity"
            formula = "Total Assets minus " + equity_name
            if pd.notna(df.at[end, "Redeemable Noncontrolling Interest"]):
                formula += " minus Redeemable Noncontrolling Interest"
            selected["Total Liabilities"][end] = {"derived": True, "formula": formula}
        df["Total Liabilities"] = df["Total Liabilities"].fillna(liabilities)
        for metric, (left, right) in formulas.items():
            calculated = df[left] - df[right]
            if conflicts.get(metric):
                calculated = calculated.mask(df.index.isin(conflicts[metric]))
            if metric not in df:
                df[metric] = float("nan")
            for end in df.index[df[metric].isna() & calculated.notna()]:
                selected.setdefault(metric, {})[end] = {
                    "derived": True, "formula": f"{left} minus {right}",
                }
            df[metric] = df[metric].fillna(calculated)
        df.index = pd.DatetimeIndex(df.index, name="Fiscal Period End")
        df.attrs["provenance"] = {
            end.date().isoformat(): {
                metric: {k: v for k, v in records[end].items()
                         if k not in ("end", "priority", "value")}
                for metric, records in selected.items() if end in records
            } for end in df.index
        }
        df.attrs["filing_conflicts"] = {
            end: ", ".join(sorted(name for name, item in evidence.items() if item.get("status") == "conflict"))
            for end, evidence in df.attrs["provenance"].items()
            if any(item.get("status") == "conflict" for item in evidence.values())
        }
        df.attrs["industry_profile"] = self.profile
        df.attrs["revenue_observations"] = [
            {**record, "end": record["end"].date().isoformat()}
            for record in sorted(facts["Revenue"], key=observation_order)
        ]
        return df
