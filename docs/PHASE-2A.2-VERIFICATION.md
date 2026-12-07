# CFIE v1.1 Phase 2A.2 verification

December 7, 2026 · Local verification against `develop/v1.1` baseline `ce43714`

## Performance findings

The warm issuer cache already avoided repeated SEC retrieval and extraction. The overview and annual statement endpoints still recalculated year-over-year growth on every request. Pandas copied the frame's filing provenance through each intermediate Series. In a 12-call cProfile sample, `deepcopy` accounted for 9.67 of 10.49 profiled seconds on overview and 4.01 of 4.29 seconds on income. Unprofiled handler averages were 173.0 ms for overview and 69.8 ms for income. Concurrent requests repeated that work.

- Warm directory lookup averaged approximately 0.001 ms and warm issuer retrieval 0.653 ms in the direct-call sample. A microbenchmark of the public admission and projection body guards with a stub endpoint averaged 0.013 ms, including fresh admission construction. The HTTP benchmark used the original local mode with public admission disabled.
- Pandas JSON conversion accounted for about 0.5–0.6 ms of profiled time per overview or income call. The five-company benchmark averaged 62.8 ms per unprofiled handler call. Its main-thread profile spent 0.54 of 0.56 seconds waiting on workers across 12 calls. That figure includes worker computation and startup.
- Quality averaged 48.2 ms per handler call. Most profiled time came from provenance copies during accounting checks and result assembly. Archived reconciliation export averaged 3.9 ms, with repeated CSV parsing accounting for 0.039 of 0.090 profiled seconds across 12 calls. The same file also fed the quality summary.

## Optimization and invalidation

- Annual growth uses the same calculation and period-adjacency rules on data frames without attached provenance. Benchmark row rendering uses the same approach. Accounting checks read filing evidence from the original frame and do arithmetic on a metadata-free view. Annual JSON and CSV share the statement calculation.
- Overview and annual statement JSON use a process-local LRU capped at 128 immutable response bodies and 64 KiB per body, or 8 MiB of payloads at capacity. Same-key requests share a calculation for cacheable bodies. Issuer CIK, normalized listing, load revision, endpoint, and applicable period, section, directory name and source labels belong to the key. The normalized source receives a new revision after an existing source refresh, including replacement filings or fallback. Overview keys also distinguish the transition from live to cached data. Each worker starts with an empty derived cache, so methodology changes in a new process also start with empty entries.
- Reconciliation retains one immutable parsed revision per fixed file set. File identity, size and timestamps detect replacement, edits and optional capture removal. A file changing during parsing is read again on the next request. Projection readiness uses the same revision-aware approach for its independent reference files.
- The original issuer cache, SEC request pacing, source expiry, public admission and projection restrictions remain in effect. An upstream filing becomes visible through the existing financial source refresh policy. The derived cache adds no extra freshness window. The benchmark retains the configured peer concurrency, with an inline path for one worker or one issuer.

## Warm offline benchmark

Run `python scripts/benchmark_workstation.py` from the repository with its existing Python environment. Before and after used one local Uvicorn worker, five persistent HTTP clients, curated snapshots, captures disabled, an empty disk cache, ten warmup requests per endpoint and 100 timed requests per endpoint in each of three rounds. The client consumed the complete HTTP response body. Memory is the Windows server process working set sampled after each batch and its peak to that point. The initial working sets were 108.58 MiB before and 108.88 MiB after. Host was Windows build 26300 on an Intel Core i7-1195G7 with eight logical processors and Python 3.11.9.

| Stage | Round | Endpoint | p50 ms | p95 ms | p99 ms | Requests/s | HTTP errors | RSS / peak MiB |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before | 1 | AAPL overview | 927.04 | 1179.85 | 1277.22 | 5.32 | 0 | 120.23 / 123.26 |
| Before | 1 | AAPL annual income | 388.90 | 499.41 | 514.18 | 13.19 | 0 | 120.28 / 123.26 |
| Before | 1 | Five-company benchmark | 256.62 | 346.14 | 428.94 | 19.09 | 0 | 125.65 / 127.48 |
| Before | 2 | AAPL overview | 937.12 | 1193.07 | 1302.04 | 5.26 | 0 | 122.82 / 127.48 |
| Before | 2 | AAPL annual income | 421.89 | 719.62 | 907.46 | 11.48 | 0 | 122.73 / 127.48 |
| Before | 2 | Five-company benchmark | 253.28 | 337.21 | 357.74 | 19.53 | 0 | 126.21 / 128.09 |
| Before | 3 | AAPL overview | 892.21 | 1248.82 | 1333.43 | 5.58 | 0 | 123.71 / 128.09 |
| Before | 3 | AAPL annual income | 334.16 | 443.03 | 519.38 | 15.43 | 0 | 123.76 / 128.09 |
| Before | 3 | Five-company benchmark | 250.38 | 321.59 | 355.76 | 20.26 | 0 | 127.09 / 128.69 |
| After | 1 | AAPL overview | 9.53 | 19.74 | 35.71 | 457.65 | 0 | 119.33 / 123.41 |
| After | 1 | AAPL annual income | 8.30 | 10.45 | 11.07 | 592.91 | 0 | 119.82 / 123.41 |
| After | 1 | Five-company benchmark | 166.22 | 215.37 | 244.38 | 29.17 | 0 | 126.95 / 128.36 |
| After | 2 | AAPL overview | 7.99 | 14.06 | 15.93 | 571.25 | 0 | 123.73 / 128.36 |
| After | 2 | AAPL annual income | 7.67 | 12.99 | 17.19 | 602.67 | 0 | 123.89 / 128.36 |
| After | 2 | Five-company benchmark | 172.43 | 253.94 | 304.31 | 27.45 | 0 | 124.27 / 129.59 |
| After | 3 | AAPL overview | 7.52 | 10.48 | 11.07 | 648.23 | 0 | 124.62 / 129.59 |
| After | 3 | AAPL annual income | 8.75 | 14.34 | 16.91 | 528.98 | 0 | 124.11 / 129.59 |
| After | 3 | Five-company benchmark | 173.54 | 239.78 | 253.74 | 27.95 | 0 | 124.61 / 129.64 |

