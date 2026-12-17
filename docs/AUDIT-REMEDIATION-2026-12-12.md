# December 12 CFIE audit remediation

The evidence concerns local builds and controlled fixtures. A synthetic error established a reachable code path. It does not show whether anyone encountered that error on a hosted system. The release remains subject to owner approval and external verification.

The December 17 continuation closed the seven-command output isolation replay, sensitivity CSV verification and the 24 screenshot comparisons. The [audit traceability matrix](AUDIT-TRACEABILITY.md) carries all 20 recommendations and their evidence. The [development record](DEVELOPMENT-STATUS.md) records the current offline candidate and the remaining release gates.

## Provenance and baseline

The audit PDF and HTML contained the same 32 pages of review material. The evidence directory contained 24 PNGs. The canonical branch was `develop/v1.1` at `603fbb8` plus seven modified files and one untracked valuation view. The changes were parts of the same model handoff, UI, browser coverage and benchmark. They were inspected, saved separately and explicitly recorded as `80a8356` with the missing [Phase 2B note](PHASE-2B-VERIFICATION.md). No user work was reset or silently dropped. The initial isolated run passed 119 Python tests, the three frontend checks and Chrome smoke tests.

Four regression reproductions ran against that state before correcting their respective paths. Missing reason codes and missing metadata were also tested. The initial browser assertion intentionally failed with cached Apple revenue visible and no refresh alert.

## Mandatory data-integrity gate

### C3 · Issuer identity

- **Observation.** A temporary Apple-named file containing another CIK returned 200 and that issuer's synthetic financials. A contaminated in-memory entry also survived a label change.
- **Cause.** The capture path trusted its filename. Other paths independently resolved a directory symbol, an issuer, a historical archive and a response label.
- **Correction.** Check normalized, nonzero CIKs before accepting facts, cache entries and curated filing URLs. Keep the payload's financial identity separate from listing text. Reject invalid names and contradictory capture metadata. A stale directory cannot overwrite an existing mapping. Keep legacy CSVs without issuer evidence in the historical reconciliation tool only. Accept a separately verified, labeled fallback or return unavailability. The only predecessor exception permits CIK 0000034088 annual observations ending before July 1, 2026 for successor 0002115436. Its history and evidence are clipped at the same cutoff. No predecessor quarters are inferred.
- **Evidence.** [Identity tests](../tests/test_issuer_integrity.py) cover padded, absent, malformed and wrong identifiers, isolated cache corruption, cross-issuer concurrency, alternate symbols, a reassigned directory, historical comparisons, a mismatched transport and an incorrect archive URL. The direct curated benchmark entry point also checks its expected CIK.
- **Limits.** Agreement between identifiers is a consistency check. It cannot authenticate an intentionally falsified document whose identifiers all agree. Historical issuer continuity beyond the reviewed mapping requires filing research.

### C2 · Deterministic reconciliation

- **Observation.** Reversing two otherwise identical 105 and 205 revenue observations changed the annual API and CSV. Modeling had already withheld that pair. A conflicting quarter could disappear as a missing direct observation and be filled by a formula.
- **Cause.** Stable sorting let input order decide a tie. The period selector also used accession ordering to distinguish competing values.
- **Correction.** Filter by applicable industry concepts, required units, form, stock or duration, period and explicit consolidated scope. Exclude future evidence before ranking a forecast fold. Prefer the latest eligible filing date, established concept order and an amendment over its original on a same-day, same-concept tie. Accession numbers distinguish evidence. Only after the context and amount agree does a canonical order choose a representative for equal duplicates. Competing top values or incompatible annual reporting starts remain unavailable. A missing reported value caused by a conflict cannot be rebuilt as a substitute liability, gross profit or standalone quarter. Conflicted components withhold dependent four-quarter sums. The API, CSV, overview and quality evidence identify affected fields.
- **Evidence.** [Permutation tests](../tests/test_observation_conflicts.py) cover conflicting and equal duplicate amounts, different accessions, amendment dates, forecast vintages, scope, overlapping dates, competing units and YTD subtraction. Both permutations now produce null revenue and growth, a blank CSV amount and an explicit reason. The retained filing replays had no numeric or accession differences.
- **Limits.** Only reporting details present in the source can be tested. The engine does not infer segment equivalence or determine the legal cause of a restatement.

