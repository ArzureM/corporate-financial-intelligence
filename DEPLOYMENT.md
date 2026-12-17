# CFIE deployment on Render and Vercel

Use one Render instance and one Uvicorn worker. Vercel serves the static frontend over HTTPS. Browsers send JSON requests and CSV downloads directly to the Render API. The deployed app uses the same financial engine and bundled offline examples as the local workstation.

## Free option · Render Free and Vercel Hobby

This option targets **US$0/month** within the providers' included quotas and eligibility. Choose a Render **Free** web service and a Vercel **Hobby** project for eligible personal, non-commercial use. Use the included provider subdomains. Render Free has 512 MB RAM and shares 750 free instance hours per workspace each month. Render may suspend services that exhaust free hours or produce unusually high outbound traffic, including API requests. Review the dashboard plan and usage settings before confirming either service. [Render free service limits](https://render.com/docs/free) · [Vercel Hobby eligibility](https://vercel.com/docs/plans/hobby)

In Render choose **New → Blueprint**, connect the approved repository branch, and set **Blueprint Path** to `render.free.yaml`. Review the plan before applying. Alternatively, choose **New → Web Service** and enter the settings below. [Render Blueprint setup](https://render.com/docs/infrastructure-as-code)

| Render dashboard setting | Free value |
| --- | --- |
| Root directory | Repository root (leave blank) |
| Runtime and instance type | Python, Free |
| Build command | `python -m pip install -r requirements-production.txt` |
| Start command | `python -m backend.serve` |
| Health check | `/api/health` |
| Instance count and auto-deploy | One, Off |
| Persistent disk | None |

| Render environment variable | Free value |
| --- | --- |
| `PYTHON_VERSION` | `3.11.18` |
| `PORT` | Leave unset in the dashboard. Render supplies it. |
| `CFI_PUBLIC` | `1` |
| `CFI_CORS_ORIGINS` | The exact Vercel HTTPS origin, without a trailing slash |
| `SEC_USER_AGENT` | Optional. Leave unset for a five-company offline demo, or set it in the Render dashboard for live access using an approved public contact. |
| `CFI_ALLOW_SNAPSHOTS` / `CFI_ALLOW_CAPTURES` | `1` / `0` |
| `CFI_PREFER_SNAPSHOTS` | `1`. For the five bundled issuers, a fresh retained SEC record still wins. On a cache miss, use the bundled data before attempting live SEC retrieval. |
| `CFI_CACHE_DIR` | `/tmp/cfie-cache` |
| `CFI_CACHE_TTL` / `CFI_FACTS_CACHE_MIB` / `CFI_MEMORY_CACHE_ENTRIES` | `10800` seconds / `64` MiB / `24` entries |
| `CFI_MAX_PEERS` / `CFI_PEER_WORKERS` / `CFI_SEC_CONCURRENCY` | `5` / `1` / `1` |
| `CFI_PUBLIC_RATE` / `CFI_PUBLIC_BURST` / `CFI_PUBLIC_CONCURRENCY` | `90` request units per minute / `24` burst units / `5` concurrent requests |
| `OPENBLAS_NUM_THREADS` / `OMP_NUM_THREADS` | `1` / `1` |

In Vercel create a **Hobby** project with the [shared frontend settings](#vercel-frontend-for-both-options). Set production `VITE_API_BASE_URL` to the free Render service's HTTPS origin. Then set Render's `CFI_CORS_ORIGINS` to the final Hobby project's HTTPS origin.

Render Free can spin down after 15 idle minutes and take about a minute to wake. The hosted frontend allows up to 80 seconds for the request and offers an overview retry if the service is still unavailable. The runtime cache is disposable. After sleep, restart or redeploy, an uncached live company has to be fetched again. AAPL, MSFT, GOOGL, AMZN and META are read from bundled snapshots if live access and retained data are unavailable. Other uncached issuers remain searchable and return an unavailable response when the SEC cannot be reached. This profile limits parallel SEC facts retrieval, serializes peer loads and retains the existing SEC request pacing and cooldown. Live coverage remains subject to SEC availability and Render's free resource limits. [Render Free filesystem and wake behavior](https://render.com/docs/free)

The frontend starts with the active company's overview and limits in-flight JSON requests to two per tab. It loads directory metadata on demand and defers supplemental overview requests. Transient 429 and 503 responses can be retried twice, respecting the server's retry delay within the overall timeout. On a failed refresh, an unexpired response for the same request can reappear with a warning, its age and a retry control. Keep the Free profile's existing rate and concurrency settings. For an existing manually configured service, add `CFI_PREFER_SNAPSHOTS=1` when deploying the fix to enable the bundled-issuer fast path.

## Paid option · Render Standard with persistent cache

After the deployment changes are approved and available in the hosting branch, import the repository as a Blueprint using the root [render.yaml](render.yaml). The Blueprint disables automatic redeploys and selects Standard compute with 2 GB of RAM and a 1 GB persistent disk. If configuring a web service manually, use the same settings.

| Setting | Value |
| --- | --- |
| Root directory | Repository root (leave blank) |
| Runtime | Python |
| Build command | `python -m pip install -r requirements-production.txt` |
| Start command | `python -m backend.serve` |
| Health check | `/api/health` |
| Instances and workers | One of each |
| Disk mount | `/var/data/cfie` |

| Render environment variable | Value |
| --- | --- |
| `PYTHON_VERSION` | `3.11.18` in the Blueprint |
| `PORT` | Provided by Render. The launcher defaults to 10000 in public mode. |
| `CFI_PUBLIC` | `1` |
| `CFI_ALLOW_CAPTURES` | `0` for the hosted service. Bundled offline snapshots and the normal runtime cache remain available. |
| `CFI_CORS_ORIGINS` | Comma-separated exact HTTPS frontend origins, for example `https://cfie.example.com`. Omit paths, wildcards and trailing slashes. An empty allowlist grants no cross-origin browser access. |
| `SEC_USER_AGENT` | Server-side SEC identity in the form of an organization name followed by an approved public contact email. Supply it through the Render dashboard. |
| `CFI_CACHE_DIR` | `/var/data/cfie/cache` |
| `CFI_PUBLIC_RATE`, `CFI_PUBLIC_BURST`, `CFI_PUBLIC_CONCURRENCY` | Optional process-wide budget, burst and in-flight requests. Defaults are 240 units per minute, 60 burst units, and 8 in flight. Benchmark requests cost four units. |
| `CFI_FACTS_CACHE_MIB` | Optional disk budget for stored Company Facts. Defaults to 256 MiB with oldest files evicted first. Leave disk headroom for atomic writes. |

The launcher binds to `0.0.0.0` only in public mode. Local startup defaults to `127.0.0.1:8010`. Public mode disables the OpenAPI schema, Swagger, and ReDoc. The older `backend.api` module is outside the production entry point. The health check returns only operational status and makes no SEC request. Public Uvicorn access logs are disabled. Configuration errors and upstream restarts can still produce provider-level logs.

### Direct Uvicorn start command on Render

If a Render service already starts with `python -m uvicorn backend.workstation:app --host 0.0.0.0 --port $PORT`, the imported app still applies the public request budget and concurrency limit, validates requests, and disables API documentation when `CFI_PUBLIC=1`. Binding to `0.0.0.0` alone does not enable public mode. Set `CFI_CORS_ORIGINS` to the exact allowed Vercel HTTPS origin. The SEC client's pacing, retries, cooldown, and per-issuer deduplication work with either entry point. `SEC_USER_AGENT` is required only for live SEC requests.

The bare command leaves out the launcher's explicit one-worker setting, 48-connection-or-task Uvicorn cap, disabled access logs, and disabled proxy-header processing. To keep the direct command with the same container-level controls, use:

```sh
python -m uvicorn backend.workstation:app --host 0.0.0.0 --port "$PORT" --workers 1 --limit-concurrency 48 --no-access-log --no-proxy-headers --timeout-keep-alive 5
```

Keep one Render instance as well. The budgets and SEC request coordination are per process. If retaining the bare command, set `WEB_CONCURRENCY=1` so Uvicorn does not inherit a larger worker count. The two checked-in Blueprints use `python -m backend.serve`, which sets these controls explicitly and preserves local loopback defaults. [Uvicorn settings](https://www.uvicorn.org/settings/)

The disk stores the ticker directory and reusable Company Facts. Cache misses are recoverable from the SEC. Request deduplication, the in-memory cache, and SEC pacing are process-local. Stale data remains subject to age limits and disk eviction. A free or diskless service can lose its cache on restart or redeploy, and free instances can take about a minute to wake after idle. The bundled directory and five offline examples ship with the backend. [Render persistent disks](https://render.com/docs/disks) · [Render free service behavior](https://render.com/docs/free)

## Vercel frontend for both options

Import the same repository into Vercel and configure the project below. Use the final Vercel or custom production origin in the Render allowlist. Add a stable test origin explicitly if a preview needs access to the API.

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Framework preset | Vite |
| Node.js version | 24.x |
| Install command | `npm ci` |
| Build command | `npm run build` |
| Output directory | `dist` |
| `VITE_API_BASE_URL` | Render HTTPS origin, for example `https://cfie-api.example.com`. Omit `/api`. |

Vite embeds `VITE_API_BASE_URL` at build time. Set it for each enabled Vercel environment and rebuild after any change. Keep Vercel system environment variables enabled so the build checks for a valid HTTPS origin. The frontend example lists only public configuration. Keep `SEC_USER_AGENT` and all credentials on the server. For local development, leave `VITE_API_BASE_URL` empty so Vite proxies relative `/api` requests, or change the loopback proxy destination using `CFI_API_ORIGIN`. [Vite deployment on Vercel](https://vercel.com/docs/frameworks/frontend/vite) · [Vercel system variables](https://vercel.com/docs/environment-variables/system-environment-variables)

## Calculation requests and revisions

Use the workstation entry point. Keep one instance and one worker until process-wide admission, filing refresh, cache invalidation, SEC pacing and cooldown are coordinated across workers. The peer loader's bounded threads run within that process.

- Serve GET resources and permit POST only for `/api/company/{ticker}/projections`, `/api/company/{ticker}/valuation` and `/api/company/{ticker}/scenarios`. They perform anonymous stateless calculations. Each uses four admission units subject to burst capacity. The client sends custom assumptions as JSON. Legacy GET scenario URLs can enter provider logs or browser history.
- Require `application/json`, a positive Content-Length at most 16,384 bytes and no transfer encoding on these requests. Preserve the body length through any reverse proxy. Expect 413 for unbounded bodies, 415 for unsupported media, 422 for invalid inputs and 429 or 503 for capacity limits. Bypass shared caches. Never log assumptions, response bodies or source notes.
- Allow browser OPTIONS preflight from exact approved HTTPS origins. Permit GET, POST, Content-Type and X-CFIE-Revision. Expose X-CFIE-Revision and Retry-After. Preserve revision headers and CSV revision queries end to end. On 409, refresh the overview and recalculate before exporting. Clients that omit the expected revision receive current data without a consistency guarantee across requests.
- The application keeps model drafts in tab memory and uses no-store for calculations. A public service receives the submitted body. Browser extensions, upstream proxies and downloaded research files may retain sensitive material. Use synthetic inputs for checks. Keep confidential work on a trusted local installation.

## Staging checks

1. Confirm Render serves `GET /api/health` over HTTPS with HTTP 200 and that `/docs`, `/redoc`, and `/openapi.json` return 404.
2. From the approved frontend, load the overview, search for an issuer, open Data Quality, and download a CSV. Check that requests target the Render origin and that a request with an unapproved browser origin has no CORS access.
3. If live access is enabled, test one uncached issuer and confirm the next request uses retained data. Restart the service. On paid Render verify the cached record survives. On free Render verify a cache miss is handled and the five snapshots remain available during an SEC outage or with the identity unset.
4. Simulate a failed or slow response from the browser. Verify the app shows a retryable error and recovers when the API becomes available. Confirm application and SEC request rates stay within limits under expected staging traffic.

5. Verify a permitted and a denied preflight, then calculate one synthetic custom scenario, an FCFF model, and a matching valuation. Check 422 without an echoed input, 413 size rejection, no-store, revision agreement and a controlled 409. Compare the downloaded CSV and JSON with displayed inputs and results.
6. With separate staging approval, record the previous frontend and API artifact identifiers and environment configuration. Rehearse a paired rollback, then verify health, CORS, snapshots, search and both model handoffs. Keep rollout blocked if either artifact cannot be restored.

The [v1.1 release procedure](docs/RELEASE-READINESS.md) adds browser evidence, export parity, benchmark and rollback acceptance details.

The earlier local deployment check used two HTTPS origins and an offline API. The Chrome regression covered search, all research workspaces, and cross-origin CSV downloads. Focused checks exercised a cold-start HTML response, a connection failure, throttling, and recovery. The complete browser sweep used a larger test-only request budget. A separate burst against the default budget produced 429 and 503 responses while the health check still returned 200. No hosting service was contacted to run an actual deploy.

## Estimated cost and public-hosting limits

As of December 1, 2026, the checked-in Standard compute plan is about **US$25.25/month** for one Render instance with 1 GB of disk. Vercel Hobby is **US$0/month** for eligible personal, non-commercial use. Vercel Pro starts at **US$20/month**, bringing the same baseline to about **US$45.25/month** before applicable taxes, traffic, domains, or usage charges. Render Starter with 1 GB of disk is about **US$7.25/month**, but its 512 MB RAM should be load-tested before choosing it for pandas and concurrent SEC processing. [Render pricing](https://render.com/pricing) · [Vercel pricing](https://vercel.com/pricing) · [Vercel Hobby terms](https://vercel.com/docs/plans/hobby)

CORS controls browser access. Direct HTTP clients can still call the public API and its calculation endpoints. The shared in-memory budget protects backend and SEC capacity without trusting forwarded client headers, but a single caller can consume capacity shared by others. Add edge abuse controls for sustained public use. Multi-instance operation requires shared limits, SEC pacing and cache coordination before scaling. Verify memory, cache hit rate, throttling and latency with real traffic. The API provides research data and derived values with known coverage limits. Hosting configuration does not certify financial accuracy or availability.
