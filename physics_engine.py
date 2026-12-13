"""Sizing engine for a CFM56-5B class two-spool turbofan at sea-level static takeoff.

Units are SI. Pressures are in kPa, temperatures in K, thrust in kN and
TSFC in kg/(kN.h). Every output is computed; report figures live only in
REPORT_VALUES so that tests can compare against them.

Two cycle modes:
  "recorded"    Week 2 temperature and pressure ratios, scaled with the inputs.
  "calibrated"  Step 4 component efficiencies with a work-balanced cycle.
"""
from dataclasses import dataclass, replace
import math

R = 287.0
GAMMA_A, CP_A = 1.40, 1005.0
GAMMA_G, CP_G = 1.33, 1148.0
Q_LHV = 43.1e6
ETA_BURNER, ETA_MECH = 0.995, 0.99
P_AMB, T_AMB = 101.325, 288.15
INLET_RECOVERY, BURNER_PR, DUCT_PR = 0.99, 0.95, 0.98
CORE_COWL_D, REF_CORE_FLOW = 0.90, 300.0 / 6.4
HPT_MEAN_RADIUS, N1_RPM, N2_RPM = 0.28, 5000.0, 14460.0
BLADE_DENSITY, BLADE_TAPER, BLADE_LIMIT = 8220.0, 0.72, 450.0
CASE_RADIUS, CASE_THICKNESS, CASE_LIMIT = 0.32, 0.004, 520.0
TIP_MACH_LIMIT = 1.35
V_REF, TAU_RES = 21.5, 0.017
LENGTH_MODULES = {"Fan": 0.45, "Booster and HPC": 0.92, "Combustor": 0.37,
                  "Turbines": 0.68, "Exhaust frame": 0.26}
STATION_NAMES = {"2": "Fan face", "13": "Bypass entry", "25": "HPC entry", "3": "HPC exit",
                 "4": "Burner exit", "45": "HPT exit", "5": "LPT exit",
                 "9": "Core nozzle exit", "8": "Bypass nozzle exit"}

PUBLISHED = {
    "fan_diameter": 1.735,   # secondary data (68.3 in); not listed in the TCDS
    "length": 2.600,         # EASA TCDS E.003
    "thrust_min": 104.53,    # TCDS, 5B6 takeoff
    "thrust_max": 120.10,    # TCDS, 5B4 takeoff
    "tsfc": 33.2,            # secondary data; not listed in the TCDS
}

# Figures quoted in the Week 2 report and Week 3 brief, used only for comparison.
REPORT_VALUES = {
    "baseline": {"m_core": 46.88, "m_byp": 253.12, "m_gas": 48.22, "A2": 1.6829,
                 "A13": 0.9818, "A25": 0.1818, "A3": 0.0197, "A4": 0.0793, "A45": 0.0925,
                 "A5": 0.1794, "A9": 0.1258, "A8": 0.7010, "D_fan": 1.545, "D9": 0.400,
                 "D8": 1.305, "A_ref": 0.1464, "L_comb": 0.366, "length": 2.68,
                 "blade_stress": 171.3, "hoop_stress": 241.3,
                 "thrust": 108.96, "tsfc": 44.30},
    "revised": {"A2_geom": 2.019, "D_fan": 1.705, "thrust": 102.3, "tsfc": 38.47,
                "A9": 0.1620, "D9": 0.454},
}


