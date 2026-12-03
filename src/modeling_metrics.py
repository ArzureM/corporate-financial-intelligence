from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    section: str
    kind: str
    tags: tuple[str, ...]
    definition: str
    excluded: tuple[str, ...] = ()

    @property
    def unit(self):
        return "shares" if self.kind in {"shares", "average"} else "USD"


FINANCIALS = ("bank", "insurance")
METRICS = {
    "Operating Income": Metric("income", "flow", ("OperatingIncomeLoss",),
                               "Reported operating profit, before financing and taxes.", FINANCIALS),
    "EBIT": Metric("income", "flow", (),
                   "Pretax income plus reported interest expense. Includes other nonoperating items.", FINANCIALS),
    "Interest Expense": Metric("income", "flow", ("InterestExpense", "InterestExpenseNonoperating"),
                               "Gross interest expense as reported. Excludes net interest measures."),
    "Operating Interest Expense": Metric("income", "flow", ("InterestExpenseOperating",),
                                         "Interest expense classified within operations, including bank funding costs."),
    "Interest Expense on Debt": Metric("income", "flow", ("InterestExpenseDebt",),
                                        "Debt interest disclosed separately. May be a component of total interest expense."),
    "Income Tax Expense": Metric("income", "flow", ("IncomeTaxExpenseBenefit",),
                                 "Book income tax expense or benefit, including deferred tax."),
    "Pretax Income": Metric("income", "flow",
                            ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",),
                            "Reported consolidated pretax subtotal. The source concept identifies any equity-method exclusion."),
    "Basic Weighted-Average Shares": Metric("income", "average", ("WeightedAverageNumberOfSharesOutstandingBasic",),
                                            "Reported basic EPS denominator for the exact period."),
    "Diluted Weighted-Average Shares": Metric("income", "average", ("WeightedAverageNumberOfDilutedSharesOutstanding",),
                                              "Reported diluted EPS denominator for the exact period."),
    "Cash and Cash Equivalents": Metric("balance", "stock", ("CashAndCashEquivalentsAtCarryingValue",),
                                        "Balance-sheet cash and cash equivalents at period end."),
    "Trade Receivables": Metric("balance", "stock", ("AccountsReceivableNetCurrent",),
                                "Accounts receivable, net and current, as separately tagged. Review composition before use.", FINANCIALS),
    "Inventory": Metric("balance", "stock", ("InventoryNet",),
                        "Net inventory carrying amount.", FINANCIALS),
    "Prepaid Expenses": Metric("balance", "stock", ("PrepaidExpenseCurrent",),
                                "Current prepaid expense separately reported.", FINANCIALS),
    "Trade Payables": Metric("balance", "stock", ("AccountsPayableCurrent", "AccountsPayableTradeCurrent"),
                              "Current accounts payable, excluding combined payables and accruals.", FINANCIALS),
    "Accrued Liabilities": Metric("balance", "stock", ("AccruedLiabilitiesCurrent",),
                                  "Reported current accruals. Review composition before using in operating working capital.", FINANCIALS),
    "Current Contract Liabilities": Metric("balance", "stock", ("ContractWithCustomerLiabilityCurrent",),
                                           "Current customer contract liabilities under revenue recognition.", FINANCIALS),
    "Short-Term Borrowings": Metric("balance", "stock", ("ShortTermBorrowings",),
                                    "Standalone short-term borrowings, excluding current maturities of long-term debt."),
    "Current Debt": Metric("balance", "stock", ("DebtCurrent",),
                           "Total current borrowings, including the current portion of long-term debt when classified there."),
    "Current Portion of Long-Term Debt": Metric("balance", "stock", ("LongTermDebtCurrent",),
                                                "Current maturities of long-term debt, excluding combined debt-and-lease lines."),
    "Long-Term Debt, Noncurrent": Metric("balance", "stock", ("LongTermDebtNoncurrent",),
                                          "Noncurrent portion of long-term debt."),
    "Total Long-Term Debt": Metric("balance", "stock", ("LongTermDebt",),
                                   "Long-term debt including its current and noncurrent portions."),
    "Period-End Shares Outstanding": Metric("balance", "shares", ("CommonStockSharesOutstanding",),
                                             "Reported common shares outstanding at fiscal close, excluding issued shares and later cover dates."),
    "Noncontrolling Interests": Metric("balance", "stock", ("MinorityInterest",),
                                        "Equity attributable to noncontrolling holders, excluding redeemable mezzanine interests."),
    "Redeemable Noncontrolling Interests": Metric("balance", "stock", ("RedeemableNoncontrollingInterestEquityCarryingAmount",),
                                                   "Redeemable noncontrolling interests separately classified outside permanent equity."),
    "Preferred Equity": Metric("balance", "stock", ("PreferredStockValue", "PreferredStockValueOutstanding"),
                                "Reported preferred stock carrying amount, which may include paid-in capital. Excludes liquidation preference and redeemable preferred stock."),
    "Depreciation and Amortization": Metric("cash", "flow",
        ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization"),
        "Reported cash-flow D&A aggregate. Depletion or accretion may be included when identified by the concept."),
    "Gross Capital Expenditure": Metric("cash", "flow",
        ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
        "Gross cash property or productive-asset purchases, before disposal proceeds. Concept scope stays visible."),
}

