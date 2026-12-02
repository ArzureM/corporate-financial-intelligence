# CFIE pre-publication audit

Audit date is December 1, 2026. This folder is a publication candidate copied from the local CFIE source tree. The original folder had no Git metadata. The approved frontend source and design were preserved.

## Security and scope

The local configuration file, virtual environments, raw Company Facts archives, generated reports, rollback ZIP, development screenshots, editor settings, and caches are excluded. Both the existing financial comparison baselines and the curated data are retained. The source, selected CSVs, and documentation were checked for private configuration values, common credential formats, and email patterns. The selected screenshots were reviewed as a contact sheet and checked for embedded PNG metadata. The scan is heuristic and does not establish that every possible secret is absent. Local artifacts are retained in the original folder.

The application is a loopback research tool. It has a read-only FastAPI API, finite company coverage, bounded history and forecast parameters, and explicit local CORS defaults. Unknown ticker and out-of-range parameter requests returned 404 and 422 respectively. The service has no authentication or public deployment protections. Use an approved public contact address if opting into live SEC requests.

The OSV batch lookup reported no advisory matches for 262 npm-lock and pinned Python package queries. A separate scan of the existing Python environment found nine advisory identifiers for its old setuptools 65.5.0 installation. Upgrade the tooling in any retained environment. The npm-specific advisory endpoint was unavailable through the configured proxy. An advisory lookup is a point-in-time check.

## Financial reconciliation

The historical capture observed 270 direct matches, six summed-line matches, and one difference. The independent CSV-baseline reproduction returned 52 direct matches, one summed-line match, and 52 missing extraction values, out of 105 rows.

The current extractor skips the identified Meta FY2022 net-purchases comparative from the FY2024 accession when selecting gross cash capex. Reprocessing the existing Meta capture selected $31.431 billion and verified that CFIE free cash flow equals operating cash flow less that amount. Earlier gross observations and their provenance are retained. The regression also verifies that no gross value is fabricated if only the net observation is present. The historic $245 million discrepancy remains documented.

## Publication layout

Keep core Python tools and dependency manifests at the root, with the API in `backend/`, financial engines in `src/`, React sources and the npm lockfile in `frontend/`, and tests in `tests/`. The compact `data/` and `reports/` inputs are needed for reproduction. Keep the filing references, methodology, and selected screenshots under `research/`.

Choose the repository's license and confirm rights to redistribute the selected assets before making a public repository. No Git repository, remote, release, or deployment was created.

## Verification results

- A new Python 3.11 venv installed the development requirements from checksum-verified PyPI wheels. Python passed 35 tests with one Starlette warning about the HTTPX test client.
- A clean npm install from the original package cache passed with 209 packages. TypeScript, ESLint, and the production build passed. Direct package access initially failed through the shell proxy.
- Chrome passed the existing regression suite against the production bundle with SEC live retrieval and local raw captures disabled. It covered eight views, five issuers, and six viewport widths. All five snapshot overview API requests returned HTTP 200. Live SEC retrieval and Streamlit browser interaction were outside this verification run.
- The publication bundle scan found no matching private .env values. The original source was not a Git repository, so there was no local Git history to scan.

## Dynamic SEC coverage verification

The official directory snapshot includes **10,358 tickers and 7,965 distinct CIKs**. Directory membership is independent of financial coverage. The original five company snapshots still work without internet access or private configuration.

Live HTTP requests to SEC Company Facts returned 200 for the 12 requested tickers and seven additional directory selections. Those payloads were processed locally and replayed through the app’s disk cache. Fifteen issuers supplied eligible annual USD US GAAP statements and met the current revenue-history requirement. The 15 cached issuers returned overview, provenance and forecast data on the local API. This run does not verify live retrieval with a user-supplied SEC identity.

| Result in the downloaded sample | Issuers |
| --- | --- |
| Extracted with all standard statement fields present in the last five available periods | COST, KO, NVDA, SHOP, TSLA, WMT |
| Extracted with missing or deliberately withheld standard fields in that window | BRK-B, CAT, CVX, F, JPM, O, UNH, V, VZ |
| Unsupported filing scope | ASML reports non-USD revenue. CNQ and SPOT use IFRS in the downloaded facts. The CIK currently mapped to XOM has quarterly facts and no eligible annual statements. |

This checks extraction and modeling eligibility, not independent accuracy. The archived reconciliation stays scoped to the original five companies and audited periods. No newly tested company is marked independently reconciled.

The deterministic tests verified single-request behavior for simultaneous GOOG and GOOGL requests, disk reuse after memory-cache reset, cache expiry, upstream failure, and stale fallback. Local HTTP sampling measured a 5 ms median directory search, 929 ms for the first NVIDIA overview reconstructed from disk, and 433 ms median for subsequent NVIDIA overviews during the replay run. These are local observations, not throughput or production guarantees.

The coverage implementation adds CIK-based storage, bounded on-demand fetching, and disclosure-based industry controls. It cannot reliably classify every issuer, reconstruct predecessor histories, translate IFRS, convert currencies, or produce industry-specific measures such as REIT FFO. See the [API and caching guide](research/dynamic-coverage.md) and [financial methodology](research/methodology.md).