@dataclass(frozen=True)
class Inputs:
    """Design inputs. Efficiencies and Cv apply to the calibrated mode only (Cv also to thrust)."""
    mode: str = "recorded"
    m_total: float = 300.0
    bpr: float = 5.4
    opr: float = 32.0
    pi_fan: float = 1.70
    tt4: float = 1650.0
    m2: float = 0.500
    kb: float = 1.00
    nu: float = 0.32
    bleed: float = 0.0
    n1_percent: float = 100.0
    eta_fan: float = 0.92
    eta_hpc: float = 0.90
    eta_hpt: float = 0.91
    eta_lpt: float = 0.93
    cv: float = 1.0

    def validate(self):
        """Reject inputs with wrong units or outside the model's range."""
        limits = {"m_total": (100, 800), "bpr": (2, 12), "opr": (10, 50), "pi_fan": (1.2, 2.2),
                  "tt4": (1100, 2000), "m2": (0.2, 0.8), "kb": (0.8, 1.0), "nu": (0.2, 0.5),
                  "bleed": (0.0, 0.15), "n1_percent": (20, 104), "eta_fan": (0.7, 1),
                  "eta_hpc": (0.7, 1), "eta_hpt": (0.7, 1), "eta_lpt": (0.7, 1), "cv": (0.9, 1)}
        if self.mode not in ("recorded", "calibrated"):
            raise ValueError("mode must be 'recorded' or 'calibrated'")
        for name, (lo, hi) in limits.items():
            value = getattr(self, name)
            if not lo <= value <= hi:
                raise ValueError(f"{name}={value} is outside {lo} to {hi} (check units)")


PRESETS = {
    "Initial Week 3 Baseline": Inputs(),
    "Revised Step 4 Model": Inputs(mode="calibrated", tt4=1510.0, m2=0.415, kb=0.96,
                                   nu=0.34, bleed=0.06, cv=0.985),
}


def station(name, mach, gamma, tt, pt, mdot):
    """Static state, velocity and flow area from total state, Mach number and mass flow."""
    f = 1 + (gamma - 1) / 2 * mach ** 2
    ts = tt / f
    ps = pt / f ** (gamma / (gamma - 1))
    rho = ps * 1000 / (R * ts)
    a = math.sqrt(gamma * R * ts)
    v = mach * a
    return {"station": name, "M": mach, "gamma": gamma, "Tt": tt, "Pt": pt, "mdot": mdot,
            "Ts": ts, "Ps": ps, "rho": rho, "a": a, "V": v, "A": mdot / (rho * v)}


def _nozzle_mach(pt, gamma, label):
    """Convergent nozzle exit Mach number, choked at 1."""
    critical = ((gamma + 1) / 2) ** (gamma / (gamma - 1))
    if pt / P_AMB >= critical:
        return 1.0
    if pt / P_AMB < 1.02:
        raise ValueError(f"{label} nozzle pressure is too close to ambient. Raise Tt4 or lower bleed.")
    return math.sqrt(2 / (gamma - 1) * ((pt / P_AMB) ** ((gamma - 1) / gamma) - 1))


