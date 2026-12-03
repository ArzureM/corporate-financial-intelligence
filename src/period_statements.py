from collections import defaultdict
from datetime import date, timedelta
from functools import cached_property
from math import isclose

from src.financial_processor import FinancialProcessor

QUARTER_FORMS = {"10-Q", "10-Q/A"}
DAY = timedelta(days=1)
ANCHORS = ("Revenue", "Operating Income", "Net Income", "Operating Cash Flow")
FORMULAS = {
    "Gross Profit": ("Revenue", "Cost of Revenue"),
    "Free Cash Flow": ("Operating Cash Flow", "Capital Expenditures"),
}


def select(records):
    if not records:
        return None
    chosen = max(records, key=lambda row: (
        row["filed"], row["form"].endswith("/A"), -row["priority"], row["accession"] or "",
    ))
    if any((row["filed"], row["accession"], row["tag"]) ==
           (chosen["filed"], chosen["accession"], chosen["tag"]) and row["value"] != chosen["value"]
           for row in records):
        return None
    return chosen


def source(record, cik):
    accession = record["accession"]
    result = {key: value for key, value in record.items() if key not in ("priority", "fp", "derived")}
    result.update(end=record["end"].date().isoformat(), status="reported", unit="USD", cik=cik)
    if accession and accession.replace("-", "").isdigit() and cik.isdigit():
        result["filing_url"] = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
    return result


def derived(value, formula, operands):
    return {"status": "derived", "value": value, "formula": formula, "operands": operands, "unit": "USD"}


