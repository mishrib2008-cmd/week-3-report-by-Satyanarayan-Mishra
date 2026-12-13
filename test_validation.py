"""Checks the engine against the report figures at 0.1 % tolerance.

Figures that the equations do not reproduce are strict xfails: they are listed,
not hidden, and the suite fails if one starts matching without being reviewed.
"""
from dataclasses import replace
import math
import pytest
import physics_engine as pe

TOL = 0.001
NOT_REPRODUCED = {
    ("baseline", "thrust"): "nozzle station data sum to about 111.9 kN",
    ("baseline", "tsfc"): "follows from the thrust mismatch",
    ("revised", "thrust"): "calibrated cycle gives about 93 kN",
    ("revised", "tsfc"): "calibrated cycle gives about 37.1",
    ("revised", "A9"): "unchoked nozzle needs about 0.246 m2",
    ("revised", "D9"): "follows from A9",
}
PRESET = {"baseline": "Initial Week 3 Baseline", "revised": "Revised Step 4 Model"}


def cases():
    out = []
    for key, values in pe.REPORT_VALUES.items():
        for name, expected in values.items():
            reason = NOT_REPRODUCED.get((key, name))
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            out.append(pytest.param(key, name, expected, marks=marks, id=f"{key}-{name}"))
    return out


@pytest.mark.parametrize("key,name,expected", cases())
def test_report_value(key, name, expected):
    values = pe.flat_values(pe.solve(pe.PRESETS[PRESET[key]]))
    if name == "L_comb":  # 0.3655 m is reported to three decimals as 0.366
        assert values[name] == pytest.approx(expected, abs=0.0005 + 1e-9)
    else:
        assert values[name] == pytest.approx(expected, rel=TOL)


def test_fan_error():
    r = pe.solve(pe.PRESETS[PRESET["revised"]])
    assert pe.percent_error(r["D_fan"], 1.735) == pytest.approx(-1.72, abs=0.02)


def test_recorded_data_flagged_unphysical():
    assert pe.solve(pe.PRESETS[PRESET["baseline"]])["warnings"]
    assert not pe.solve(pe.PRESETS[PRESET["revised"]])["warnings"]


def test_calibrated_shaft_balance():
    i = pe.PRESETS[PRESET["revised"]]
    r = pe.solve(i)
    s = r["stations"]
    m_hpt = s["4"]["mdot"]
    bleed = i.bleed * r["m_core"]
    rotor_exit = (r["m_gas"] * pe.CP_G * s["45"]["Tt"] - bleed * pe.CP_A * s["3"]["Tt"]) / (m_hpt * pe.CP_G)
    hpt = pe.ETA_MECH * m_hpt * pe.CP_G * (i.tt4 - rotor_exit)
    assert hpt == pytest.approx(r["m_core"] * pe.CP_A * (s["3"]["Tt"] - s["25"]["Tt"]))


def test_tip_mach_limit():
    revised = pe.PRESETS[PRESET["revised"]]
    assert pe.solve(revised)["tip_mach"] > pe.TIP_MACH_LIMIT
    assert pe.solve(replace(revised, n1_percent=86))["tip_mach"] < pe.TIP_MACH_LIMIT


@pytest.mark.parametrize("field,value", [("tt4", 15.0), ("m_total", -1), ("bleed", 6.0)])
def test_unit_checks(field, value):
    with pytest.raises(ValueError):
        pe.solve(replace(pe.Inputs(), **{field: value}))