def solve(i: Inputs) -> dict:
    """Run the cycle and size all nine stations."""
    i.validate()
    ex_a, ex_g = (GAMMA_A - 1) / GAMMA_A, (GAMMA_G - 1) / GAMMA_G
    m_core = i.m_total / (1 + i.bpr)
    m_byp = i.m_total - m_core
    pt2 = P_AMB * INLET_RECOVERY
    pt13, pt3 = i.pi_fan * pt2, i.opr * pt2
    pt4 = BURNER_PR * pt3
    m_bleed = i.bleed * m_core
    m_burn = m_core - m_bleed

    if i.mode == "recorded":
        # Week 2 fan exit 340.6 K and HPC exit 718.1 K, expressed as ratios.
        tt25 = T_AMB * (1 + (340.6 / T_AMB - 1) * (i.pi_fan ** ex_a - 1) / (1.70 ** ex_a - 1))
        base_pr = 32 / 1.70
        tt3 = tt25 * (1 + (718.1 / 340.6 - 1) * ((i.opr / i.pi_fan) ** ex_a - 1)
                      / (base_pr ** ex_a - 1))
    else:
        tt25 = T_AMB * (1 + (i.pi_fan ** ex_a - 1) / i.eta_fan)
        tt3 = tt25 * (1 + ((pt3 / pt13) ** ex_a - 1) / i.eta_hpc)

    if i.tt4 <= tt3:
        raise ValueError("Tt4 must exceed the compressor exit temperature.")
    m_fuel = m_burn * (CP_G * i.tt4 - CP_A * tt3) / (ETA_BURNER * Q_LHV - CP_G * i.tt4)
    m_hpt = m_burn + m_fuel
    m_gas = m_hpt + m_bleed

    if i.mode == "recorded":
        tt45 = i.tt4 * 1280.4 / 1650.0
        tt5 = tt45 * 992.0 / 1280.4
        pt45 = pt4 * 962.1 / 3049.5
        pt5 = pt45 * 310.3 / 962.1
    else:
        dt_hpt = m_core * CP_A * (tt3 - tt25) / (ETA_MECH * m_hpt * CP_G)
        base = 1 - dt_hpt / (i.eta_hpt * i.tt4)
        if base <= 0:
            raise ValueError("HPT cannot drive the compressor at these inputs.")
        pt45 = pt4 * base ** (1 / ex_g)
        tt45 = (m_hpt * CP_G * (i.tt4 - dt_hpt) + m_bleed * CP_A * tt3) / (m_gas * CP_G)
        dt_lpt = i.m_total * CP_A * (tt25 - T_AMB) / (ETA_MECH * m_gas * CP_G)
        base = 1 - dt_lpt / (i.eta_lpt * tt45)
        if base <= 0:
            raise ValueError("LPT cannot drive the fan at these inputs.")
        tt5 = tt45 - dt_lpt
        pt5 = pt45 * base ** (1 / ex_g)

    pt7, pt8 = DUCT_PR * pt5, DUCT_PR * pt13
    st = {
        "2": station("2", i.m2, GAMMA_A, T_AMB, pt2, i.m_total),
        "13": station("13", 0.450, GAMMA_A, tt25, pt13, m_byp),
        "25": station("25", 0.450, GAMMA_A, tt25, pt13, m_core),
        "3": station("3", 0.300, GAMMA_A, tt3, pt3, m_core),
        "4": station("4", 0.120, GAMMA_G, i.tt4, pt4, m_hpt),
        "45": station("45", 0.300, GAMMA_G, tt45, pt45, m_gas),
        "5": station("5", 0.450, GAMMA_G, tt5, pt5, m_gas),
        "9": station("9", _nozzle_mach(pt7, GAMMA_G, "Core"), GAMMA_G, tt5, pt7, m_gas),
        "8": station("8", _nozzle_mach(pt8, GAMMA_A, "Bypass"), GAMMA_A, tt25, pt8, m_byp),
    }

    def thrust(s):
        return (s["mdot"] * i.cv * s["V"] + (s["Ps"] - P_AMB) * 1000 * s["A"]) / 1000

    f_core, f_byp = thrust(st["9"]), thrust(st["8"])
    f_net = f_core + f_byp

    a2_geom = st["2"]["A"] / i.kb
    d_fan = math.sqrt(4 * a2_geom / (math.pi * (1 - i.nu ** 2)))
    d9 = math.sqrt(4 * st["9"]["A"] / math.pi)
    cowl = CORE_COWL_D * math.sqrt(m_core / REF_CORE_FLOW)
    d8 = math.sqrt(4 * st["8"]["A"] / math.pi + cowl ** 2)

    omega = 2 * math.pi * N2_RPM / 60
    blade_height = st["4"]["A"] / (2 * math.pi * HPT_MEAN_RADIUS)
    blade = BLADE_DENSITY * omega ** 2 * HPT_MEAN_RADIUS * blade_height * BLADE_TAPER / 1e6
    hoop = st["3"]["Ps"] / 1000 * CASE_RADIUS / CASE_THICKNESS
    u_tip = math.pi * d_fan * N1_RPM * i.n1_percent / 100 / 60
    tip_mach = math.hypot(u_tip, st["2"]["V"]) / st["2"]["a"]
    tt3_ideal = tt25 * (pt3 / pt13) ** ex_a

    warnings = []
    if tt3 < tt3_ideal:
        warnings.append(f"Compressor exit Tt3 = {tt3:.1f} K is below the isentropic value "
                        f"{tt3_ideal:.1f} K, so these recorded data are not physical.")
    return {
        "inputs": i, "stations": st, "warnings": warnings,
        "m_core": m_core, "m_byp": m_byp, "m_gas": m_gas, "m_fuel": m_fuel,
        "thrust_core": f_core, "thrust_bypass": f_byp, "thrust": f_net,
        "tsfc": m_fuel * 3600 / f_net,
        "A2_geom": a2_geom, "D_fan": d_fan, "D9": d9, "D8": d8, "core_cowl": cowl,
        "A_ref": m_core / (st["3"]["rho"] * V_REF), "L_comb": V_REF * TAU_RES,
        "length": sum(LENGTH_MODULES.values()),
        "blade_height": blade_height, "blade_stress": blade, "hoop_stress": hoop,
        "tip_mach": tip_mach,
    }