### C1 · Issuer and share-class policy

- **Observation.** GOOGM, GOOGN and METAM produced a synthetic per-share result although GOOG, GOOGL and META were restricted. The bridge still supported equity.
- **Cause.** UI and service each compared a short list of listing strings and permitted other spellings by default.
- **Correction.** One issuer policy now maps a reviewed CIK to an explicitly eligible listing and separately controls automatic use of a reported share count. Alphabet, Meta and Visa require economic share-class review regardless of ticker. Unreviewed listings receive no per-share result. The bridge can retain supported enterprise and common-equity calculations. Submitted share counts remain traceable as submitted inputs even when excluded from effective bridge evidence. The UI reads the service policy and reason code.
- **Evidence.** [API tests](../tests/test_share_eligibility.py) enumerate the 15 current directory listings of reviewed issuers, case and padding variants, unsupported aliases and direct requests. [Chrome tests](../frontend/eligibility-smoke.mjs) cover seven listings and two restricted model handoffs with deliberately outdated browser metadata. All nine independent DCF cases still pass.
- **Limits.** This policy supports the reviewed period-end common basis only. It grants no equivalence to other classes, depositary receipts, later capital changes or a future security master.

### C4 · Failed refreshes and expiry

- **Observation.** Advancing an open tab by 48 hours and forcing three 503 responses left $478.83B on screen without an alert or retry control.
- **Cause.** The 20-second reuse interval had no fallback limit. Failure handlers reused arbitrary prior results, and successful rendering suppressed the error. Server fallback could also extend a nearly expired result through a retry interval.
- **Correction.** Keep direct reuse at 20 seconds and cap browser retention at 24 hours or the earlier server cutoff. Discard negative ages. Check expiry on timers, focus and visibility changes. Recent fallback displays a warning, the prior successful browser response, age at failure and a keyboard retry. Expired data loses dependent actions. The source timeline distinguishes retrieval, latest filing evidence, cache creation, refresh attempt, sanitized failure and fallback. Offline archives have no invented live timestamp. A live failure does not create a new retrieval time. One-day server retention includes the last minute and applies across disk and memory. Failed requests without a usable source return an error and safe status headers. SEC pacing, upstream cooldown and public admission remain in place.
- **Evidence.** [Server tests](../tests/test_freshness.py) exercise successful, concurrent, timed-out, rate-limited, missing, offline, stale, recovered and expired outcomes. [Browser tests](../frontend/freshness-smoke.mjs) replay the original sequence, a two-minute retained result, clock reversal, passive expiry and individual failures and retries in each of the ten views.
- **Limits.** The latest source date describes the most recent selected annual filing evidence. A browser response time is distinct from SEC retrieval. A manual retry respects the server's retry window. No offline event establishes current SEC availability.


## Gate verification

The original four defects were reproduced and corrected. At `c5164c1` the complete isolated Python suite passed 162 tests with a Starlette TestClient deprecation warning. TypeScript, ESLint and Vite production build passed. Headless Chrome covered ten views, the five offline issuers, 320, 390, 820, 1024, 1280 and 1440 px, keyboard entry, error recovery, model and valuation exports, listing policy and the freshness suite. The full change set since the preserved baseline was reviewed, including the test fixtures, response cache keys and untracked evidence. Git whitespace checks passed.

