# Financial regression evidence

Run `python -m scripts.verify_financials` from the repository root to recheck the stored reference pairs, the legacy annual comparison and the independent Decimal fixture. Supply `--capture-dir PATH` with the original five ticker-named Company Facts files to re-extract the five-issuer subset. The script makes no outbound requests and prints the SHA-256 digest of each input. The raw files are deliberately outside version control.

| Independent evidence | Result at critical gate | Scope |
| --- | --- | --- |
| Annual filing reference | 277 exact USD matches, comprising 271 reported and six summed lines | Five retained Company Facts files rerun through the current parser |
| Phase 1A | 96/96 quarter amounts and extraction accessions matched | Three issuers × eight quarters × four metrics, replayed from raw files |
| Phase 1B, raw subset | Apple had 18 annual matches, nine annual gaps, five quarterly and five TTM matches | Replayed values, units and extraction accession sets |
| [Phase 1B retained matrix](PHASE-1B-RECONCILIATION.csv) | 194/308 applicable annual fields matched, 114 unavailable, 16 excluded. Quarterly and TTM each had 27/30 matches and three gaps | Twelve issuers annual and six supplemental. Numeric comparison rechecked at the recorded precision. Full raw set unavailable |
| [Release sample](../research/release-reconciliation.csv) | 77 direct and nine reconstructed matches, four missing and nine inapplicable | Rechecked the archived pairs in USD millions |
| Legacy extraction | 52 direct and one summed match, 52 absent baselines | Recalculated against the older extraction CSVs. Missing inputs stay missing |
| [Phase 2A models](../tests/fixtures/phase2a-reference-models.csv) | 45 annual rows, 405 amounts within one cent | Three filing anchors × three scenarios × five years. Test includes zero, loss and working capital release cases |
| [Phase 2B models](../tests/fixtures/phase2b-valuations.json) | Independent Decimal regeneration matched the retained fixture. Nine valuation cases and 81 grid cells passed | Direct and component WACC, discount factors, terminal values, bridge and per-share outcomes. Amount tolerance $0.01, rates and factors 1e-12, per-share 1e-8 |
| Offline annual API and CSV | 15 groups and 150 rows matched across all three statement sections for five issuers | Compared with pre-fix results and CSV at 1e-14 relative or absolute tolerance. Baseline JSON serialization rounded the last digit of certain rates |
| Quarter and TTM exports | Period, basis, closing date, values, units and source operands matched | [Period API and CSV tests](../tests/test_period_statements.py) exercise both standard and modeling scopes |

The historical reference snapshots and backtests are retrospective where filing vintages are absent. A match to a filing field does not approve it as a future driver. A reported share count requires a separate security review. A matched illustrative DCF does not establish fair value or predict returns. No independent fresh filing review is claimed for missing source files.

## Identity of replay inputs

| Issuer | SHA-256 |
| --- | --- |
| AAPL | `819dc5441b3f1425eaacf7021a77f5c8060378090aed621bb48ef1e28964b65d` |
| MSFT | `9c8311adda8665894f20ec262c8d5ca69b22f81aeada02b089e6e5cdb033a002` |
| GOOGL | `e4b7685f57b8d6fc9be74c23dc891dfd81de5716d0551338914385fa11bf43a6` |
| AMZN | `acddb7c0a6973a1fd08372de3b292298a34eae7f42a7eedc4bdebd3ac659c8fd` |
| META | `6649685aea6c9c3982a7db53da1245cb465b649a8159c26306688e9a354cf23a` |

Chevron FY2025 Note 19 reconciles $10,918 million of short-term obligations less $9,941 million reclassified to long-term debt to $977 million reported short-term debt. The current-debt guard remains necessary because the subtotal and closing balance have different scopes. The annual comparison stays at 194/308. A synthetic off-year rolling test independently checks FY plus new Q1 less prior Q1 and the latest closing balance and accession. [Chevron FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/93410/000009341026000078/cvx-20251231.htm)

The December 17 replay reproduced the same five raw-input digests and counts with no numerical, unit or accession mismatches. The [market reference tests](../tests/test_market_research.py) independently calculate an enterprise bridge, three-peer quartiles, P/E and a 2.0 beta from synthetic inputs. The [annual tests](../tests/test_annual_research.py) reconcile common ROE to both DuPont products, compute ROIC and debt ratios independently, and check the nine signals against complete and incomplete periods. These cases establish calculation parity for analyst-supplied values. Validation with real market observations depends on eligible provider data and retained evidence.
