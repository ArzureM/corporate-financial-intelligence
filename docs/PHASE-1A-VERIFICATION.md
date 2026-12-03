# CFIE v1.1 Phase 1A verification

## Checkout and release baseline

The supplied workspace was an older source snapshot without Git metadata. It collected and passed 34 Python tests. The isolated checkout uses origin https://github.com/ArzureM/corporate-financial-intelligence.git and main at 43f61501bd1f958d728d82c2be4234ec04f397cf. It was clean before implementation and passed 52 tests. The newer suite includes company-directory, disk-cache and public API coverage. The published Vercel demo served HTTP 200. A hosting deployment-to-commit record was unavailable, so the exact production commit was unverified. The implementation uses the verified public GitHub baseline. The original folder and its roadmap were preserved.

## Period contract

The Statements reporting-period control adds Quarterly and Trailing twelve months. Annual continues through the existing endpoint. GET /api/company/{ticker}/period-statements accepts period=quarter or ttm, section=income, balance or cash, limit=1–20 and optional format=csv. The response identifies retrieval/source mode and contains fiscal dates, standalone quarter numbers and per-cell source details. CSV uses one row per metric and period with status and JSON provenance. Annual YoY, common size and trend controls continue to apply to the annual view.

Quarterly calculation uses consolidated standard US GAAP in USD with 10-Q/10-Q/A contexts and eligible annual filing anchors. Explicit start/end dates and fiscal ordinals take precedence over calendar-quarter labels. Distinguish standalone flows, cumulative flows, annual flows and instant balances. Prefer direct values, with latest eligible filing and amendment precedence. Derive cumulative differences only with matching definitions, date boundaries, and sufficient filing evidence. Q4 subtraction requires three eligible quarters, matching tags and a nine-month cross-check when available. TTM uses four eligible consecutive quarters of compatible flows, and balance-sheet cells use an instant at the displayed quarter end. Source records retain concept, accession, filing date, period, source CIK and USD value. A blank value remains null. Reported, derived, missing and inapplicable values are explicitly labeled.

## Independent SEC reconciliation

December 3, 2026. Used the local Company Facts captures as extraction inputs and transcribed comparison values from the independently presented filing statements. USD millions. Each numeric cell below was compared separately, including repeated balance-sheet values to verify that TTM presents closing balances. The sample represents consumer hardware, enterprise software and diversified retail/cloud.

