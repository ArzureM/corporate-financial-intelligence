# Financial pipeline verification

## Live ingestion

The runtime did not have a valid `SEC_USER_AGENT` during verification. The live refresh command stopped before making any HTTP requests for AAPL, MSFT, GOOGL, AMZN or META. Upstream reachability and live extraction remain unverified. The local workstation and tests ran against the offline data.

The client declares the configured identity, validates that the response belongs to the requested CIK, and retries transient network errors and server failures with bounded exponential backoff. Access-denied and throttled responses pause further requests across issuers. The cache distinguishes a fresh SEC retrieval, a fresh cache hit, stale live data and an offline snapshot. Mocked tests cover retry timing, cooldown, expiration and source transitions. [SEC Fair Access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)

## Checked-in offline coverage

Counts show periods with available values for each field. Blank input fields remain missing. Amounts come from the linked annual filings or the compact historical Apple extraction.

| Company | Fiscal close range | Revenue | Net income | Operating income | Assets | Liabilities | Equity | Operating cash flow | CapEx |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AAPL | 2017-09-30 to 2026-09-26 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 10 |
| MSFT | 2017-06-30 to 2026-06-30 | 10 | 10 | 10 | 7 | 6 | 6 | 9 | 9 |
| GOOGL | 2016-12-31 to 2025-12-31 | 10 | 9 | 9 | 6 | 6 | 6 | 9 | 9 |
| AMZN | 2016-12-31 to 2025-12-31 | 10 | 9 | 9 | 6 | 6 | 6 | 9 | 9 |
| META | 2016-12-31 to 2025-12-31 | 10 | 9 | 9 | 6 | 6 | 6 | 9 | 6 |

[Official filing references by field](filing_reference.csv) · [Compact Apple archive](apple_annual_facts.csv)

## Independent comparison with published statements

The [reconciliation CSV](financial_reconciliation.csv) compares two separate captures. The extracted baseline comes from the original Apple and benchmark CSV exports. The reference comes from reading the published consolidated 10-K statements. The report covers the latest three fiscal periods where the selected reference metrics are available and distinguishes omissions from numeric differences.

| Company | Fiscal periods with matching extracted values | Matches | Missing extracted baseline | Numeric differences |
| --- | --- | ---: | ---: | ---: |
| AAPL | 2024, 2025, 2026 | 21 | 0 | 0 |
| MSFT | 2026 | 8 | 13 | 0 |
| GOOGL | 2025 | 8 | 13 | 0 |
| AMZN | 2025 | 8 | 13 | 0 |
| META | 2025 | 8 | 13 | 0 |
| **Total** | | **53** | **52** | **0** |

The 53 matches include a reconstructed Amazon liabilities subtotal. The filing provides the four liability lines used in that comparison. A match covers the stated metric and period. The 52 missing rows require an independent extracted value before their reference amounts can be checked.

## Recorded forecast evaluation

Six expanding-window selection folds were available per company. The models were selected by lowest selection MAPE, with one terminal year held out. Holdout MAE and RMSE are numerically equal because each holdout contains one observation. Values are shown in USD billions where applicable.

| Company | Selected model | Selection MAPE | Naive selection MAPE | Holdout MAPE | Holdout MAE / RMSE |
| --- | --- | ---: | ---: | ---: | ---: |
| AAPL | Naive | 8.05% | 8.05% | 13.09% | $62.67B |
| MSFT | Average Growth | 2.68% | 12.52% | 2.91% | $9.64B |
| GOOGL | Linear Regression | 5.47% | 14.17% | 6.43% | $25.89B |
| AMZN | Linear Regression | 4.58% | 15.20% | 1.24% | $8.87B |
| META | Linear Regression | 6.04% | 16.43% | 13.53% | $27.19B |

Apple used the workspace's original Company Facts snapshot and filing-date cutoffs. The four peer results use the curated retrospective snapshots, so prior-year figures can reflect later revisions. Apple also uses retrospective evaluation on a clean checkout unless a Company Facts archive is supplied. The workstation shows realized one-year errors. These evaluation samples provide insufficient evidence for calibrated prediction intervals.

## Reproduction

Exact Windows startup and test commands are in the [README](../README.md). When a legitimate local contact is configured, capture live facts and reconcile the expanded baseline using the following commands.

```powershell
.\.venv\Scripts\python.exe -m src.sec_audit refresh
.\.venv\Scripts\python.exe -m src.sec_audit reconcile --captured
```


## Application checks

- The Python suite passed 33 tests and pip reported consistent installed dependencies.
- TypeScript checking, ESLint and the production Vite build passed.
- Chrome passed the production-preview smoke suite across all eight pages with desktop, tablet and mobile viewports.
- Direct FastAPI calls returned ten annual benchmark rows, three default forecast rows and nine preset scenario rows per company in snapshot mode.

[Desktop overview](screenshots/overview.png) · [Mobile overview](screenshots/overview-mobile.png) · [Revenue forecasting](screenshots/forecast.png) · [Data provenance](screenshots/provenance.png)

## Captured Company Facts reconciliation

The local captured reconciliation contains 277 comparisons. The exact reported-line match count is 270, the summed-line match count is six, the discrepancy count is one, and the missing extraction baseline count is zero. The six summed comparisons use four liability lines as the filing reference. These counts describe the reviewed sample, while current statement-field completeness measures how many fields are present.

The discrepancy is Meta's FY2022 capital expenditures. The capture gives USD 31,186 million and the 10-K cash flow statement shows USD 31,431 million in gross property and equipment purchases. The same filing shows USD 245 million of proceeds and a net-purchases figure of USD 31,186 million in the free cash flow reconciliation. The audit retains the USD 245 million difference because the two definitions answer different questions. [Meta FY2022 Form 10-K](https://www.sec.gov/Archives/edgar/data/1326801/000132680123000013/meta-20221231.htm)
