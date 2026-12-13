from collections import defaultdict
from datetime import date, timedelta
from functools import cached_property
from math import isclose

from src.financial_processor import FinancialProcessor, observation_order, select_observation
from src.modeling_metrics import ALL_METRICS, METRICS, NONADDITIVE, STOCKS, modeling_tags

QUARTER_FORMS = {"10-Q", "10-Q/A"}
DAY = timedelta(days=1)
ANCHORS = ("Revenue", "Operating Income", "Net Income", "Operating Cash Flow")
FORMULAS = {
    "Gross Profit": ("Revenue", "Cost of Revenue"),
    "Free Cash Flow": ("Operating Cash Flow", "Capital Expenditures"),
}


def source(record, cik):
    if record.get("status") == "conflict":
        return {**record, "status": "missing", "conflict": True, "cik": cik}
    accession = record["accession"]
    result = {key: value for key, value in record.items() if key not in ("priority", "fp", "derived")}
    result.update(end=record["end"].date().isoformat(), status="reported", unit=record.get("unit", "USD"), cik=cik)
    if accession and accession.replace("-", "").isdigit() and cik.isdigit():
        result["filing_url"] = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
    return result


def derived(value, formula, operands):
    return {"status": "derived", "value": value, "formula": formula, "operands": operands, "unit": "USD"}


