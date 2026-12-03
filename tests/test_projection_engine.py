import pytest

from src.projection_engine import project


def test_hand_calculated_projection_with_working_capital_release_and_loss():
    rows = project(2025, 100, -10, [
        dict(growth=.10, operating_margin=.20, tax_rate=.25, da_ratio=.04, capex_ratio=.08, working_capital_ratio=-.15),
        dict(growth=-.20, operating_margin=-.10, tax_rate=0, da_ratio=.05, capex_ratio=.2, working_capital_ratio=-.05),
    ])
    assert rows[0] == pytest.approx(dict(year=2026, revenue=110, ebit=22, operating_tax=5.5, nopat=16.5, da=4.4,
                                        gross_capex=8.8, working_capital=-16.5, change_working_capital=-6.5, fcff=18.6))
    assert rows[1] == pytest.approx(dict(year=2027, revenue=88, ebit=-8.8, operating_tax=0, nopat=-8.8, da=4.4,
                                        gross_capex=17.6, working_capital=-4.4, change_working_capital=12.1, fcff=-34.1))


def test_statistical_revenue_used_without_rewriting_negative_operating_results():
    assumptions = [dict(operating_margin=-.25, tax_rate=.2, da_ratio=0, capex_ratio=0, working_capital_ratio=0)]
    row = project(2025, 300, 0, assumptions, forecast=[80])[0]
    assert row["operating_tax"] == -4
    assert row["fcff"] == -16
    with pytest.raises(ValueError, match="length"):
        project(2025, 300, 0, assumptions, forecast=[])
    with pytest.raises(ValueError, match="negative revenue"):
        project(2025, 300, 0, assumptions, forecast=[-1])