Every after round met the 250/250/750 ms p95 targets. All 1,800 timed requests returned HTTP 200. The final peak working set was 0.95 MiB higher in the after run. These samples warmed a small set of response keys. They measure local offline performance and memory under this workload. Hosted cold starts, admission-limited public throughput and long-running worker memory require separate observations.

## Financial regression

- The complete Python suite passed 83 tests, including the three filing-anchored reference cases. All 405 FCFF model values matched the independent fixture within USD 0.01 across nine scenarios, five years and nine output fields. The sole warning was the existing Starlette/httpx test client deprecation.
- All 97 sampled offline HTTP responses across the five bundled issuers matched the baseline. JSON was compared by canonicalized value, CSV by bytes, and the HTTP status and download filename were checked. The comparison covered overview, ratios, forecasts, scenarios, readiness, period statements, quality, peer comparison, and reconciliation and research exports. Curated offline quarterly and TTM unavailable states were included. Synthetic filing fixtures in the Python suite exercised the actual quarterly and TTM calculations, filing lineage, and inapplicable and missing results.
- Cache tests exercised concurrent same-key computation, issuer isolation, annual section and period keys, JSON/CSV parity, source refresh, live-to-cached provenance, file replacement and removal, LRU eviction, and oversized responses.

## Modeling and research interface

- Missing opening amounts jump to their fields and open the overrides section. Missing annual assumptions jump to the next blank year for the selected scenario. Currency, percentage and source requirements appear by the controls. Validation associates input messages with fields and moves focus to the first affected field, including across scenarios.
- Calculation status announces progress and the number of completed scenarios. Recoverable failures keep the model draft available for retry. Provenance differentiates reported, derived, analyst, missing and explicit-zero values. The JSON export retains the existing response and methodology.
- The mobile calculation button stays within reach as the user scrolls the assumption form. Overflowing tables show directional cues and retain their leading label. Charts use line patterns and offer an expandable keyboard-accessible table of the underlying values in their actual units. Currency axes retain useful precision for small projections and constant series.

### Modeling screenshots

| Viewport | Before | After | Calculated example |
| --- | --- | --- | --- |
| 320 px | — | [Assumptions](phase-2a.2/modeling-after-320.png) | — |
| 390 px | [Assumptions](phase-2a.2/modeling-before-390.png) | [Assumptions](phase-2a.2/modeling-after-390.png) | [Result and exact chart values](phase-2a.2/modeling-result-390.png) |
| 820 px | — | [Assumptions](phase-2a.2/modeling-after-820.png) | — |
| 1440 px | [Assumptions](phase-2a.2/modeling-before-1440.png) | [Assumptions](phase-2a.2/modeling-after-1440.png) | [Result and exact chart values](phase-2a.2/modeling-result-1440.png) |

The result captures use synthetic analyst overrides. The Base scenario has USD 10 million FCFF. The unfilled Optimistic and Pessimistic scenarios show their unavailable state.

## Test and release limits

TypeScript, ESLint, the Vite production build, and Chrome regression passed. Chrome exercised nine workspaces across five issuers and six viewport widths. The analyst-assisted workflow passed at 320, 390, 820 and 1440 px. It checked keyboard navigation, automatic disclosure expansion, client-side source validation, server-side rate validation, focus recovery, a simulated 503 followed by a successful retry, exact chart values, and the JSON export's formulas, source and explicit zero.

Hosted deployment, live SEC retrieval, cross-browser regression, real-device touch or virtual keyboard behavior, and a screen-reader session were outside this verification. The public admission and source refresh rules were covered by local automated tests. Existing issuer eligibility and automated model coverage remain as described in [Phase 2A](PHASE-2A-VERIFICATION.md).

## Local implementation commits

| Commit | Message |
| --- | --- |
| `719ed5c` | `chore(perf): add reproducible offline API benchmark` |
| `3dacd07` | `perf(api): cache revisioned annual responses and filing reconciliation` |
| `5fc08c0` | `feat(ui): improve financial table and chart access` |
| `15c0b1f` | `fix(charts): keep constant currency series readable` |
| `0679f08` | `feat(modeling): guide analyst inputs and preserve drafts on retry` |