class PeriodStatements:
    """Lazy period projection of one Company Facts snapshot shared by the data cache."""

    def __init__(self, payload, profile, *, expanded=False):
        metrics = FinancialProcessor.statement_metrics(profile)
        cik = str(payload.get("cik") or "").lstrip("0")
        retained = {**metrics, **{name: modeling_tags(cik, name, item) for name, item in ALL_METRICS.items()}}
        if expanded:
            metrics = retained
        tags = {tag for names in retained.values() for tag in names}
        self.payload = {"cik": payload.get("cik"), "facts": {"us-gaap": {
            tag: item for tag, item in payload["facts"]["us-gaap"].items() if tag in tags
        }}}
        self.profile = profile
        self.metrics = metrics
        self.expanded = expanded
        self.retail_q4 = expanded and cik == "909832"
        self.stocks = FinancialProcessor.STOCKS | (STOCKS if expanded else set())

    def __deepcopy__(self, memo):
        # pandas copies attrs when slicing; the immutable source snapshot is reusable.
        return self

    @cached_property
    def modeling(self):
        return PeriodStatements(self.payload, self.profile, expanded=True)

    @cached_property
    def observations(self):
        parser = FinancialProcessor(self.payload)
        records = {metric: parser.observations(tags, metric in self.stocks, all_periods=True,
                                               unit=ALL_METRICS[metric].unit if metric in ALL_METRICS else "USD",
                                               retail_q4=self.retail_q4)
                   for metric, tags in self.metrics.items()}
        if self.profile == "bank":
            net_revenue = "RevenuesNetOfInterestExpense"
            net_periods = {(row["start"], row["end"]) for row in records["Revenue"] if row["tag"] == net_revenue}
            records["Revenue"] = [row for row in records["Revenue"] if row["tag"] == net_revenue
                                  or (row["start"], row["end"]) not in net_periods]
        return records

    @cached_property
    def indexed(self):
        by_metric = {}
        for metric, observations in self.observations.items():
            indexed = defaultdict(list)
            for observation in observations:
                indexed[(observation["start"], observation["end"])].append(observation)
            by_metric[metric] = indexed

        return by_metric

    @cached_property
    def annual(self):
        records = self.observations
        output = []
        for end, ordinal in sorted(self.fiscal_ends(records).items()):
            if ordinal != 4:
                continue
            starts = {row["start"] for name in ANCHORS for row in records[name]
                      if row["end"] == end and row["kind"] == "annual"}
            start = next(iter(starts)) if len(starts) == 1 else None
            cells = self.reported_cells(start, end, annual=True)
            self.add_modeling_derivations(cells)
            output.append({"end": end, "start": start, "quarter": 4, "cells": cells})
        return output

    def reported_cells(self, start, end, *, annual=False):
        cells = {}
        for metric, index in self.indexed.items():
            spec = ALL_METRICS.get(metric) if self.expanded else None
            if spec and self.profile in spec.excluded:
                cells[metric] = {"status": "inapplicable", "value": None, "unit": spec.unit}
                continue
            stock = metric in self.stocks
            if not stock and not start:
                if annual and any(r["end"] == end and r["kind"] == "annual" for r in self.observations[metric]):
                    cells[metric] = {"status": "missing", "value": None, "conflict": True,
                                     "reason": "Conflicting annual reporting periods.",
                                     "unit": spec.unit if spec else "USD"}
                continue
            records = index.get((None if stock else start, end), [])
            if annual:
                records = [row for row in records if row["form"] in FinancialProcessor.ANNUAL_FORMS]
            direct = select_observation(records)
            if direct:
                cells[metric] = source(direct, str(self.payload["cik"] or "").lstrip("0"))
        return cells

    def add_modeling_derivations(self, cells):
        if not self.expanded:
            return
        refinancing = cells.get("Short-Term Debt Refinanced")
        if refinancing and refinancing["value"] != 0:
            current = cells.get("Current Debt")
            cells["Current Debt"] = {
                "status": "missing", "value": None, "unit": "USD",
                "reason": "Debt refinanced as long-term prevents a comparable current debt total.",
                "operands": [cell for cell in (current, refinancing) if cell],
            }
        derivations = {
            "EBIT": ("Pretax Income", "Interest Expense"),
            "Total Long-Term Debt": ("Current Portion of Long-Term Debt", "Long-Term Debt, Noncurrent"),
            "Current Debt": ("Short-Term Borrowings", "Current Portion of Long-Term Debt"),
        }
        cik = str(self.payload["cik"] or "").lstrip("0")
        if cik == "34088":
            derivations["Inventory"] = ("Energy Inventory", "Materials and Supplies Inventory")
        for name, names in derivations.items():
            if name not in cells and (operands := same_filing_operands(cells, names)):
                cells[name] = derived(sum(cell["value"] for cell in operands), " + ".join(names), operands)
        if cik == "93410" and "Cash and Cash Equivalents" not in cells:
            operands = same_filing_operands(cells, (
                "Cash Flow Cash Balance", "Restricted Cash, Current", "Restricted Cash, Noncurrent",
            ))
            if operands:
                total, current, noncurrent = (cell["value"] for cell in operands)
                if min(current, noncurrent) >= 0 and total >= current + noncurrent:
                    cells["Cash and Cash Equivalents"] = derived(
                        total - current - noncurrent,
                        "Cash including restricted cash minus current and noncurrent restricted cash", operands,
                    )

    @cached_property
    def quarters(self):
        records = self.observations
        fiscal_ends = self.fiscal_ends(records)
        cik = str(self.payload["cik"] or "").lstrip("0")
        output = []
        for end, ordinal in sorted(fiscal_ends.items()):
            kind = {1: "quarter", 2: "q2-ytd", 3: "q3-ytd", 4: "annual"}[ordinal]
            candidates = {r["start"] for metric in ANCHORS for r in records[metric]
                          if r["end"] == end and r["kind"] == kind}
            prior = output[-1] if output else None
            quarter_days = (end - prior["end"]).days if prior else 0
            retail_fourth = (self.retail_q4 and ordinal == 4 and quarter_days in (112, 119)
                             and len(candidates) == 1 and prior and prior["fiscal_start"] in candidates
                             and (prior["end"].date() - date.fromisoformat(prior["fiscal_start"])).days == 251)
            adjacent = (prior and prior["quarter"] == (ordinal - 2) % 4 + 1
                        and (70 <= quarter_days <= 110 or retail_fourth))
            start = (prior["end"] + DAY).date().isoformat() if adjacent else None
            fiscal_start = next(iter(candidates)) if len(candidates) == 1 else None
            if ordinal == 1:
                start = fiscal_start if not start or start == fiscal_start else None
            elif not adjacent:
                starts = {r["start"] for metric in ANCHORS for r in records[metric]
                          if r["end"] == end and r["kind"] == "quarter"}
                start = next(iter(starts)) if len(starts) == 1 and ordinal != 4 else None
            if start and not (retail_fourth or 70 <= (end.date() - date.fromisoformat(start)).days + 1 <= 110):
                start = None

            cells = self.reported_cells(start, end)
            if ordinal > 1 and adjacent and fiscal_start and start and prior["fiscal_start"] == fiscal_start:
                for metric, index in self.indexed.items():
                    if metric in cells or metric in self.stocks or metric in NONADDITIVE:
                        continue
                    cell = self.derive_quarter(index, metric, end, ordinal, fiscal_start, output, cik)
                    if cell:
                        cells[metric] = cell
            self.add_modeling_derivations(cells)
            for metric, (left, right) in FORMULAS.items():
                if metric == "Free Cash Flow" and self.profile != "general":
                    cells[metric] = {"status": "inapplicable", "value": None}
                elif metric not in cells and all(cells.get(key, {}).get("value") is not None for key in (left, right)):
                    cells[metric] = derived(cells[left]["value"] - cells[right]["value"],
                                            f"{left} minus {right}", [cells[left], cells[right]])
            output.append({"end": end, "start": start, "fiscal_start": fiscal_start, "quarter": ordinal, "cells": cells})
        return output

    @staticmethod
    def derive_quarter(index, metric, end, ordinal, fiscal_start, output, cik):
        preceding = index.get((fiscal_start, output[-1]["end"]), [])
        current = index.get((fiscal_start, end), [])
        later = select_observation(current)
        if not later:
            return None
        earlier = select_observation(preceding)
        for operand in (later, earlier):
            if operand and operand.get("status") == "conflict":
                return source(operand, cik)
        if not later["accession"]:
            return None
        matching = [row for row in preceding if earlier and row["tag"] == earlier["tag"]
                    and row["value"] == earlier["value"] and row["accession"]
                    and row["filed"] <= later["filed"]]
        if earlier and (earlier["tag"] != later["tag"] or not matching):
            return None
        paired = min((row for row in matching if row["accession"] == later["accession"]),
                     key=observation_order, default=None)
        original = min(matching, key=observation_order, default=None)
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
        if any(cell and cell.get("conflict") for cell in values):
            return {"status": "missing", "value": None, "conflict": True,
                    "reason": "Conflicting observations in a preceding quarter."}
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
        if period == "annual":
            return self.format_annual(metrics, limit)
        result = []
        for index in range(max(0, len(self.quarters) - limit), len(self.quarters)):
            quarter = self.quarters[index]
            window = self.quarters[max(0, index - 3):index + 1]
            complete = (len(window) == 4 and consecutive(window)
                        and 350 <= (quarter["end"].date() - date.fromisoformat(window[0]["start"])).days <= 380)
            cells = {}
            for metric in metrics:
                cell = quarter["cells"].get(metric, {"status": "missing", "value": None})
                if period == "ttm" and metric not in self.stocks and cell["status"] != "inapplicable":
                    if metric in NONADDITIVE:
                        cell = self.direct_average(metric, window[0]["start"] if complete else None, quarter["end"])
                        cells[metric] = cell
                        continue
                    components = [item["cells"].get(metric) for item in window]
                    if any(item and item.get("conflict") for item in components):
                        cell = {"status": "missing", "value": None, "conflict": True,
                                "reason": "Conflicting observations in the four-quarter window."}
                    elif (complete and all(item and item["value"] is not None for item in components)
                          and len({frozenset(definition(item)) for item in components}) == 1):
                        cell = derived(sum(item["value"] for item in components),
                                       "Sum of four consecutive standalone fiscal quarters", components)
                    else:
                        cell = {"status": "missing", "value": None, "reason": "Four compatible quarters required"}
                if self.expanded and metric in METRICS and "unit" not in cell:
                    cell = {**cell, "unit": METRICS[metric].unit}
                cells[metric] = cell
            result.append({"end": quarter["end"].date().isoformat(), "quarter": quarter["quarter"],
                           "start": (window[0]["start"] if complete else None) if period == "ttm" else quarter["start"],
                           "cells": cells})
        return result


    def format_annual(self, metrics, limit):
        return [
            {"end": row["end"].date().isoformat(), "start": row["start"], "quarter": 4,
             "cells": {name: row["cells"].get(name, {"status": "missing", "value": None,
                                                    "unit": METRICS[name].unit if name in METRICS else "USD"})
                       for name in metrics}}
            for row in self.annual[-limit:]
        ]

    def direct_average(self, metric, start, end):
        record = select_observation(self.indexed[metric].get((start, end), [])) if start else None
        if record:
            return source(record, str(self.payload["cik"] or "").lstrip("0"))
        return {"status": "inapplicable" if start else "missing", "value": None, "unit": "shares",
                "reason": ("A weighted-average EPS denominator requires an exact reported twelve-month period"
                           if start else "Four eligible quarters are required to identify the window")}



def same_filing_operands(cells, names):
    operands = [cells.get(name) for name in names]
    if (all(cell and cell["status"] == "reported" and cell["accession"] for cell in operands)
            and len({cell["accession"] for cell in operands}) == 1):
        return operands
    return None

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