| Issuer | View and close | Revenue | Operating cash flow | Assets | Comparison basis |
| --- | --- | ---: | ---: | ---: | --- |
| Apple | FY2025 Q2 · 2025-03-29 | 95,359 | 23,952 | 331,233 | Cash flow derived from 53,887 six-month flow less 29,935 first-quarter flow. Revenue and assets directly reported. [Q2 10-Q](https://www.sec.gov/Archives/edgar/data/320193/000032019325000057/aapl-20250329.htm) · [Q1 10-Q](https://www.sec.gov/Archives/edgar/data/320193/000032019325000008/aapl-20241228.htm) |
| Apple | TTM · 2025-09-27 | 416,161 | 111,482 | 359,241 | The four-quarter window equals FY2025. The annual filing directly reports the comparison amounts. [10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm) |
| Microsoft | FY2025 Q3 · 2025-03-31 | 70,066 | 37,044 | 562,624 | Direct three-month income/cash flow and closing assets. [10-Q](https://www.sec.gov/Archives/edgar/data/789019/000095017025061046/msft-20250331.htm) |
| Microsoft | TTM · 2025-06-30 | 281,724 | 136,162 | 619,003 | The four-quarter window equals FY2025. The annual filing directly reports the comparison amounts. [10-K](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm) |
| Amazon | FY2025 Q3 · 2025-09-30 | 180,169 | 35,525 | 727,921 | Direct three-month income/cash flow and closing assets. [10-Q](https://www.sec.gov/Archives/edgar/data/1018724/000101872425000123/amzn-20250930.htm) |
| Amazon | TTM · 2025-09-30 | 691,330 | 130,691 | 727,921 | Revenue cross-check equals FY2024 plus current nine months less prior nine months (637,959 + 503,538 − 450,167). Operating cash flow is directly reported for twelve months. [10-Q](https://www.sec.gov/Archives/edgar/data/1018724/000101872425000123/amzn-20250930.htm) · [FY2024 10-K](https://www.sec.gov/Archives/edgar/data/1018724/000101872425000004/amzn-20241231.htm) |

All 18 selected values match the filing comparisons at published precision. This initial sample is separate from the final eight-quarter matrix below. Amazon's Q3 filing does not print a total liabilities subtotal. The new view leaves that value missing when the directly tagged fact is absent. The annual extraction's separate derivation remains available in the annual view.

## Remaining limitations

- Company Facts lacks enough presentation context for some extension tags, reclassifications or issuer-specific accounting comparisons. Conflicting tags or vintages and unsupported stub periods can yield missing values. The new calculations are latest-filing research and have no historical as-of control.
- Curated annual snapshots and predecessor-only annual history have no quarterly payload in this phase. An explicit quarterly or TTM request can refresh an annual-preferred snapshot through the existing throttled SEC client. If that fails, the request uses the normal fallbacks and cooldown. CORS, deployment settings and request budgets were preserved.
- Sector applicability follows the current profile, including suppressing the existing FCF definition outside the general profile. Reconciliation for banks, insurers, real estate and expanded statement fields remains outside this sample.

## Automated checks

The canonical baseline passed 52 Python tests. The Phase 1A suite passed 58 tests with the existing Starlette/httpx deprecation warning. TypeScript, ESLint, and the production Vite build passed. Chrome smoke against local production preview passed the existing five-company, eight-view and six-width sweep. The added browser check uses annual-only data for the Quarterly unavailable state and a deterministic TTM response for source disclosure, status labels and CSV link routing. SEC ingestion and live snapshot upgrade were exercised with deterministic backend fixtures. The selected SEC reconciliation used local captures.

## Final eight-quarter reconciliation

The [comparison matrix](PHASE-1A-RECONCILIATION.csv) contains one row per issuer, quarter and metric. It records USD amounts, the extraction accessions, reference accessions and original filing URL, both calculation methods, and the outcome. The sample covers the latest eight closed quarters available in the captures for Apple, Microsoft and Amazon. Extracted values came from the local SEC Company Facts captures. Reference values came from the displayed consolidated income, cash flow and balance-sheet rows in the original SEC 10-Q and 10-K documents. Inline filing contexts resolved exact statement columns and dates, independently of the Company Facts numbers. Three additional preceding quarters supplied rollover dates or cumulative inputs. Source statements report USD millions. CapEx is gross cash purchases of property or productive assets, presented as a positive outflow magnitude.

| Issuer | Quarter-end range | Matched | Discrepant | Unavailable | Inapplicable |
| --- | --- | ---: | ---: | ---: | ---: |
| Apple | 2024-12-28 through 2026-09-26 | 32 | 0 | 0 | 0 |
| Microsoft | 2024-12-31 through 2026-09-30 | 32 | 0 | 0 | 0 |
| Amazon | 2024-12-31 through 2026-09-30 | 32 | 0 | 0 | 0 |
| **Total** | **24 distinct issuer-quarters** | **96** | **0** | **0** | **0** |

The 96 matches comprise 70 directly reported values, eight interim cumulative-flow differences and 18 Q4 flow differences across six fiscal year ends. The Q4 reference subtracts the third-quarter filing's nine-month disclosure from the annual filing's full-year disclosure. There were no blank comparison values. A missing extraction or reference would be unavailable and excluded from matches.

### Edge cases

- The sample includes Apple’s 13-week quarter boundaries, Microsoft’s June-to-September rollover and Amazon’s calendar year rollover. The deterministic suite separately tests a 53-week year.
- The synthetic amendment changes reported quarterly revenue and an interim cash flow cumulative amount. The direct revised revenue is selected, while the unpaired cash-flow revision blocks downstream subtraction. No amended or missing quarter is claimed as an independent SEC match in this sample.
- Removing an entire quarter or shifting a cumulative start makes dependent cash flows unavailable in deterministic tests. An added cross-concept CapEx fixture checks that a taxonomy change cannot silently bridge either the quarterly subtraction or a TTM total.
- Amazon discloses gross purchases and a separate purchases-net-of-proceeds-and-incentives measure. The matrix uses the gross purchases cash flow row throughout. For September 2025, the filing shows gross TTM purchases of USD 120,131M and net purchases of USD 115,903M. The net measure is an incompatible comparison for this metric. [Amazon Q3 2025 Form 10-Q](https://www.sec.gov/Archives/edgar/data/1018724/000101872425000123/amzn-20250930.htm)

### Final regression and Git review

- 65 Python tests passed with the existing Starlette/httpx deprecation warning. Seven added checks cover JSON/CSV parity for both modes and all three statement sections, exact statuses and nested filing provenance, invalid parameters, and incompatible CapEx concepts.
- Eighteen additional JSON/CSV pairs passed using captured filings through the API. All 96 quarterly matrix values and 24 TTM quarter-end asset values agreed with the references. The 24 balances repeat quarterly balance observations and are excluded from the matrix count.
- TypeScript, ESLint, production build and Chrome smoke passed. The browser run covered all eight views for five companies, six widths, quarterly fallback and the deterministic TTM drilldown. Live SEC API ingestion was outside the browser run.
- Reviewed the tracked diff and untracked file list. The changes are limited to Phase 1A code, tests and verification documentation. No credentials, raw filing downloads, private configuration or build output appeared in the change set. The original annual route and forecast inputs retain their existing contracts. Git diff --check passed.

**Recommendation: PASS.** Phase 1A is ready for a commit to a development branch. No discrepancies remain in the three-issuer matrix. The listed source, point-in-time and sector coverage limitations still apply.
