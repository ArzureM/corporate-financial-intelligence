"""Refresh Company Facts locally or reproduce the archived filing reconciliation."""

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd
from dotenv import load_dotenv
from requests import RequestException

from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import FinancialProcessor
from src.sec_client import SECClient
from src.issuer import verify_facts

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research"
BASELINE = ROOT / "reports" / "company_benchmark.csv"
AUDIT_METRICS = ("Revenue", "Net Income", "Operating Income", "Total Assets",
                 "Total Liabilities", "Shareholder Equity", "Operating Cash Flow",
                 "Capital Expenditures")


def refresh():
    SECClient.user_agent()
    client = SECClient()
    failures = 0
    for ticker, cik in BenchmarkEngine.COMPANIES.items():
        try:
            facts = client.get_company_facts(cik)
            facts["_cfie_capture"] = {"retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            frame = FinancialProcessor(facts).build_financial_table()
            if frame.empty or not frame["Revenue"].notna().any():
                raise ValueError("No annual facts.")
            output = ROOT / "data" / f"{ticker.lower()}_companyfacts.json"
            with NamedTemporaryFile(dir=output.parent, suffix=".json", delete=False, encoding="utf-8", mode="w") as tmp:
                stage = Path(tmp.name)
                try:
                    json.dump(facts, tmp, separators=(",", ":"))
                except BaseException:
                    tmp.close()
                    stage.unlink(missing_ok=True)
                    raise
            try:
                stage.replace(output)
            finally:
                stage.unlink(missing_ok=True)
            dates = frame["Revenue"].dropna().tail(10).index
            print(f"{ticker}: live SEC, {len(dates)} recent revenue periods, {dates.min():%Y-%m-%d} to {dates.max():%Y-%m-%d}")
        except (RequestException, OSError, KeyError, TypeError, ValueError) as error:
            failures += 1
            response = getattr(error, "response", None)
            status = f", HTTP {response.status_code}" if response is not None else ""
            print(f"{ticker}: failed ({type(error).__name__}{status})")
    return bool(failures)


def extracted_baseline(live_archives=False):
    benchmark = pd.read_csv(BASELINE)
    apple = pd.read_csv(ROOT / "data" / "apple_financials.csv")
    result = {}
    for ticker in BenchmarkEngine.COMPANIES:
        if live_archives:
            path = ROOT / "data" / f"{ticker.lower()}_companyfacts.json"
            if path.exists():
                facts = json.loads(path.read_text(encoding="utf-8"))
                verify_facts(facts, BenchmarkEngine.COMPANIES[ticker])
                frame = FinancialProcessor(facts).build_financial_table()
                frame["Fiscal Period End"] = frame.index.strftime("%Y-%m-%d")
                result[ticker] = (frame.set_index("Fiscal Period End"), "Captured Company Facts")
            continue
        source = apple if ticker == "AAPL" else benchmark.loc[benchmark["Ticker"].eq(ticker)]
        name = "Existing Apple extraction CSV" if ticker == "AAPL" else "Existing benchmark extraction CSV"
        result[ticker] = (source.set_index("Fiscal Period End"), name)
    return result


def reconciliation(live_archives=False):
    official = pd.read_csv(RESEARCH / "filing_reference.csv")
    official = official.loc[official["metric"].isin(AUDIT_METRICS)]
    if not live_archives:
        periods = official[["ticker", "period_end"]].drop_duplicates().sort_values("period_end")
        periods = periods.groupby("ticker").tail(3)
        official = official.merge(periods, on=["ticker", "period_end"])
    baseline = extracted_baseline(live_archives)
    for row in official.sort_values(["ticker", "period_end", "metric"]).itertuples(index=False):
        frame, source = baseline.get(row.ticker, (pd.DataFrame(), ""))
        value = frame.loc[row.period_end, row.metric] if row.period_end in frame.index else None
        if pd.isna(value):
            extracted = difference = percent = ""
            status = "Missing extracted baseline"
        else:
            extracted = int(value)
            difference = abs(extracted - int(row.value_usd))
            percent = 100 * difference / abs(row.value_usd) if row.value_usd else ""
            status = "Difference" if difference else (
                "Match (filing lines summed)" if row.basis != "reported" else "Match")
        yield {
            "company": row.ticker, "fiscal_year": row.period_end[:4], "period_end": row.period_end,
            "metric": row.metric, "extracted_usd": extracted, "official_usd": row.value_usd,
            "absolute_difference_usd": difference, "percent_difference": percent,
            "filing_url": row.filing_url, "filing_basis": row.basis,
            "extraction_source": source, "verification_status": status,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "reconcile"])
    parser.add_argument("--captured", action="store_true",
                        help="Reconcile local files created by a live refresh instead of the original extracted exports.")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if args.action == "refresh":
        try:
            return refresh()
        except ValueError:
            print("Configure SEC_USER_AGENT with an organization and public contact email before refreshing.")
            return 2

    rows = list(reconciliation(args.captured))
    output = RESEARCH / ("captured_reconciliation.csv" if args.captured else "financial_reconciliation.csv")
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} comparisons to {output.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