class PeriodStatements:
    """Lazy period projection of one Company Facts snapshot shared by the data cache."""

    def __init__(self, payload, profile):
        metrics = FinancialProcessor.statement_metrics(profile)
        tags = {tag for names in metrics.values() for tag in names}
        self.payload = {"cik": payload.get("cik"), "facts": {"us-gaap": {
            tag: item for tag, item in payload["facts"]["us-gaap"].items() if tag in tags
        }}}
        self.profile = profile
        self.metrics = metrics

    def __deepcopy__(self, memo):
        # pandas copies attrs when slicing; the immutable source snapshot is reusable.
        return self

    @cached_property
    def quarters(self):
        parser = FinancialProcessor(self.payload)
        records = {metric: parser.observations(tags, metric in parser.STOCKS, all_periods=True)
                   for metric, tags in self.metrics.items()}
        if self.profile == "bank":
            net_revenue = "RevenuesNetOfInterestExpense"
            net_periods = {(row["start"], row["end"]) for row in records["Revenue"] if row["tag"] == net_revenue}
            records["Revenue"] = [row for row in records["Revenue"] if row["tag"] == net_revenue
                                  or (row["start"], row["end"]) not in net_periods]
        fiscal_ends = self.fiscal_ends(records)
        by_metric = {}
        for metric, observations in records.items():
            indexed = defaultdict(list)
            for observation in observations:
                indexed[(observation["start"], observation["end"])].append(observation)
            by_metric[metric] = indexed

        output = []
        for end, ordinal in sorted(fiscal_ends.items()):
            kind = {1: "quarter", 2: "q2-ytd", 3: "q3-ytd", 4: "annual"}[ordinal]
            candidates = {r["start"] for metric in ANCHORS for r in records[metric]
                          if r["end"] == end and r["kind"] == kind}
            prior = output[-1] if output else None
            adjacent = (prior and prior["quarter"] == (ordinal - 2) % 4 + 1
                        and 70 <= (end - prior["end"]).days <= 110)
            start = (prior["end"] + DAY).date().isoformat() if adjacent else None
            fiscal_start = next(iter(candidates)) if len(candidates) == 1 else None
            if ordinal == 1:
                start = fiscal_start if not start or start == fiscal_start else None
            elif not adjacent:
                starts = {r["start"] for metric in ANCHORS for r in records[metric]
                          if r["end"] == end and r["kind"] == "quarter"}
                start = next(iter(starts)) if len(starts) == 1 and ordinal != 4 else None
            if start and not 70 <= (end.date() - date.fromisoformat(start)).days + 1 <= 110:
                start = None

            cells = {}
            for metric, index in by_metric.items():
                stock = metric in parser.STOCKS
                direct = select(index.get((None if stock else start, end), [])) if stock or start else None
                if direct:
                    cells[metric] = source(direct, parser.cik)
                elif ordinal > 1 and adjacent and fiscal_start and start and prior["fiscal_start"] == fiscal_start and not stock:
                    cell = self.derive_quarter(index, metric, end, ordinal, fiscal_start, output, parser.cik)
                    if cell:
                        cells[metric] = cell
            for metric, (left, right) in FORMULAS.items():
                if metric == "Free Cash Flow" and self.profile != "general":
                    cells[metric] = {"status": "inapplicable", "value": None}
                elif metric not in cells and left in cells and right in cells:
                    cells[metric] = derived(cells[left]["value"] - cells[right]["value"],
                                            f"{left} minus {right}", [cells[left], cells[right]])
            output.append({"end": end, "start": start, "fiscal_start": fiscal_start, "quarter": ordinal, "cells": cells})
        return output

    @staticmethod
    def derive_quarter(index, metric, end, ordinal, fiscal_start, output, cik):
        preceding = index.get((fiscal_start, output[-1]["end"]), [])
        current = index.get((fiscal_start, end), [])
        later = select(current)
        if not later or not later["accession"]:
            return None

        earlier = select(preceding)
        matching = [row for row in preceding if earlier and row["tag"] == earlier["tag"]
                    and row["value"] == earlier["value"] and row["accession"]
                    and row["filed"] <= later["filed"]]
        if earlier and (earlier["tag"] != later["tag"] or not matching):
            return None
        paired = next((row for row in matching if row["accession"] == later["accession"]), None)
        original = min(matching, key=lambda row: row["filed"]) if matching else None
        revised = any(row["tag"] == later["tag"] and row["value"] != later["value"] for row in current)
        revised |= bool(earlier and any(row["tag"] == earlier["tag"] and row["value"] != earlier["value"]
                                       for row in preceding))
        if not paired and (revised or later["form"].endswith("/A")
                           or later["fp"] != ("FY" if ordinal == 4 else f"Q{ordinal}")
                           or (original and (original["form"].endswith("/A") or original["fp"] != f"Q{ordinal - 1}"))):
            return None

        if ordinal != 4:
            operand = paired or original
            if operand:
                return derived(later["value"] - operand["value"], "Current YTD minus preceding YTD",
                               [source(later, cik), source(operand, cik)])
            return None

        first = output[-3:]
        values = [quarter["cells"].get(metric) for quarter in first]
        if ([q["quarter"] for q in first] != [1, 2, 3] or not consecutive(first)
                or not all(q["fiscal_start"] == fiscal_start for q in first)
                or not all(cell and definition(cell) == {later["tag"]} for cell in values)):
            return None
        subtotal = sum(cell["value"] for cell in values)
        if earlier and not isclose(subtotal, earlier["value"], rel_tol=0, abs_tol=1):
            return None
        if not earlier and not all(proven_original(cell, later["filed"]) for cell in values):
            return None
        result = derived(later["value"] - subtotal, "Annual flow minus Q1, Q2 and Q3",
                         [source(later, cik), *values])
        if paired or original:
            result["reconciliation"] = source(paired or original, cik)
        return result

    @staticmethod
    def fiscal_ends(records):
        filings = {}
        for metric in (*ANCHORS, "Total Assets"):
            for row in records[metric]:
                accession = row["accession"]
                if accession and (accession not in filings or row["end"] > filings[accession]):
                    filings[accession] = row["end"]
        candidates = defaultdict(set)
        for metric in ANCHORS:
            for row in records[metric]:
                if filings.get(row["accession"]) != row["end"]:
                    continue
                if row["kind"] == "annual" and row["fp"] == "FY" and row["form"] in FinancialProcessor.ANNUAL_FORMS:
                    candidates[row["end"]].add(4)
                if (row["form"] in QUARTER_FORMS and row["fp"] in ("Q1", "Q2", "Q3")
                        and row["kind"] in ("quarter", f'{row["fp"].lower()}-ytd')):
                    candidates[row["end"]].add(int(row["fp"][1]))
        return {end: next(iter(values)) for end, values in candidates.items() if len(values) == 1}

    def rows(self, period, metrics, limit):
        result = []
        for index in range(max(0, len(self.quarters) - limit), len(self.quarters)):
            quarter = self.quarters[index]
            window = self.quarters[max(0, index - 3):index + 1]
            complete = (len(window) == 4 and consecutive(window)
                        and 350 <= (quarter["end"].date() - date.fromisoformat(window[0]["start"])).days <= 380)
            cells = {}
            for metric in metrics:
                cell = quarter["cells"].get(metric, {"status": "missing", "value": None})
                if period == "ttm" and metric not in FinancialProcessor.STOCKS and cell["status"] != "inapplicable":
                    components = [item["cells"].get(metric) for item in window]
                    if complete and all(components) and len({frozenset(definition(item)) for item in components}) == 1:
                        cell = derived(sum(item["value"] for item in components),
                                       "Sum of four consecutive standalone fiscal quarters", components)
                    else:
                        cell = {"status": "missing", "value": None, "reason": "Four compatible quarters required"}
                cells[metric] = cell
            result.append({"end": quarter["end"].date().isoformat(), "quarter": quarter["quarter"],
                           "start": (window[0]["start"] if complete else None) if period == "ttm" else quarter["start"],
                           "cells": cells})
        return result


def definition(cell):
    if cell["status"] == "reported":
        return {cell["tag"]}
    return set().union(*(definition(operand) for operand in cell.get("operands", ())))


def consecutive(window):
    return bool(window[0]["start"]) and all(
        current["start"] == (prior["end"] + DAY).date().isoformat()
        and current["quarter"] == prior["quarter"] % 4 + 1
        and (current["fiscal_start"] == prior["fiscal_start"] if current["quarter"] != 1
             else current["fiscal_start"] == current["start"])
        for prior, current in zip(window, window[1:])
    )



def proven_original(cell, cutoff):
    if cell["status"] == "derived":
        return all(proven_original(operand, cutoff) for operand in cell["operands"])
    return (cell["status"] == "reported" and bool(cell["accession"])
            and not cell["form"].endswith("/A") and cell["filed"] <= cutoff)
