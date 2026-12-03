# CFIE v1.1 Phase 1B.1 coverage audit

December 3, 2026 · Review copy · develop/v1.1

## Results

| Measure | Before | After | Target |
| --- | ---: | ---: | ---: |
| Annual applicable fields extracted and independently matched | 179/308 (58.12%) | 194/308 (62.99%) | 85% |
| Compatible core FCFF inputs at annual close, general-methodology issuers | 79/108 (73.15%) | 86/108 (79.63%) | 95% |
| Executable annual validation checks | 81/164 (49.39%) | 81/164 (49.39%) | 80% |

The annual denominator remains 308 applicable fields across 12 issuers and eight industries. The other 16 of 324 rows retain their original industry-inapplicable status. After the mapping changes, 194 annual fields were extracted and compared, with zero numeric discrepancies. The 114 remaining unavailable rows all lack a compatible extraction. In 113 of them, a separately comparable original filing reference also could not be established. Chevron current debt is the one remaining extraction gap with a comparable original reference. The opening and closing operating balance requirements in the readiness screen go beyond the closing-field coverage rate.

The numerator for core FCFF coverage uses 12 closing-period inputs per eligible issuer. They are revenue, operating income, compatible cash-flow D&A, gross cash CapEx, the six operating working-capital components, pretax income, and book tax expense. The four headline operating and reinvestment lines alone were 30/36 (83.33%) before and after. Walmart's recovered D&A includes accretion. Chevron and ExxonMobil disclose accretion or impairment in the sampled aggregate. Those observations are genuine disclosure matches and their scopes preclude treating them as clean D&A inputs here. Book tax expense supplies historical context for future assumptions about operating taxes.

## Root causes and coverage

The [129-row missing-field inventory](PHASE-1B-MISSING-FIELDS.csv) records the original status, one primary root cause, checked candidates, original 10-K link, after status, and separate extraction and reference gap flags. Classification starts with exact period, unit, entity and concept evidence in Company Facts, then examines the original visible filing and candidate disclosures. “Metric not separately disclosed” means a standalone amount on the requested basis was not established in the sampled evidence. Combined and economically different lines remain separate. Period mismatch includes shares reported at a later cover date. Several candidates are different scope and are shown for audit purposes only.

## Changes supported by filing evidence