def percent_error(value, reference):
    """Signed error of value against reference, in percent."""
    return (value - reference) / reference * 100


def flat_values(result):
    """Result with station areas exposed as A2, A13 and so on."""
    return {**result, **{f"A{k}": s["A"] for k, s in result["stations"].items()}}


def compare_to_report(preset_name):
    """Rows of (quantity, computed, reported, error %) for one preset."""
    key = "baseline" if preset_name.startswith("Initial") else "revised"
    values = flat_values(solve(PRESETS[preset_name]))
    return [(k, values[k], v, percent_error(values[k], v)) for k, v in REPORT_VALUES[key].items()]


def worked_equations(result, key):
    """(symbolic, substituted) LaTeX pairs for one station."""
    s, i = result["stations"][key], result["inputs"]
    g = s["gamma"]
    f = 1 + (g - 1) / 2 * s["M"] ** 2
    out = [
        (r"f = 1+\frac{\gamma-1}{2}M^2", rf"f = 1+\frac{{{g}-1}}{{2}}({s['M']:.4f})^2 = {f:.5f}"),
        (r"T_s = T_t/f", rf"T_s = {s['Tt']:.2f}/{f:.5f} = {s['Ts']:.2f}\ \mathrm{{K}}"),
        (r"P_s = P_t/f^{\gamma/(\gamma-1)}",
         rf"P_s = {s['Pt']:.2f}/{f:.5f}^{{{g/(g-1):.4f}}} = {s['Ps']:.2f}\ \mathrm{{kPa}}"),
        (r"\rho = P_s/(R\,T_s)",
         rf"\rho = {s['Ps']*1000:.0f}/(287\times{s['Ts']:.2f}) = {s['rho']:.4f}\ \mathrm{{kg/m^3}}"),
        (r"a = \sqrt{\gamma R T_s}",
         rf"a = \sqrt{{{g}\times287\times{s['Ts']:.2f}}} = {s['a']:.2f}\ \mathrm{{m/s}}"),
        (r"V = M a", rf"V = {s['M']:.4f}\times{s['a']:.2f} = {s['V']:.2f}\ \mathrm{{m/s}}"),
        (r"A = \dot m/(\rho V)",
         rf"A = {s['mdot']:.3f}/({s['rho']:.4f}\times{s['V']:.2f}) = {s['A']:.4f}\ \mathrm{{m^2}}"),
    ]
    if key == "2":
        out.append((r"D = \sqrt{\frac{4A/K_b}{\pi(1-\nu^2)}}",
                    rf"D = \sqrt{{\frac{{4\times{s['A']:.4f}/{i.kb:.2f}}}{{\pi(1-{i.nu:.2f}^2)}}}}"
                    rf" = {result['D_fan']:.3f}\ \mathrm{{m}}"))
    return out


def _self_test():
    """Physics identities that must hold for every preset."""
    for preset in PRESETS.values():
        r = solve(preset)
        assert math.isclose(r["m_core"] + r["m_byp"], preset.m_total)
        assert math.isclose(r["m_gas"], r["m_core"] + r["m_fuel"])
        for s in r["stations"].values():
            assert s["Ts"] < s["Tt"] and s["Ps"] < s["Pt"]
            assert math.isclose(s["rho"] * s["V"] * s["A"], s["mdot"])


_self_test()
