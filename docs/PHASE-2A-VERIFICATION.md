# CFIE v1.1 Phase 2A verification

## Model and input contract

Financial Modeling adds a read-only annual readiness view and a stateless projection request at GET and POST /api/company/{ticker}/projections. The existing Scenario Analysis view continues to use its cash FCF definitions. This model calculates unlevered free cash flow to the firm (FCFF). The default horizon is five modeled fiscal years, with one to five supported. No future filing dates are inferred.

- Revenue compounds the separately entered annual growth rate from the opening or previous year, or follows the existing CFIE statistical revenue forecast. The statistical path exposes the selected algorithm and passes through its current model-selection and forecast constraints. A changed opening revenue or mismatched fiscal anchor blocks an incompatible statistical path. The historical training observations remain subject to the existing archive and vintage limitations.
- EBIT equals revenue × operating margin. Modeled operating tax equals EBIT × tax rate and NOPAT equals EBIT × (1 − tax rate). D&A, gross cash CapEx and ending operating working capital each equal revenue × their separately entered or historical driver ratios.
- Annual change in operating working capital equals ending working capital less the previous balance. The first projection uses the stated opening balance. Closing historical working capital, where proven, equals accounts receivable, inventory and prepaids less payables, accruals and current contract liabilities, with all six amounts verified on the same filing basis.
- FCFF equals NOPAT + D&A − gross cash CapEx − change in operating working capital. Negative EBIT, NOPAT, working capital and FCFF retain their signs. An explicit zero is a sourced input. Missing inputs block the affected scenario and return named gaps. The model uses USD with no intermediate display rounding. [FCFF methodology](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/CFTheory/deriv/ch14der.html)

Automated inputs require a matching issuer, annual close, amount within published precision and original accession in the independent reconciliation. Stale sources do not qualify. Book effective tax rate is tax expense divided by positive pretax income and must be in the 0–100% range. Historical ratios are held constant only when explicitly using the automated/default historical driver, with source operands retained. Analyst-assisted scenarios require sourced analyst amounts or rates where verification is incomplete. Base, optimistic and pessimistic assumptions are separately editable. Their labels describe scenarios and do not enforce an ordering of results. Each response and JSON download includes methodology version, units, formulas, original assumptions, effective per-year drivers, opening balances, statistical provenance where used, and annual outputs.

A positive tax rate on a loss creates a modeled immediate tax benefit. A historical effective rate cannot be applied automatically to a modeled loss. Analyst-assisted scenarios with a loss and an explicit positive rate display the benefit assumption. An analyst may instead enter zero. The model has no loss carryforward, deferred tax, cash-tax schedule, interest tax shield or jurisdictional treatment. Historical book taxes can include temporary differences, special items and other nonoperating effects.

## Reviewed issuer scope

General corporate FCFF is restricted to the reviewed issuer list. The API blocks bank, insurer and REIT profiles and blocks known examples even if the financial frame lacks profile metadata. Caterpillar's consolidated reporting includes financing operations and needs a separately scoped nonfinancial segment model. Unreviewed issuers and predecessor-based annual history are unavailable for general FCFF. Public admission permits a bounded JSON POST on the projection route only. Existing origin allowlists, input size caps and admission limits continue to apply. No data is saved by the calculation.

## Independent reference models

The [reference fixture](../tests/fixtures/phase2a-reference-models.csv) contains 45 annual rows. Opening revenue comes from the original SEC consolidated filing in each case. Opening operating working capital and all future rates are explicit illustrative analyst inputs. The selected values are test assumptions, with no assertion about the issuers' future results. The three issuer captures each have independently matched revenue, operating income, pretax income, tax expense, D&A and gross CapEx. All three are unavailable for a fully automated model because a complete operating working capital basis is missing.

| Issuer and fiscal close | Reported opening revenue, USD M | Analyst opening working capital, USD M | Base operating margin / tax rate | D&A / CapEx / working capital (% revenue) |
| --- | ---: | ---: | --- | --- |
| AAPL · 2026-09-26 | 478,834 | −12,500 | 32% / 18% | 2.8% / 2.1% / −3.0% |
| COST · 2026-08-30 | 303,154 | −4,500 | 3.9% / 25% | 0.9% / 2.2% / −1.5% |
| NVDA · 2026-01-25 | 215,938 | 10,500 | 55% / 20% | 1.2% / 2.4% / 5.5% |

Base growth is 5%, 4.5%, 4%, 3.5% and 3% across the five years. The optimistic case adds 2 percentage points to growth and 1 point to margin each year. The pessimistic case subtracts 3 points from growth and 2.5 points from margin. Other inputs are constant within each demonstration. [Apple 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm) · [Costco 10-K](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) · [NVIDIA 10-K](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm)

Independent decimal references use the expanded expression revenue × (margin − margin × tax rate + D&A ratio − CapEx ratio − working capital ratio) + preceding working capital. All 405 projected amounts matched the API within USD 0.01 of the independent reference, across nine scenarios and five years. The tests hold the three filing revenue anchors and independently compute each driver result. The browser separately verifies the download preserves the computed FCFF, an explicit zero, source description and formula. A fully compatible synthetic filing validates the automated path.

| Final-year illustrative FCFF, USD M | Base | Optimistic | Pessimistic |
| --- | ---: | ---: | ---: |
| AAPL | 157,436.494 | 178,778.243 | 125,245.902 |
| COST | 6,153.969 | 9,923.774 | −796.447 |
| NVDA | 112,011.031 | 125,221.789 | 92,585.481 |

## Readiness for Phase 2B

The projection engine and traceable analyst-assisted export are ready for Phase 2A review. Verified live or captured coverage still gates automated modeling, and none of the three filing examples is automated. A reusable FCFF path is available for future authorized work. No discount rate, terminal assumption, market input or valuation result is produced.

## Regression results

79 Python tests passed with one existing Starlette/httpx deprecation warning. TypeScript, ESLint, the Vite production build, and Chrome production-preview regression passed. Chrome covered nine workspaces across five companies and six viewport widths. It also calculated an analyst-assisted case against the local API, opened the model chart, checked the downloaded JSON contents, and verified reset. Git diff --check passed. The three original-filing checks were performed against public SEC documents and captured facts separately from the offline browser run.
