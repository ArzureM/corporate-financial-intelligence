# CFIE v1.1 release verification and rollback

The local candidate covers the five bundled issuers, ten workspaces and the analyst-assisted research files described in the [roadmap](V1.1-ROADMAP.md). The work remains on `develop/v1.1`. Hosted CI, staging and public rollout require owner authorization. No live market provider or public rollout is enabled by this procedure.

## Local release checks

| Gate | Command or scope |
| --- | --- |
| Python, CI package | `python -m pip check` and `python -m pytest -q`. The checked-in GitHub Actions workflow uses Python 3.11, Node 24, fresh dependency installs, read-only repository permissions and offline snapshots. |
| Finance | `python -m scripts.verify_financials` checks tracked reference pairs and regenerated Decimal valuation fixtures. Add `--capture-dir PATH` when the five independently retained comparison files are available. Keep both denominators in the record. |
| Frontend | `npm --prefix frontend ci --ignore-scripts`, `npm --prefix frontend run lint` and `npm --prefix frontend run build`. The build includes `tsc --noEmit`. |
| Browser | `python -m scripts.check_browser` serves the production bundle and an isolated, loopback-only API. Check all ten workspaces, scoped company and peer search, data refresh and revision conflicts, keyboard navigation, scenario handoff, report and export parity. Use a temporary output directory when recapturing screenshots. |
| Performance | `python -m scripts.benchmark_workstation` and `python -m scripts.benchmark_workstation --valuation`. Compare the original warm p95 budgets of 250 ms for overview and income and 750 ms for five peers. Preserve error rates, throughput, memory and test conditions. |
| Dependencies | Run `npm --prefix frontend audit --audit-level=high` and a current advisory scan against the production Python dependency graph resolved for the target platform. `pip check` covers dependency compatibility. See the development record for the local advisory results and limits. |
| Version control | Review `git diff --check`, the full diff since the audited checkpoint and `git status --short --branch`. Confirm that generated artifacts, input files and configuration credentials are absent from tracked changes. Record the exact clean commit for a staging build. |

See [financial regression](FINANCIAL-REGRESSION.md), [audit evidence](AUDIT-TRACEABILITY.md) and [development status](DEVELOPMENT-STATUS.md) for the completed test runs. Chrome coverage includes keyboard selection, focus recovery, touch simulation, 320–1440 px layouts and 200% CSS zoom in the valuation validation workflow. A formal accessibility evaluation and live screen-reader check remain open.

## Hosted staging procedure

1. With authorization, build the same clean commit in GitHub Actions and in approved staging projects. Record both artifact identifiers, the exact API and frontend origins, the configured public limits and the rollback pair. Follow the [deployment configuration](../DEPLOYMENT.md) for Python 3.11, Node 24, one API instance and one worker. Keep the frontend `VITE_API_BASE_URL` baked to the intended HTTPS API. Allow only the agreed frontend origin at the API.
2. Check health and confirm production API docs are unavailable. Confirm preflight permits the allowed origin and revision header, and excludes an unapproved origin. Verify cache policies and private input handling with synthetic models. Check 413, 415, 422, 429 and 503 through the hosted request path. Confirm the CORS and revision headers survive the frontend proxy and hosting infrastructure.
3. Exercise the ten workspaces at desktop and mobile widths. Complete keyboard-only company search, screened peer comparison, a model calculation, valuation validation and table navigation. Test report print with a screen reader and verify announcements for refresh errors and invalid fields. Record browser and assistive-technology versions.
4. Reconcile the displayed issuer, period, model assumptions and results against their CSV or JSON. Confirm source fields, missing values and signs survive export. Attach both synthetic analyst reports to the same listing, verify that a different issuer's attachment is rejected and compare the downloaded report with what is visible. Force a source change before export and confirm an explicit refresh is required.
5. Check warm and cold behavior, retry, quota and memory using the intended hosting tier. For authorized live SEC access, record status, source dates and recovery for the five bundled issuers plus one uncached issuer. Check restart behavior with the relevant durable or disposable cache. A market adapter requires a separate license, provider contract and staged verification before it can be enabled.
6. Run the target-platform Python dependency advisory scan and frontend advisory scan and review any findings. Record hosted CI results and signed-off financial, operational and accessibility evidence before asking for production approval.

## Release and rollback

Once the owner authorizes release, promote the verified API/front-end artifact pair. Record the promoted commit, previous known-good artifacts, approved environment values and exact CORS origins. Use the same runtime caps and repeat health, source revision, search, model and export checks immediately after promotion.

If data identity, calculation parity, access control or critical workflow checks fail, restore the previous known-good backend and frontend artifacts as a pair, with their matching origins and configuration. If the artifacts cannot be restored or the earlier cache is incompatible, follow the approved hosting incident procedure and use a fresh cache with the packaged data. Retain the failed candidate's logs and identifiers for investigation. Prove the restored pair with health, CORS, snapshot, search, calculation and export checks. Rehearse the same sequence in authorized staging before release.