Final regression pass: **44 Python tests passed** with one existing Starlette/HTTPX deprecation warning. TypeScript, ESLint, and the production build passed. Both Chromium runs passed the original eight-view, five-demo-company, six-width suite. The cached-data run also exercised all eight views for a newly selected NVIDIA issuer, watchlist persistence, and adding and removing a peer. The snapshot-only run verified that the directory still finds NVIDIA and that the UI explains why its filings are unavailable locally.

## December 2026 release validation

The current SEC ticker mapping assigns XOM to ExxonMobil Holdings Corporation (0002115436). Its Company Facts lacked eligible annual statements following the July 1, 2026 redomiciliation. The verified predecessor fallback recovered FY2025 annual data, using the original registrant CIK for provenance and the active CIK for selection. The separate 11-issuer annual reconciliation found 77 direct matches, nine reconstructed matches, zero numeric discrepancies, four missing extractions, and nine inapplicable comparisons. The four missing values are Caterpillar net income and shareholder equity, UnitedHealth shareholder equity, and Visa shareholder equity. Walmart liabilities now account for consolidated equity and separately reported redeemable noncontrolling interests. [Release comparison matrix](research/release-reconciliation.csv) · [Methodology](research/methodology.md#december-2026-release-reconciliation) · [SEC redomiciliation 8-K](https://www.sec.gov/Archives/edgar/data/34088/000119312526291986/d70995d8k.htm)

The official directory, Company Facts, and annual filing documents were retrieved separately from EDGAR. This candidate and shell had no configured SEC_USER_AGENT. Configured outbound ingestion was pending during that initial pass and was later verified for AMD. Local integration used the actual React build and FastAPI workstation with a replay transport for recorded SEC responses. Those results verify local processing and rendering independently of the external transport.

| Release check | Result |
| --- | --- |
| Python regression suite | 47 passed. Starlette emitted one TestClient deprecation warning. |
| TypeScript, ESLint and Vite production build | Passed. |
| Chrome browser regression | Passed against the built React preview and local FastAPI workstation. Covered the eight research pages, six viewport widths, dynamic search and keyboard navigation, watchlists, peers, exports, error recovery and offline-demo behavior. |
| Unsupported issuer samples | Recorded SPOT facts returned the IFRS exclusion, ASML returned the non-USD exclusion, and GOOG produced annual data as a second Alphabet share class. |
| Configured live SEC ingestion | Passed for AMD in the follow-up below. The initial release pass used recorded SEC responses. |
| Publication file check | A clean Git inclusion audit selected 76 paths. It excluded the environment file, raw replay data, caches, development builds, dependencies and the local reconciliation capture. The public example configuration and release comparison matrix were included. Credential pattern checks found no candidate matches, frontend build assets contained no SEC identity setting or replay identity, and the only email-pattern matches in candidate text were test fixtures. |

The regression suite covers request deduplication, share classes, TTL expiration, recovery from a simulated SEC outage, unsupported statements and forecast eligibility. The official directory snapshot contains 10,358 tickers across 7,965 issuer CIKs. The annual release extraction and independent filing comparison covered only the 11 listed issuers.

A focused Chrome run confirmed the XOM predecessor disclosure, listing and filing CIKs, and cached source label. It also held a Costco overview request open, confirmed the loading UI, and then selected and rendered previously uncached Walmart. The browser runs used recorded SEC responses.

### Configured live AMD follow-up

The original running workstation reported live SEC configuration and served five AMD annual periods. Its cache record and Quality response agreed on the December 1, 2026 retrieval time of 6:55:39 p.m. Eastern. The original terminal log was unavailable to the audit. A repeat using the same local configuration and an isolated empty cache verified the full ingestion path. The FastAPI log recorded the successful AMD fetch at 7:00:43 p.m. Eastern. The first overview response was live, the following Quality response was cached, and both matched the timestamp in the new disk record for CIK 0000002488. The sandboxed attempt returned 503; the same isolated check with approved SEC network access succeeded.

Both responses now identify SEC EDGAR Company Facts as the origin. Data Quality also identifies whether its own request used a fresh retrieval, cache or other fallback. The five fiscal closes from December 25, 2021 through December 27, 2025 have 100% statement field coverage and zero missing fields. The cached US GAAP dataset contains no standalone Liabilities tag. The displayed liabilities equal assets minus shareholder equity, so each accounting-equation check correctly remains unavailable. This follow-up did not add AMD to the independent reconciliation sample. [AMD FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)


The focused Chrome check confirmed the AMD header origin, cached delivery in Data Quality, the original retrieval timestamp and all five unavailable accounting checks. The Python suite (47 tests), TypeScript, ESLint and production build passed after the label change. The local environment file and AMD cache remain Git-excluded.

## v1.0.0 source release review

The license covers original CFIE code and documentation. SEC reuse terms support the release's ticker snapshot and factual data compilations. The selected screenshots show the application's own views of public issuer data and have no embedded PNG metadata. Dependency manifests reference upstream packages. Installed dependencies, build bundles and their third-party code are excluded. [Third-party notices](THIRD_PARTY_NOTICES.md)

The staged release scan checked every file for its role in the source release and reviewed the 16 screenshots. A heuristic scan of staged text found no private SEC identity, credential patterns, authenticated registry URLs, or personal email addresses. The only email matches were synthetic test addresses. The Git exclusions cover local environment files, runtime and development caches, raw captures, virtual environments, installed dependencies, generated bundles and development exports.
