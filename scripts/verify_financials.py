"""Compare retained independent filing matrices and optionally replay local Company Facts. No downloads."""
import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from backend.company_directory import Company
from backend.data import process_facts
from scripts.valuation_references import generate
from src.issuer import DEMO_CIKS
from src.sec_audit import AUDIT_METRICS, reconciliation

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def compare(actual, reference, context, tolerance=0):
    if actual is None or actual == "" or abs(Decimal(str(actual)) - Decimal(reference)) > Decimal(tolerance or 0):
        raise ValueError(f"{context} expected {reference} within {tolerance}, received {actual}")


def check_archives(quarters, models):
    counts = Counter()
    for record in quarters:
        compare(record["extracted_usd"], record["filing_usd"], (record["issuer"], record["period_end"], record["metric"]))
        counts["1A quarter matched"] += 1
    for item in models:
        if item["result"] == "matched":
            compare(item["extracted_value"], item["reference_value"], (item["issuer"], item["view"], item["metric"]),
                    item["reference_precision_tolerance"])
        elif item["extracted_value"]:
            raise ValueError("Unreviewed modeling value")
        counts[f'1B {item["view"]} {item["result"]}'] += 1
    for item in rows("research/release-reconciliation.csv"):
        if item["status"].endswith("match"):
            compare(item["extracted_usd_millions"], item["filing_usd_millions"], (item["ticker"], item["metric"]))
        counts["release " + item["status"]] += 1
    for item in reconciliation(False):
        if item["verification_status"] == "Difference":
            raise ValueError("Legacy extraction mismatch")
        counts["legacy " + item["verification_status"]] += 1
    reference = json.loads((ROOT / "tests/fixtures/phase2b-valuations.json").read_text(encoding="utf-8"))
    if json.loads(json.dumps(generate(), default=float)) != reference:
        raise ValueError("Independent valuation regeneration differs from retained fixture")
    counts["Decimal valuation issuers"] = len(reference)
    if len(quarters) != 96 or len(models) != 384 or counts["1B annual matched"] != 194:
        raise ValueError("Review changed reference coverage before accepting this matrix")
    return counts


def accessions(cell):
    if cell.get("accession"):
        return {cell["accession"].replace("-", "")}
    return {acc for item in cell.get("operands", []) for acc in accessions(item)}


def replay(directory, quarters, models):
    counts = Counter()
    refs = rows("research/filing_reference.csv")
    for ticker, cik in DEMO_CIKS.items():
        raw = (directory / f"{ticker.lower()}_companyfacts.json").read_bytes()
        print(ticker, sha256(raw).hexdigest())
        frame = process_facts(Company(ticker, ticker, cik), json.loads(raw))
        for ref in refs:
            if ref["ticker"] == ticker and ref["metric"] in AUDIT_METRICS:
                key = ref["period_end"], ref["metric"]
                compare(frame.loc[key], ref["value_usd"], (ticker, *key))
                counts["annual matched"] += 1
        engine = frame.attrs["period_statements"]
        for name, records in (("1A", quarters), ("1B", models)):
            for period in ("annual", "quarter", "ttm"):
                sample = [row for row in records if row["issuer"] == ticker and row.get("view", "quarter") == period]
                if not sample:
                    continue
                scope = engine if name == "1A" else engine.modeling
                extracted = scope.rows(period, {item["metric"] for item in sample}, 50)
                by_end = {row["end"]: row["cells"] for row in extracted}
                for ref in sample:
                    key = (ticker, period, ref["period_end"], ref["metric"])
                    cell = by_end[ref["period_end"]][ref["metric"]]
                    if ref["result"] == "matched":
                        compare(cell["value"], ref.get("filing_usd", ref.get("reference_value")), key,
                                ref.get("reference_precision_tolerance"))
                        expected = {a.strip().replace("-", "") for a in ref["extraction_accessions"].split(";")}
                        if accessions(cell) != expected or cell["unit"] != ref.get("unit", "USD"):
                            raise ValueError(f"Evidence changed for {key}, check original filings")
                    elif cell["value"] is not None:
                        raise ValueError(f"Unexpected coverage change for {key}")
                    counts[f'{name} {period} {ref["result"]}'] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, help="Directory with the five locally retained ticker_companyfacts.json files")
    args = parser.parse_args()
    quarters = rows("docs/PHASE-1A-RECONCILIATION.csv")
    models = rows("docs/PHASE-1B-RECONCILIATION.csv")
    print("Archived comparisons", json.dumps(check_archives(quarters, models), sort_keys=True))
    if args.capture_dir:
        print("Extraction replay", json.dumps(replay(args.capture_dir, quarters, models), sort_keys=True))


if __name__ == "__main__":
    main()