- Apple reports commercial paper separately from current term debt. The issuer-specific commercial paper mapping supports a same-filing current debt sum. Caterpillar and Chevron use a pretax subtotal tagged before minority interest and equity-method investment income. The source concept preserves that scope. [Apple](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm) · [Caterpillar](https://www.sec.gov/Archives/edgar/data/18230/000001823026000008/cat-20251231.htm) · [Chevron](https://www.sec.gov/Archives/edgar/data/93410/000009341026000078/cvx-20251231.htm)
- Costco and Walmart report separately tagged current net receivables. Costco's deferred membership fees are a current customer contract liability. Costco's 12/12/12-week first three quarters and 16/17-week fourth quarter are supported in the modeling view when exact fiscal boundaries and the 36-week YTD anchor agree. The general quarter-duration rule and existing standard period view remain intact. [Costco FY2026 filing](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) · [Costco fourth-quarter disclosure](https://www.sec.gov/Archives/edgar/data/909832/000090983226000084/costex9918-k92426.htm) · [Walmart](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/wmt-20260131.htm)
- JPMorgan and Walmart use a D&A aggregate including accretion. JPMorgan and Visa report preferred equity carrying amounts including paid-in capital, and NVIDIA reports an explicit zero preferred stock value. No liquidation preference, cash interest amount, or absence of a disclosure is substituted. [JPMorgan](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) · [Visa](https://www.sec.gov/Archives/edgar/data/1403161/000140316126000134/v-20260930.htm) · [NVIDIA](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm)
- ExxonMobil's balance sheet lists energy inventory and materials and supplies on nonoverlapping lines. The same-filing sum uses both operands. The trade-payables concept recovers the separately reported vendor payable figure. Chevron's balance-sheet cash extension was verified from the filing. A compatible Company Facts bridge subtracts separately tagged current and noncurrent restricted cash from reported cash including restricted cash, on the same filing and instant. A conflicting or missing operand leaves the value unavailable. Chevron's current-debt refinancing guard is unchanged. [ExxonMobil](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) · [Chevron](https://www.sec.gov/Archives/edgar/data/93410/000009341026000078/cvx-20251231.htm)
- The cash flow activity check can use the independently reported cash change excluding FX when the inclusive comparison is unavailable and there is no disposal-inclusive basis. It still requires all three independent activity components and a matched filing. This route did not increase executed checks in the annual sample.

Original Inline XBRL was used to check presentation, taxonomy scope and filing contexts. Runtime extraction continues to use Company Facts and does not scrape arbitrary extensions. Extensions that combine extra items, class-only share disclosures and debt including leases cannot replace narrower model inputs. A case-specific line needs filing-level corroboration and a sound, durable mapping before it can enter production.

## Quarterly and TTM checks

The [reconciliation matrix](PHASE-1B-RECONCILIATION.csv) separates the 324 annual rows from 60 supplemental rows using the view field. The supplemental sample covers Apple (technology), Caterpillar (manufacturing), Costco (retail), Chevron (energy), Visa (payments) and Realty Income (real estate). The sample compares operating income, cash-flow D&A, gross cash CapEx, tax expense and cash. Quarterly references use the third-quarter filing's discrete column or the original third- and second-quarter YTD columns with matching concepts. TTM references come from audited fiscal years covering the exact same four-quarter window. No rolling off-year window is claimed as independently verified.

Quarterly and TTM each matched 27/30, with three unavailable and zero discrepancies. Chevron and Realty Income lacked a separately comparable operating-income subtotal in the sample. Realty Income also lacked a comparable gross cash CapEx line on the selected basis. These gaps occurred in both views. Realty Income is included in this nonbank/noninsurer comparison, and receives a specialized REIT readiness assessment.

## Valuation data readiness

The [issuer readiness matrix](PHASE-1B-VALUATION-READINESS.csv) is an evidence screen for future modeling. Data-ready for operating projections means the issuer has reported historical revenue and operating income to seed a model. It conveys no projection or assumption approval. FCFF also requires compatible closing inputs and opening working-capital balances. Enterprise valuation inherits FCFF gaps. The equity stage adds usable cash, current and noncurrent debt, noncontrolling interests and preferred equity. Per-share adds exact-date shares and class basis. No position is filled as zero based on its absence. A data-ready outcome does not establish a discount rate, forecast, or result.

| Issuers | Operating projection inputs | FCFF, enterprise, equity and per-share |
| --- | --- | --- |
| AAPL, CAT, COST, NVDA, TSLA, V, WMT | Data-ready for historical operating inputs | Incomplete |
| CVX, XOM | Incomplete due to missing operating income on the requested scope | Incomplete |
| JPM, UNH, O | Specialized banking, insurance or REIT methodology | Specialized for each stage |

## Validation execution and unmet targets

The 168 check slots retained the original eligibility rules. Four are inapplicable, leaving 164 applicable. There were 81 passed, zero failed and 83 unavailable. The main blocker is independent evidence. The annual-to-quarterly checks account for 46 unavailable slots because a Q4 derived from the full year cannot independently verify the annual result. None of the 12 current-debt checks could compare a same-filing total against both independently disclosed components. Nine long-term debt, seven gross-profit, five balance-equation and four cash-flow checks were also unavailable. Context, overlap, unit and observed-vintage checks ran across all 12.

All three engineering targets remain unmet. Higher coverage requires separately disclosed components, issuer-reviewed scope mappings and proven quarter-by-quarter evidence. In particular, wide debt and lease scopes, combined current balances, unreported prepaids and separate gross interest, class-specific shares, and impairment or accretion inclusions cannot be resolved by substituting similar figures.

## Coverage breakdowns

Counts use annual applicable slots. Before and after are independently matched fields. The final columns count extracted values and independent reference values separately.

### By issuer

| Group | Applicable | Before | After | Extracted | Reference |
| --- | ---: | ---: | ---: | ---: | ---: |
| AAPL | 27 | 16 | 18 | 18 | 18 |
| CAT | 27 | 16 | 17 | 17 | 17 |
| COST | 27 | 18 | 20 | 20 | 20 |
| CVX | 27 | 15 | 17 | 17 | 18 |
| JPM | 19 | 7 | 9 | 9 | 9 |
| NVDA | 27 | 20 | 21 | 21 | 21 |
| O | 27 | 9 | 9 | 9 | 9 |
| TSLA | 27 | 19 | 19 | 19 | 19 |
| UNH | 19 | 14 | 14 | 14 | 14 |
| V | 27 | 14 | 15 | 15 | 15 |
| WMT | 27 | 18 | 20 | 20 | 20 |
| XOM | 27 | 13 | 15 | 15 | 15 |

### By industry

| Group | Applicable | Before | After | Extracted | Reference |
| --- | ---: | ---: | ---: | ---: | ---: |
| banking | 19 | 7 | 9 | 9 | 9 |
| energy | 54 | 28 | 32 | 32 | 33 |
| insurance | 19 | 14 | 14 | 14 | 14 |
| manufacturing | 54 | 35 | 36 | 36 | 36 |
| payments | 27 | 14 | 15 | 15 | 15 |
| real estate | 27 | 9 | 9 | 9 | 9 |
| retail | 54 | 36 | 40 | 40 | 40 |
| technology | 54 | 36 | 39 | 39 | 39 |

### By metric

| Group | Applicable | Before | After | Extracted | Reference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Accrued Liabilities | 10 | 6 | 6 | 6 | 6 |
| Basic Weighted-Average Shares | 12 | 11 | 11 | 11 | 11 |
| Cash and Cash Equivalents | 12 | 10 | 11 | 11 | 11 |
| Current Contract Liabilities | 10 | 4 | 5 | 5 | 5 |
| Current Debt | 12 | 5 | 6 | 6 | 7 |
| Current Portion of Long-Term Debt | 12 | 7 | 7 | 7 | 7 |
| Depreciation and Amortization | 12 | 9 | 11 | 11 | 11 |
| Diluted Weighted-Average Shares | 12 | 10 | 10 | 10 | 10 |
| EBIT | 10 | 5 | 5 | 5 | 5 |
| Gross Capital Expenditure | 12 | 10 | 10 | 10 | 10 |
| Income Tax Expense | 12 | 12 | 12 | 12 | 12 |
| Interest Expense | 12 | 6 | 6 | 6 | 6 |
| Interest Expense on Debt | 12 | 2 | 2 | 2 | 2 |
| Inventory | 10 | 7 | 8 | 8 | 8 |
| Long-Term Debt, Noncurrent | 12 | 7 | 7 | 7 | 7 |
| Noncontrolling Interests | 12 | 7 | 7 | 7 | 7 |
| Operating Income | 10 | 7 | 7 | 7 | 7 |
| Operating Interest Expense | 12 | 2 | 2 | 2 | 2 |
| Period-End Shares Outstanding | 12 | 9 | 9 | 9 | 9 |
| Preferred Equity | 12 | 4 | 7 | 7 | 7 |
| Prepaid Expenses | 10 | 1 | 1 | 1 | 1 |
| Pretax Income | 12 | 10 | 12 | 12 | 12 |
| Redeemable Noncontrolling Interests | 12 | 3 | 3 | 3 | 3 |
| Short-Term Borrowings | 12 | 4 | 5 | 5 | 5 |
| Total Long-Term Debt | 12 | 6 | 6 | 6 | 6 |
| Trade Payables | 10 | 8 | 9 | 9 | 9 |
| Trade Receivables | 10 | 7 | 9 | 9 | 9 |

### By baseline root cause

| Root cause | Original gaps | Recovered | Remaining |
| --- | ---: | ---: | ---: |
| Metric not separately disclosed | 80 | 0 | 80 |
| Insufficient inputs for a defensible derivation | 15 | 2 | 13 |
| Missing XBRL concept mapping | 12 | 12 | 0 |
| Filing context or dimensional mismatch | 12 | 0 | 12 |
| Issuer-specific extension concept | 6 | 1 | 5 |
| Incorrect period or duration selection | 2 | 0 | 2 |
| Other documented extraction limitation | 1 | 0 | 1 |
| Incompatible filing lineage | 1 | 0 | 1 |
| Unit or currency mismatch | 0 | 0 | 0 |

## Regression and review status

71 Python tests passed with one existing Starlette/httpx deprecation warning. The suite includes regressions for issuer-specific mapping isolation, a same-filing cash bridge, rejected mismatched accessions and Costco's fourth-quarter duration. TypeScript, ESLint, Vite production build, Chrome production-preview regression and Git diff --check passed. Chrome exercised the existing five-company, eight-view, six-width suite using offline data and a deterministic modeling response. The original SEC comparisons used separately downloaded Company Facts and filings in temporary storage.

Phase 1B.1 remains uncommitted for review on develop/v1.1 at Phase 1A commit 528feeab2af5b6d1689e3817b1d3360c0fe11a49.
