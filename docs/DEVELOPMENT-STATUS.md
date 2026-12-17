# CFIE v1.1 local development record

Work is on `develop/v1.1` in the canonical Phase 1A checkout. The review date is December 12, 2026. Local commits only. There has been no release, push, merge, tag, deployment, paid data access or production infrastructure change.

## Starting point

The audited checkout was at `603fbb8`, with seven edited files and a new valuation view. All eight files formed a consistent Phase 2B implementation on top of the committed calculator and tests. A separate byte-for-byte working copy was retained before any change. The preserved implementation and verification note are in `80a8356`. The initial suite had 119 passes and one Starlette TestClient deprecation warning. The TypeScript, ESLint, Vite and Chrome exercises passed. See [Phase 2B verification](PHASE-2B-VERIFICATION.md).

The original December 3 roadmap is a proposal and predates the current engine. This work follows the December 12 implementation directive and the complete 32-page audit, including all 24 supplied PNGs. No separate master instruction file was present in the project tree. External actions remain subject to explicit owner approval.

## Milestones

| Milestone | Local evidence | Result |
| --- | --- | --- |
| C3 issuer integrity | `b4d44d8`, issuer and cache regressions | 139 tests passed with the two pending red test files excluded |
| C2 filing precedence | `9522a93`, filing permutations and conflict propagation | 147 passed with the pending listing tests excluded |
| C1 per-share eligibility | `af1fb09`, API enumeration and Chrome listing checks | All 15 directory listings of reviewed issuers checked. The two restricted alternate listings tested through the modeling handoff retain the equity bridge |
| C4 refresh transparency | Source timeline, request hook and original clock-shift reproduction | 160 Python tests passed. Chrome verified recent fallback, expired data, clock reversal and retry |

## Working conventions

Start checks with a separate temporary cache, SEC credentials unset, snapshots enabled, captures disabled and public mode off. Use only synthetic assumptions and explicitly selected local filing captures for verification. Validate the browser against loopback services. Avoid changing the earlier checkout or importing its configuration. An archived matrix comparison and a replay of extraction against the retained raw filings are different evidence. Record both denominators.

The mandatory local gate passed at `c5164c1` with 162 Python tests, the full financial replay available locally, browser tests and all warm p95 targets after `38dffcc`. [Gate record](AUDIT-REMEDIATION-2026-12-12.md). The December 14 continuation added typed, privacy-limited model submissions (H4, `66ca4e0`), source revisions (H8, `87069bb`), tab-local drafts (H1, `5b728ad`), precision (H2, `3a64c3f`), field-level validation (H5, `93a5eba`), independent chart recovery (H3, `8c60cf1`) and peer control fixes (H7, `de1d856`). The H6 clean installation check includes the verification workflow, release instructions, tracked links and the offline production preview. Verify that candidate before advancing to medium and optional items or roadmap expansion. Preserve the blocker for all external release actions.

The clean high-priority gate passed at `2e41194`. Verified 180 Python tests, nine Chrome suites against the built frontend, the financial references and the performance budgets. The independent capture replay and the clean tracked matrix check are separate. Continue with M1–M6, O1–O2, gated offline roadmap work and release assessment.

## December 17 continuation

Verified a clean starting checkout at `76ad126`. The off-year TTM test was already in pytest. Closed CLI isolation and sensitivity CSV and captured all 24 audit pairs. See the [traceability matrix](AUDIT-TRACEABILITY.md). At the audit checkpoint, 209 Python tests passed with one Starlette deprecation warning. TypeScript, ESLint, Vite production build, the frontend format checks and all 12 Chrome suites passed. Chrome exercised all ten workspaces for five bundled issuers and at 320, 390, 820, 1024, 1280 and 1440 px.

Replay of the five retained Company Facts files from the separate data directory matched 277 annual and 96 Phase 1A quarterly observations. The same replay matched 18 Phase 1B annual, five quarterly and five TTM observations, and retained nine expected annual omissions. The tracked archive independently checks 194 applicable annual matches out of 308, plus 27/30 each for quarter and TTM. Three Decimal valuation references regenerated identically. Existing scope and missing data classifications remain in the [financial regression evidence](FINANCIAL-REGRESSION.md).

The single-worker offline benchmark used three rounds, five concurrent callers and 100 measured requests per route after warmup. All 900 returned 200. The worst p95 across rounds was 31.69 ms for overview, 19.61 ms for annual income and 105.11 ms for the five-company benchmark. The respective throughput ranges were 276–388, 472–645 and 88–131 requests per second. The process peaked at 128.57 MiB RSS.

## Downstream local candidate

- [Market research](MARKET-RESEARCH.md) implements an analyst-file contract for point-in-time quote and shares, market equity, enterprise value, peer multiples and adjusted monthly beta. The calculation rejects duplicate and subject issuers, includes per-multiple coverage and uses at least three distinct peers. A same-day share count published after the quoted close is ineligible.
- [Annual research](ANNUAL-RESEARCH.md) implements sourced DuPont, ROIC, liquidity, coverage, leverage and health scoring. These use analyst-checked inputs and synthetic numerical verification. The browser Reports view accepts a matching local report, marks it analyst-assisted and carries the complete file into the versioned JSON export. Annual statement common-size and YoY CSVs retain the displayed percentages. Benchmark screens the selected issuers and uses the same qualifying subset for its table and chart.
- Forecast and backtest responses now declare and validate the existing wire fields, including nullable values and split evaluation samples. The legacy routes and public calculation policy were preserved.
- Full offline Chrome verification passed all 12 suites and the format checks with the final workstation build. New browser checks verified matched and mismatched report imports, exact peer thresholds, revision-pinned analysis and research exports, and sensitivity CSV parity. The keyboard and layout evidence covers six viewport widths. A live assistive-technology evaluation remains open.
- Dependency compatibility passed `pip check`. `npm audit --audit-level=high` reported zero vulnerabilities. An authorized OSV query returned no advisories for all 22 installed Windows production dependency versions. The earlier sandbox queries failed through the proxy. Target-host dependency resolution and the hosted security gate remain in the [release procedure](RELEASE-READINESS.md).
- Final offline timings passed all budgets. Worst p95 was 22.48 ms for overview, 13.48 ms for annual income, 61.65 ms for five peers, and 116.82 ms for valuation with a 121-cell grid. All 1,200 requests returned 200. Peak RSS was 128.55 MiB. See [raw rounds](PERFORMANCE-ROUNDS.csv).

The [current roadmap](V1.1-ROADMAP.md) carries the implementation states and gaps forward. The local candidate uses analyst input where audited automatic capture or an approved market provider is absent. No remote push, merge, tag, deployment, purchase or production infrastructure change occurred.

### Tracked-source release check

An archive of commit `a0ffda2` passed all 219 Python tests using the installed pinned development environment, with one Starlette TestClient deprecation warning. The archive also passed the tracked financial-reference verification. The raw capture replay used the separate originals and reproduced the earlier counts. A fresh frontend install from the package lock cache passed ESLint, TypeScript and the production build.

Unscoped Tailwind class discovery generated 61.72 kB of CSS from the archive, compared with 21.01 kB in the checkout. Class discovery now covers the frontend source directory and entry HTML explicitly. Both environments built a 20.99 kB stylesheet, and all nine production artifacts had identical SHA-256 digests. [Tailwind source configuration](https://tailwindcss.com/docs/detecting-classes-in-source-files)

The rebuilt archive passed the full offline Chrome runner with the scoped stylesheet. It verified all 12 suites, including the ten-workspace sweep, keyboard and touch workflows, refresh and source revisions, and parity across the valuation, statement and research exports.
