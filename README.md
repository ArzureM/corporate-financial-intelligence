# Corporate Financial Intelligence Engine

## Live Demo

[Launch CFIE](https://cfie.vercel.app/)

This link refers to the earlier release. The v1.1 candidate and the verification results below are local. See the [development record](docs/DEVELOPMENT-STATUS.md).

CFIE v1.0.0 is a local financial research workstation. It brings annual statements, filing provenance, peer comparisons, and revenue models into one interface. The bundled December 2026 SEC EDGAR directory contains **10,358 ticker records across 7,965 issuer CIKs**. Financial coverage depends on eligible annual filings and available tags. Five issuers have curated offline examples.

![Company overview](research/screenshots/overview.png)

[Mobile overview](research/screenshots/overview-mobile.png) · [Financial statements](research/screenshots/statements.png) · [Forecast](research/screenshots/forecast.png) · [Provenance](research/screenshots/provenance.png)

## Features and architecture

The React and TypeScript frontend uses Vite, Tailwind CSS, and Recharts. It calls the FastAPI workstation in `backend/workstation.py` through Vite’s local API proxy. The service uses pandas and NumPy analytics from `src/`. Those modules also support the command-line tools and Streamlit dashboard.

The API resolves a ticker to a CIK, checks the local cache, and fetches SEC Company Facts on demand when SEC access is configured. The financial engine extracts eligible annual observations before the API returns statements, analytics, and provenance. The offline examples use bundled CSV snapshots.

- SEC company search by name or ticker, on-demand filings, issuer-deduplicated watchlists, and custom benchmark groups.
- Annual income, balance sheet, and cash flow statements with period comparisons and CSV export.
- Historical ratios, peer benchmarking, deterministic commentary, and data provenance.
- Revenue forecasts, actual-versus-predicted comparisons, and growth and margin scenarios.
- Printable reports and an audit view for statement coverage and filing reconciliation.

### v1.1 development milestones

| Phase | Local development status | Verification |
| --- | --- | --- |
| 1B.1 | Filing reconciliation and issuer readiness screen | [Coverage audit](docs/PHASE-1B-COVERAGE-AUDIT.md) |
| 2A | Three-scenario operating models with one to five years of unlevered FCFF | [Model verification](docs/PHASE-2A-VERIFICATION.md) |
| 2A.2 | Warm API caching, responsive tables and recoverable model inputs | [Performance and UX verification](docs/PHASE-2A.2-VERIFICATION.md) |
| 2B | Corporate DCF, market-weighted WACC, equity reconciliation and sensitivity in the tenth workspace | [Valuation verification](docs/PHASE-2B-VERIFICATION.md) |

## Financial methodology

Annual consolidated US GAAP facts are selected in USD from SEC filings by tag, period, and filing date. Missing data is kept missing. Ratios guard against invalid denominators. Free cash flow is operating cash flow less cash capex, and can differ from an issuer’s published measure. See the [financial methodology](research/methodology.md).

The frozen captured reconciliation recorded **270 direct matches, six matches to sums of filing lines, and one difference across 277 comparisons**. Meta FY2022 gross purchases were **$31.431 billion**. A later comparative tagged as purchases used the **$31.186 billion net amount**, a difference of **$245 million**. The current extractor skips that specific comparative and uses available gross observations. The historical audit preserves the original difference. The separate CSV-baseline comparison reproduces 52 direct matches, one summed-line match, and 52 missing extraction values across 105 rows. [Filing verification](research/pipeline-verification.md) · [Meta FY2022 Form 10-K](https://www.sec.gov/Archives/edgar/data/1326801/000132680123000013/meta-20221231.htm)

## Forecasting methodology

The engine compares four revenue models with expanding-window backtests and holds out the final period when enough observations are available. It uses filing-date-aware data where source history permits. Scenario projections apply stated growth and margin assumptions. See the [forecast methodology and limitations](research/methodology.md).

## Installation and offline use

Use Python 3.11+ and Node.js 24 LTS. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe -m uvicorn backend.workstation:app --host 127.0.0.1 --port 8010
```

In a second terminal, run `npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --strictPort` and open http://127.0.0.1:5173. The bundled SEC directory and five curated CSV snapshots work without a private configuration file. To enable live retrieval, set `SEC_USER_AGENT` in the API process or copy `.env.example` to `.env`, set the organization and public contact email locally, then append `--env-file .env` to the Uvicorn command. The identity is used only on the server. For snapshot-only testing, omit the identity and use an empty `CFI_CACHE_DIR` with `CFI_ALLOW_CAPTURES=0`. Snapshot fallback is enabled by default. See the [directory, cache, and API guide](research/dynamic-coverage.md). Interactive API docs are available at http://127.0.0.1:8010/docs.

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:browser
```

For all browser checks, first build with `VITE_API_BASE_URL` unset. Then run `python -m scripts.check_browser` using the project environment from the root. This starts a temporary loopback API and production preview, runs the precision checks and each browser suite against isolated snapshots, and shuts down both services. Run `python -m scripts.verify_financials` to compare the tracked reference matrices. The [verification workflow](.github/workflows/verify.yml) also runs these steps on a clean checkout.

The single `test:browser` suite requires both local servers and Chrome. With NVDA already in the application’s disk cache, set `CFI_BROWSER_DYNAMIC_DATA=1` to exercise the dynamic watchlist and peer flows. The default browser suite expects NVDA to be searchable but unavailable offline. Set `CFI_BROWSER_CHANNEL=msedge` for Edge. To reproduce the archived extraction comparison, run `python -m src.sec_audit reconcile` in the virtual environment. The command uses the retained Apple and benchmark baseline CSVs.

## Deployment preparation

The repository includes a Vercel configuration for the React app and separate Render Blueprints for Free and paid hosting. The free option uses disposable caches and keeps the five bundled snapshots available during SEC outages. Vercel uses `VITE_API_BASE_URL` for the public API origin. Render keeps the SEC identity server-side and enables an exact CORS allowlist and bounded public request processing. [Deployment setup, verification, and costs](DEPLOYMENT.md)

## Data sources and limitations

- [SEC Company Facts API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) and linked company filings in the [filing reference](research/filing_reference.csv). The compact [Apple archive](research/apple_annual_facts.csv) supplies additional offline coverage.
- Snapshot coverage varies by metric and fiscal period. Comparative columns can reflect revisions, so snapshot backtests are retrospective. Terminal holdouts can contain only one period.
- Local development binds to loopback. The public API provides unauthenticated GET resources and bounded stateless POST calculations for projections, valuation and custom scenarios. Avoid confidential inputs. [Request and privacy limits](DEPLOYMENT.md#calculation-requests-and-revisions). See the deployment guide for the limits of public-mode CORS and throttling.
- Raw SEC captures, runtime caches, private environment files, generated reports, and development screenshots are local artifacts. The checked-in ticker directory is a reference snapshot from the official SEC mapping. The included screenshots show representative application views from a prior captured-data run.

The December 2026 release audit independently checked a single annual filing for each of **11 issuers**, including ExxonMobil’s verified predecessor. Of 90 applicable metric slots, the engine extracted 86 comparable values. Seventy-seven matched direct filing lines and nine matched reconstructed filing values. Four were missing, and all 86 extracted values agreed with the references for this sample. Nine more slots were inapplicable. This audit is separate from the earlier 277 comparisons. Statement field coverage measures whether values are present, including derived fields. It does not measure independent financial accuracy. [Release comparison matrix](research/release-reconciliation.csv) · [Comparison methodology](research/methodology.md#december-2026-release-reconciliation)

### Verified live AMD ingestion

On December 1, 2026, the local workstation fetched AMD (CIK 0000002488) directly from SEC EDGAR using the existing local server configuration. The first request on an empty cache recorded a retrieval at 7:00:43 p.m. Eastern. The next request used the cache with the same timestamp. The header identifies the financial data origin, and Data Quality shows how its response was served. AMD's five displayed annual periods had 100% statement field coverage, including derived liabilities. All five accounting-equation checks remain unavailable because the SEC Company Facts payload supplies no standalone total-liabilities fact. Reusing assets minus equity as an independent input would make that check circular. [Publication audit](PUBLICATION-AUDIT.md) · [AMD FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)

## License

Original CFIE code and documentation are available under the MIT license. The separate notices describe SEC data, screenshots, and third-party dependency terms. [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Changelog](CHANGELOG.md)

Routine extraction and analysis commands write under `generated/data` and `generated/reports`. Set `CFI_OUTPUT_DIR` to choose another output root. The commands reject paths into a checkout's reference directories. `inspect_tags.py` writes to the terminal.

For sourced offline quotes, capitalization, beta and comparable valuations, see [local market research](docs/MARKET-RESEARCH.md).
For sourced DuPont, capital efficiency, debt ratios and annual financial health, see [annual research](docs/ANNUAL-RESEARCH.md).

See the [v1.1 roadmap](docs/V1.1-ROADMAP.md) and [release verification procedure](docs/RELEASE-READINESS.md) for capability status and staging gates.
