from types import SimpleNamespace

import pytest

from src.valuation_engine import component_wacc, discount, equity_bridge, sensitivity


def test_negative_flows_and_signed_common_residual():
    rows = [dict(year=1, fcff=-200, ebit=-100, da=5), dict(year=2, fcff=10, ebit=5, da=1)]
    result = discount(rows, .1, "ev_ebitda", 2)
    assert result["pv_fcff"] == pytest.approx(-200/1.1 + 10/1.21)
    assert result["enterprise_value"] < 0 and result["terminal_share"] is None
    bridge = dict(cash=0, nonoperating_assets=0, debt=20, preferred=0, nci=0, other_claims=0, shares=2)
    assert equity_bridge(10, bridge) == (-10, -5, [])
    bridge["cash"] = None
    assert equity_bridge(10, bridge) == (None, None, ["cash"])
    bridge.update(cash=0, shares=None)
    assert equity_bridge(10, bridge) == (-10, None, [])


@pytest.mark.parametrize("method,value,rate", [("growth", .1, .1), ("growth", -1, .1), ("growth", 0, 0),
                                               ("growth", 0, float("inf")), ("ev_ebit", 0, .1),
                                               ("ev_sales", 2, .1), ("ev_ebitda", 101, .1)])
def test_invalid_discount_assumptions(method, value, rate):
    with pytest.raises(ValueError):
        discount([dict(year=1, fcff=1, ebit=1, da=0)], rate, method, value)


@pytest.mark.parametrize("method", ["growth", "ev_ebit", "ev_ebitda"])
def test_nonpositive_terminal_measure(method):
    with pytest.raises(ValueError, match="positive"):
        discount([dict(year=1, fcff=-1, ebit=-1, da=1)], .1, method, .02)


def test_grid_recalculates_each_cell_including_infeasible_pairs():
    rows = [dict(year=1, fcff=10, ebit=12, da=3)]
    grid = SimpleNamespace(wacc_steps=5, terminal_steps=5, wacc_increment=.01, terminal_increment=.01)
    cells = sensitivity(rows, .06, "growth", .05, grid)
    assert len(cells) == 121 and sum(c["base"] for c in cells) == 1
    for cell in cells:
        r, g = cell["wacc"], cell["terminal_input"]
        if r-g < 1e-12:
            assert cell["enterprise_value"] is None and cell["reason"]
        else:
            # One explicit year plus a growing perpetuity collapses to FCFF1/(r-g).
            assert cell["enterprise_value"] == pytest.approx(10/(r-g))
    assert sum(c["reason"] is not None for c in cells) == 55


def test_wacc_market_weights_and_explicit_zero_preferred():
    args = dict(risk_free=.04, premium=.05, beta=1, debt_cost=.06, tax=.25, equity=3, debt=1, preferred=0, preferred_cost=None)
    result = component_wacc(**args)
    assert result["rate"] == pytest.approx(.75*.09+.25*.045)
    assert result["weights"] == dict(equity=.75, debt=.25, preferred=0)
    for invalid in (dict(equity=0, debt=0), dict(preferred=1), dict(tax=1.1), dict(debt=-1), dict(beta=float("nan"))):
        with pytest.raises(ValueError):
            component_wacc(**{**args, **invalid})
