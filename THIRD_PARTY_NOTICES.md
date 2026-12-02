# Third-party notices

The [MIT license](LICENSE) covers original CFIE code and documentation. External data, package code, and third-party names remain subject to their respective terms.

## SEC data and screenshots

| Included files | Source and scope |
| --- | --- |
| `data/sec-tickers.json` | SEC EDGAR ticker, issuer name, and CIK directory snapshot. |
| `data/apple_financials.csv`, `reports/company_benchmark.csv` | Numeric annual facts from SEC Company Facts and CFIE-computed metrics used for offline examples. |
| `research/apple_annual_facts.csv`, `research/filing_reference.csv` | Selected values, fact tags, filing references, and comparison notes compiled from SEC annual filings. |
| `research/financial_reconciliation.csv`, `research/release-reconciliation.csv` | CFIE comparison results and the underlying numeric filing references. |
| `research/screenshots/*.png` | CFIE window captures showing its own interface and charts of public issuer data. |

The SEC allows reuse of public EDGAR filing content and government-created SEC content. The distributed datasets contain issuer identifiers, financial facts, and CFIE calculations. The screenshots contain CFIE-rendered views using those facts and system fonts. No source filing documents, company artwork, SEC seal, stock photography, or font files are included. Company names and symbols identify the issuers discussed. [SEC reuse policy](https://www.sec.gov/about/webmaster-frequently-asked-questions) · [SEC website dissemination and trademarks](https://www.sec.gov/about/privacy-information)

## Software dependencies

This is a source release. The package manifests reference third-party projects, and installation obtains their code and license files separately. The repository includes no vendored dependency or built JavaScript bundle. A separate redistribution of installed dependencies or bundled assets must retain the licenses and notices applicable to that distribution, including transitive packages.

| License | Direct dependencies |
| --- | --- |
| MIT | FastAPI, Pydantic, Plotly, pytest, React, React DOM, Recharts, Tailwind CSS and its Vite integration, React type declarations, Vite and its React plugin, ESLint and its React Hooks plugin, and typescript-eslint |
| Apache-2.0 | Requests, Streamlit, TypeScript, and Playwright Core |
| BSD-3-Clause | Uvicorn, pandas, python-dotenv, and HTTPX |
| ISC | Lucide React |
| BSD-3-Clause with additional component licenses | NumPy. See the installed distribution for its BSD, MIT, 0BSD, Zlib, CC0, and other wheel-specific component notices. |

[Python requirements](requirements.txt) · [Python development requirements](requirements-dev.txt) · [Frontend lockfile](frontend/package-lock.json)