CHECK_INPUTS = {
    "Restricted Cash, Current": Metric("balance", "stock", ("RestrictedCashCurrent",), ""),
    "Restricted Cash, Noncurrent": Metric("balance", "stock", ("RestrictedCashNoncurrent",), ""),
    "Cash Change Excluding FX": Metric("cash", "flow", (
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseExcludingExchangeRateEffect",
    ), ""),
    "Energy Inventory": Metric("balance", "stock", ("EnergyRelatedInventory",), ""),
    "Materials and Supplies Inventory": Metric("balance", "stock", ("InventoryPartsAndComponentsNetOfReserves",), ""),
    "Short-Term Debt Refinanced": Metric("balance", "flow", ("ShortTermDebtRefinancedAmount",), ""),
    "Cash Change Including Disposal Group": Metric("cash", "flow", (
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffectDisposalGroupIncludingDiscontinuedOperations",
    ), ""),
    "Cash Flow Cash Balance": Metric("cash", "stock", ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",), ""),
    "Investing Cash Flow": Metric("cash", "flow", ("NetCashProvidedByUsedInInvestingActivities",), ""),
    "Financing Cash Flow": Metric("cash", "flow", ("NetCashProvidedByUsedInFinancingActivities",), ""),
    "Cash FX Effect": Metric("cash", "flow", ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",), ""),
    "Cash Flow Cash Change": Metric("cash", "flow", ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect",), ""),
}

ALL_METRICS = {**METRICS, **CHECK_INPUTS}
NONADDITIVE = {name for name, metric in METRICS.items() if metric.kind == "average"}
STOCKS = {name for name, metric in ALL_METRICS.items() if metric.kind in {"stock", "shares"}}

# Alternatives limited to issuers whose original filing presentation was reviewed.
# Source evidence and accounting scope are recorded in the coverage audit.
ISSUER_TAGS = {
    "18230": {"Pretax Income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    )},
    "93410": {
        "Pretax Income": (
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        ),
    },
    "19617": {
        "Preferred Equity": ("PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount",),
        "Depreciation and Amortization": ("DepreciationAmortizationAndAccretionNet",),
    },
    "1403161": {"Preferred Equity": ("PreferredStockIncludingAdditionalPaidInCapital",)},
    "909832": {"Trade Receivables": ("ReceivablesNetCurrent",),
               "Current Contract Liabilities": ("DeferredRevenueCurrent",)},
    "104169": {"Trade Receivables": ("ReceivablesNetCurrent",),
               "Depreciation and Amortization": ("DepreciationAmortizationAndAccretionNet",)},
    "320193": {"Short-Term Borrowings": ("CommercialPaper",)},
}


def modeling_tags(cik, metric, spec):
    alternatives = ISSUER_TAGS.get(cik, {}).get(metric, ())
    return (*spec.tags, *alternatives)
