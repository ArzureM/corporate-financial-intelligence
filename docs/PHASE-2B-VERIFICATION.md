# Phase 2B valuation baseline

The reviewed starting point was develop/v1.1 at 603fbb8 plus the unfinished valuation interface identified in the December 12 audit. The existing changes add the tenth workspace, a model handoff, units and explanatory messages, a browser exercise and a separate valuation benchmark. The baseline commit preserves that work before the audit corrections.

## Scope and calculations

The calculator replays a sourced FCFF scenario at an annual fiscal close. It discounts end-of-year flows and a terminal amount by the selected WACC. Direct rates and market-value-weighted debt, preferred and common equity inputs are analyst assumptions. The growth case uses final-year FCFF grown one year, with growth strictly below WACC. The alternative uses the corresponding final EBIT or EBITDA times a positive exit multiple. Stub periods, automatic market inputs and independently normalized terminal reinvestment are outside this calculation.

The bridge adds excess cash and other nonoperating assets, then subtracts funded debt, preferred, noncontrolling interests and other senior claims. Enterprise results can exist with missing bridge inputs. Per-share results additionally require an eligible share basis. The grid uses the same discounted cash flow routine, with at most five steps either side of each center. JSON retains full input detail, including source notes. Test assumptions are illustrative.

## Reproduction

- Run the Python tests in [the valuation API suite](../tests/test_valuation_api.py) and [the engine suite](../tests/test_valuation_engine.py). The [independent Decimal calculations](../scripts/valuation_references.py) produced the same in-memory structure as the [stored reference](../tests/fixtures/phase2b-valuations.json) for three issuers, nine scenario cases and 81 grid cells. To compare without modifying the fixture, call `generate()` and serialize with `json.dumps(result, default=float)`.
- Run the existing frontend type check, lint, production build and `npm run test:browser` against the local workstation with an empty cache, snapshots enabled, captures disabled and SEC credentials unset. Baseline Chrome covered ten views, five issuers and six widths. The model and valuation exercise included keyboard entry, retries, JSON downloads, bridge inputs and resets.
- Run `python scripts/benchmark_workstation.py --valuation` from this checkout for a separate 11 × 11 grid. Baseline p95 was 62.29, 54.06 and 55.40 ms across three 100-request rounds at concurrency five. All returned a DCF.

The initial Python suite passed 119 tests with one Starlette TestClient deprecation warning. TypeScript, ESLint, Vite and the Chrome suite passed. The separate audit reproduced incorrect listing eligibility and workflow limitations outside those tests. See the remediation record for subsequent behavior and release status.
