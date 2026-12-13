from collections import defaultdict
from math import isclose

from pandas import Timestamp

from src.financial_processor import observation_order
from src.modeling_metrics import ALL_METRICS, FINANCIALS
from src.period_statements import DAY, consecutive, definition


def outcome(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def identity(name, cells, terms, *, excluded=False):
    if excluded:
        return outcome(name, "inapplicable", "This presentation is outside the issuer's industry scope.")
    evidence = [(cells.get(metric), sign) for metric, sign in terms]
    if not all(cell and cell["status"] == "reported" and cell.get("accession") for cell, _ in evidence):
        return outcome(name, "unavailable", "Independently reported operands are required.")
    if len({cell["accession"] for cell, _ in evidence}) != 1:
        return outcome(name, "unavailable", "Operands do not share the same filing.")
    if {cell["unit"] for cell, _ in evidence} != {"USD"}:
        return outcome(name, "failed", "Operands have incompatible units.")
    residual = sum(cell["value"] * sign for cell, sign in evidence)
    tolerance = max(1, max(abs(cell["value"]) for cell, _ in evidence) * 1e-6)
    return outcome(name, "passed" if abs(residual) <= tolerance else "failed",
                   f"Residual USD {residual:g}; tolerance USD {tolerance:g}.")


def context_checks(engine, row):
    end = row["end"]
    contexts = defaultdict(set)
    periods = defaultdict(set)
    vintages = defaultdict(set)
    expected = {}
    for metric, observations in engine.observations.items():
        spec = ALL_METRICS.get(metric)
        for fact in observations:
            if fact["end"] != end:
                continue
            key = (fact["tag"], fact["unit"], fact["end"], fact["start"])
            contexts[(*key, fact["accession"])].add(fact["value"])
            periods[(fact["tag"], fact["unit"], fact["kind"], fact["accession"])].add(fact["start"])
            vintages[key].add((fact["accession"], fact["value"]))
        if metric in row["cells"] and row["cells"][metric]["value"] is not None:
            expected[metric] = spec.unit if spec else "USD"

    conflicts = sum(len(values) > 1 for values in contexts.values())
    overlaps = sum(len(starts) > 1 for starts in periods.values())
    revisions = sum(len({value for _, value in values}) > 1 and len({acc for acc, _ in values}) > 1
                    for values in vintages.values())
    bad_units = [metric for metric, unit in expected.items() if row["cells"][metric]["unit"] != unit]
    tags = {tag: ALL_METRICS[metric].unit if metric in ALL_METRICS else "USD"
            for metric, names in engine.metrics.items() for tag in names}
    gaap = engine.payload["facts"]["us-gaap"]
    date = end.date().isoformat()
    excluded_units = sorted({unit for tag, required in tags.items()
                             for unit, observations in gaap.get(tag, {}).get("units", {}).items()
                             if unit != required and any(fact.get("end") == date for fact in observations)})
    return [
        outcome("Duplicate fact conflicts", "failed" if conflicts else "passed" if contexts else "unavailable",
                f"{conflicts} exact contexts contain conflicting values within one accession."),
        outcome("Overlapping duration contexts", "failed" if overlaps else "passed" if periods else "unavailable",
                f"{overlaps} same-end, same-duration-class contexts have overlapping starts in one accession."),
        outcome("Selected units and currency", "failed" if bad_units else "passed" if expected else "unavailable",
                "Expected USD and shares. Excluded source units: " + (", ".join(excluded_units) or "none") + "."),
        outcome("Restatement and filing lineage", "unavailable" if revisions or not contexts else "passed",
                f"{revisions} revised contexts require filing-level confirmation before cross-vintage arithmetic."),
    ]


def annual_consistency(engine, annual, metric):
    name = "Annual and quarterly " + metric.lower()
    if metric == "Operating Income" and engine.profile in FINANCIALS:
        return outcome(name, "inapplicable", "Operating income comparison is excluded for this industry profile.")
    end = annual["end"]
    window = [row for row in engine.quarters if row["end"] <= end][-4:]
    fiscal = annual["cells"].get(metric)
    quarters = [row["cells"].get(metric) for row in window]
    if (len(window) != 4 or window[-1]["end"] != end or not consecutive(window)
            or annual["start"] != window[0]["start"] or not fiscal
            or not all(cell and cell["status"] == "reported" and definition(cell) == definition(fiscal)
                       for cell in quarters)):
        return outcome(name, "unavailable", "Requires four independent reported quarters on the annual basis.")
    if (fiscal["status"] != "reported" or not fiscal.get("accession")
            or any(not cell.get("accession") or cell["filed"] > fiscal["filed"] for cell in quarters)):
        return outcome(name, "unavailable", "Quarterly and annual filing vintages cannot be aligned.")
    residual = fiscal["value"] - sum(cell["value"] for cell in quarters)
    return outcome(name, "passed" if isclose(residual, 0, abs_tol=max(1, abs(fiscal["value"]) * 1e-6)) else "failed",
                   f"Annual less four reported quarters: USD {residual:g}.")


def validate_periods(engine, period, limit):
    annual = period == "annual"
    rows = engine.annual if annual else engine.quarters
    response = []
    for row in rows[-limit:]:
        cells = row["cells"]
        financial = engine.profile in FINANCIALS
        balance = [("Total Assets", 1), ("Total Liabilities", -1), ("Consolidated Equity", -1)]
        # Use parent equity only if the filing reports zero NCI. Temporary equity
        # is included only when independently reported.
        if "Consolidated Equity" not in cells and cells.get("Noncontrolling Interests", {}).get("value") == 0:
            balance[2] = ("Shareholder Equity", -1)
            balance.append(("Noncontrolling Interests", -1))
        if "Redeemable Noncontrolling Interests" in cells:
            balance.append(("Redeemable Noncontrolling Interests", -1))
        cash_change = ("Cash Change Including Disposal Group" if "Cash Change Including Disposal Group" in cells
                       else "Cash Flow Cash Change")
        activity = [("Operating Cash Flow", 1), ("Investing Cash Flow", 1), ("Financing Cash Flow", 1)]
        inclusive_activity = identity("Cash flow activity reconciliation", cells,
                                      [*activity, ("Cash FX Effect", 1), (cash_change, -1)])
        if inclusive_activity["status"] == "unavailable" and cash_change != "Cash Change Including Disposal Group":
            excluding_fx = identity("Cash flow activity reconciliation", cells,
                                    [*activity, ("Cash Change Excluding FX", -1)])
            if excluding_fx["status"] != "unavailable":
                inclusive_activity = {**excluding_fx, "detail": "Reported cash change before FX. " + excluding_fx["detail"]}
        checks = [
            identity("Balance sheet identity", cells, balance),
            identity("Gross profit reconciliation", cells, [
                ("Revenue", 1), ("Cost of Revenue", -1), ("Gross Profit", -1),
            ], excluded=financial),
            identity("Long-term debt components", cells, [
                ("Total Long-Term Debt", 1), ("Current Portion of Long-Term Debt", -1),
                ("Long-Term Debt, Noncurrent", -1),
            ]),
            identity("Current debt components", cells, [
                ("Current Debt", 1), ("Short-Term Borrowings", -1), ("Current Portion of Long-Term Debt", -1),
            ]),
            inclusive_activity,
            cash_rollforward(engine, row),
        ]
        if annual:
            checks.extend(annual_consistency(engine, row, metric) for metric in
                          ("Revenue", "Operating Income", "Operating Cash Flow", "Gross Capital Expenditure"))
        checks.extend(context_checks(engine, row))
        response.append({"end": row["end"].date().isoformat(), "checks": checks})
    return response


def cash_rollforward(engine, row):
    name = "Cash flow cash balance rollforward"
    closing = row["cells"].get("Cash Flow Cash Balance")
    change = row["cells"].get("Cash Flow Cash Change")
    if closing and change and row["start"]:
        opening_date = Timestamp(row["start"]) - DAY
        candidates = [item for item in engine.indexed["Cash Flow Cash Balance"].get((None, opening_date), [])
                      if item["accession"] == closing.get("accession")]
        if candidates and len({item["value"] for item in candidates}) == 1:
            opening = {"status": "reported", **min(candidates, key=observation_order)}
            return identity(name, {"closing": closing, "opening": opening, "change": change},
                            [("closing", 1), ("opening", -1), ("change", -1)])
    return outcome(name, "unavailable", "Requires opening and closing cash on the cash-flow basis and a same-filing change.")
