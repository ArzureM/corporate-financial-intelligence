# SEC directory and dynamic coverage

The checked-in `data/sec-tickers.json` is an SEC [ticker mapping](https://www.sec.gov/files/company_tickers.json) snapshot retrieved December 1, 2026. It has 10,358 eligible ticker records and 7,965 distinct CIKs. Different share classes stay searchable. The watchlist and benchmarks treat one CIK as one issuer. Search ranks exact tickers, ticker prefixes, name prefixes, then partial matches. An empty query returns the five original demo entries.

## API

| Endpoint | Behavior |
| --- | --- |
| `GET /api/companies/search?q=visa&limit=12` | Ranked directory results with ticker, name, and ten-digit CIK. Limit 1–50. |
| `GET /api/companies` | Demo entries when no query is supplied. Also accepts search queries. |
| `GET /api/directory` | Ticker count, distinct CIK count, and configured peer limit. |
| `GET /api/company/{ticker}` | Directory identity without ingesting financial data. |
| `GET /api/company/{ticker}/overview` | On-demand financial data, retrieval source, industry profile, and CIK. |
| `GET /api/benchmark?tickers=NVDA,COST&years=5` | Issuer-deduplicated rows. Unavailable issuers retain an explanatory row. |
| `GET /api/company/{ticker}/validation` | Coverage, accounting checks, fact provenance, and availability of original-sample reconciliation. |

Other statement, ratio, forecast, scenario, insight, and export routes retain their existing paths. Unknown tickers return 404, unsupported filing scope or insufficient modeling history returns 422, and unavailable local or upstream data returns 503. Validated tickers resolve through the directory to numeric CIKs. Users cannot supply an upstream URL. The application uses fixed SEC destinations with redirects disabled. Start Uvicorn and Vite on loopback unless you have reviewed deployment controls.

## Local caching

- `CFI_CACHE_DIR` defaults to the ignored `.cfi-cache/` directory. The runtime uses the bundled directory or a previously saved mapping immediately, and refreshes the mapping in the background when requested after expiry. `CFI_DIRECTORY_TTL` defaults to 86,400 seconds. Refresh requires a locally configured `SEC_USER_AGENT`.
- Company Facts are fetched on selection or another requested financial route. The process caps concurrent SEC facts downloads at four and spaces SEC request starts at least 250 ms apart across the directory and facts calls. The client retains bounded retry, connection/read timeouts, and cooldown after upstream denials or throttling.
- Successful raw Company Facts are cached atomically by validated CIK. Financial results are cached in memory for up to 128 issuers. Per-CIK coordination deduplicates misses across share classes in one process. `CFI_CACHE_TTL` defaults to 3,600 seconds. Supported saved facts can serve as stale data for up to 24 hours from capture after upstream failure or without SEC configuration, or for a longer explicitly configured fresh TTL.
- `CFI_MAX_PEERS` defaults to 8 and is capped at 16. The API rejects selections above the configured cap. The original five offline demos remain available without internet or private configuration. Discovering another company offline does not imply that filings are cached.
- Rates and in-flight coordination are per process. Cache files beyond their usable age are ignored and can be cleared locally when the server is stopped. The application does not prefetch all company facts.

## Verified issuer succession

The SEC ticker directory resolves XOM to ExxonMobil Holdings Corporation (CIK 0002115436). The current issuer completed a redomiciliation on July 1, 2026 and its available Company Facts contained no eligible annual statements at the release check. The engine tries the current CIK first and, when it has no eligible annual data, uses Exxon Mobil Corporation (CIK 0000034088) annual facts with fiscal periods ending before the succession. Search and watchlists retain the current listing CIK. The validation API returns the filing CIK in `cik`, the directory CIK in `listing_cik`, and the registered source under `predecessor` when applicable. The cache timestamp is the retrieval time. [SEC redomiciliation 8-K](https://www.sec.gov/Archives/edgar/data/34088/000119312526291986/d70995d8k.htm) · [Successor 10-Q basis of presentation](https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/R9.htm)
