"""Annual, year-end corporate DCF. Amounts are USD, rates are fractions."""
from math import fsum, isfinite


def component_wacc(risk_free, premium, beta, debt_cost, tax, equity, debt, preferred, preferred_cost):
    if not (-1 <= risk_free <= 1 and 0 <= premium <= 1 and -5 <= beta <= 10
            and 0 <= debt_cost <= 1 and 0 <= tax <= 1
            and (preferred_cost is None or 0 <= preferred_cost <= 1)):
        raise ValueError("Capital cost assumptions exceed the supported ranges.")
    if not all(0 <= capital <= 1e15 for capital in (equity, debt, preferred)):
        raise ValueError("Market capital amounts must be finite and between zero and 1 quadrillion USD.")
    total = fsum((equity, debt, preferred))
    if min(equity, debt, preferred) < 0 or total <= 0:
        raise ValueError("Supply nonnegative market capital amounts and positive total capital.")
    if preferred and preferred_cost is None:
        raise ValueError("Supply the cost of preferred capital.")
    weights = {"equity": equity / total, "debt": debt / total, "preferred": preferred / total}
    equity_cost = risk_free + beta * premium
    after_tax = debt_cost * (1 - tax)
    rate = fsum((weights["equity"] * equity_cost, weights["debt"] * after_tax,
                 weights["preferred"] * (preferred_cost or 0)))
    if not 0 < rate <= 1:
        raise ValueError("Calculated WACC must be positive and at most 100%.")
    return {"rate": rate, "weights": weights, "cost_of_equity": equity_cost, "after_tax_debt_cost": after_tax}


def discount(rows, rate, method, terminal_input):
    if not 1 <= len(rows) <= 5:
        raise ValueError("Supply one to five annual FCFF rows.")
    if not 0 < rate <= 1:
        raise ValueError("WACC must be positive and at most 100%.")
    last = rows[-1]
    if method == "growth":
        if not -1 < terminal_input < rate or rate - terminal_input < 1e-12:
            raise ValueError("Growth must exceed −100% and be below WACC.")
        metric = last["fcff"]
        if metric <= 0:
            raise ValueError("Perpetuity growth requires positive final FCFF.")
        terminal = metric * (1 + terminal_input) / (rate - terminal_input)
    elif method in ("ev_ebit", "ev_ebitda"):
        if not 0 < terminal_input <= 100:
            raise ValueError("Exit multiple must be positive and at most 100×.")
        metric = last["ebit"] + (last["da"] if method == "ev_ebitda" else 0)
        if metric <= 0:
            raise ValueError("The selected terminal earnings metric must be positive.")
        terminal = metric * terminal_input
    else:
        raise ValueError("Unsupported terminal method.")
    schedule = []
    for t, row in enumerate(rows, 1):
        factor = (1 + rate) ** -t
        schedule.append({"year": row["year"], "fcff": row["fcff"], "discount_factor": factor,
                         "present_value": row["fcff"] * factor})
    pv_flows = fsum(line["present_value"] for line in schedule)
    pv_terminal = terminal * schedule[-1]["discount_factor"]
    ev = pv_flows + pv_terminal
    share = pv_terminal / ev if ev > 0 else None
    if not all(isfinite(x) for x in (ev, pv_terminal, terminal, pv_flows, share or 0)):
        raise ValueError("Valuation exceeds the supported numerical range.")
    return {"schedule": schedule, "pv_fcff": pv_flows, "terminal_metric": metric, "terminal_value": terminal,
            "pv_terminal": pv_terminal, "enterprise_value": ev, "terminal_share": share}


BRIDGE_SIGNS = {"cash": 1, "nonoperating_assets": 1, "debt": -1, "preferred": -1, "nci": -1, "other_claims": -1}


def equity_bridge(enterprise_value, amounts):
    missing = [key for key in BRIDGE_SIGNS if amounts.get(key) is None]
    equity = None if missing else fsum([enterprise_value] + [amounts[k] * sign for k, sign in BRIDGE_SIGNS.items()])
    shares = amounts.get("shares")
    per_share = equity / shares if equity is not None and shares is not None and shares >= 1 else None
    return equity, per_share, missing


def sensitivity(rows, rate, method, terminal_input, grid):
    cells = []
    for i in range(-grid.wacc_steps, grid.wacc_steps + 1):
        for j in range(-grid.terminal_steps, grid.terminal_steps + 1):
            wacc = rate + i * grid.wacc_increment
            terminal = terminal_input + j * grid.terminal_increment
            try:
                ev = discount(rows, wacc, method, terminal)["enterprise_value"]
                reason = None
            except ValueError as error:
                ev, reason = None, str(error)
            cells.append(dict(wacc=wacc, terminal_input=terminal, base=i == j == 0,
                              enterprise_value=ev, reason=reason))
    return cells