The first post-fix peer benchmark missed the p95 budget in one round. Profiling attributed most handler time to repeated metadata column assignment and copying filing evidence. The existing bounded annual response cache now stores peer results per verified CIK, listing, load revision, years and source state. A synthetic cache test covers changes to listing, source, expiry, sample length and identity. Three repeated benchmark rounds then passed with worst p95 of 24.13 ms for overview, 22.35 ms for annual income and 125.42 ms for five peers. See [financial evidence](FINANCIAL-REGRESSION.md) for comparisons and limitations. This gate permits local high-priority work. It conveys no authorization to publish.

## High-priority gate

The candidate was built from Git tree `05107dbfff2797c4ee46bdd613731b0f40e341ce` using `git archive`. Only pinned dependency manifests and the isolated dependency installations existed in the destination before extraction. The manifests were checked against the archive. No working-tree source, untracked valuation module, capture, shared dependency link or private environment file was used. A fresh Python environment installed the binary distributions from `requirements-dev.txt`. The first sandboxed attempt had no usable package index. The permitted retry succeeded without changing the pins. The frontend used `npm ci --offline --ignore-scripts --no-fund --no-audit` with the existing package cache and installed 209 packages.

| Verification | Result |
| --- | --- |
| Runtime | Windows x64, Python 3.11.9, pip 24.0, Node 24.14.0, npm 11.9.0, Chrome channel through Playwright Core 1.65.1 |
| Backend | FastAPI 0.165.0, Uvicorn 0.55.0, Pydantic 2.14.4, pandas 3.1.2, NumPy 2.4.6, Requests 2.34.2, Streamlit 1.67.0, Plotly 7.2.0, python-dotenv 1.2.4 |
| Frontend | React and React DOM 19.3.1, Vite 8.4.0, TypeScript 6.0.3, ESLint 10.16.0, Recharts 3.11.3, Tailwind 4.3.5 |
| Backend verification | `pip check` clean. pytest 9.2.0 passed 180 tests in 61.71 seconds. Warnings concerned the OpenTelemetry logs import and Starlette's httpx 0.29.0 TestClient. The clean environment independently resolved transitive Python packages. |
| Financial verification | Archived pairs and Decimal regeneration passed. Separate replay in the canonical checkout used the five retained input hashes in [financial regression](FINANCIAL-REGRESSION.md) and reproduced the same counts. |
| Build and package | Type check, ESLint, 629-module production build, relative links and three existing heading fragments passed. The root index script was 61.90 kB before compression and the separately loaded plot was 448.79 kB. |
| Browser | Formatting and nine Chrome suites passed on the production preview. Ten views, five offline companies, six widths, draft transitions, hidden-field corrections, stalled and failed imports, time-shifted refreshes, two tabs and revision-checked downloads were exercised. No live SEC calls were required. |
| Focus and layout | On the controlled 1440 px delayed/failed chart run, summed unexpected layout shifts were 0.0155. The added peer field border measured 4.20:1. Tested keyboard outlines measured 6.51:1 on light surfaces and 6.98:1 in the header. The six-line chart used distinct dash patterns. These are selected checks only. |
| External limits | The verification workflow is local and has no publishing step. A hosted runner, real screen reader, physical touch device, authorized staging, proxy logs and rollback have yet to be verified. |

Reproduce from a fresh extracted tree with the setup steps in the [README](../README.md). Keep the API URL unset at build time. After the production build run `python -m scripts.check_browser`. The harness runs an ephemeral API and Vite preview with five annual snapshots on the loopback interface. Run the two benchmark commands separately from the test suites.

All eight high-priority items passed their local checks at `2e41194`. The [traceability matrix](AUDIT-TRACEABILITY.md) identifies the changes and the unresolved external checks. The [individual rounds](PERFORMANCE-ROUNDS.csv) include the first slower critical run. At the high-priority gate the worst warm p95 was 30.80 ms for overview, 36.82 ms for annual income, 200.63 ms for peers and 374.48 ms for the supplementary 11 × 11 sensitivity test. All 1,200 measured requests succeeded.
