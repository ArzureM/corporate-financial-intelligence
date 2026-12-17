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
