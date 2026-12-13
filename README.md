# Week 3 propulsion sizing and validation (CFM56-5B class)

Author: Satyanarayan Mishra

## Architecture

```
physics_engine.py  cycle, nine-station sizing, structural checks (no UI code)
        |-- app.py             Streamlit + Plotly dashboard
        |-- test_validation.py pytest comparison with report figures
.streamlit/config.toml         dark navy theme
```

## Governing equations

- Statics: `Ts = Tt / f`, `Ps = Pt / f^(γ/(γ-1))`, `f = 1 + (γ-1)M²/2`
- Continuity: `ρ = Ps/(R Ts)`, `A = ṁ/(ρ M √(γ R Ts))`
- Fan: `D = √(4(A2/Kb) / (π(1-ν²)))`
- Fuel: `ṁf = ṁb (cpg Tt4 - cpa Tt3) / (ηb LHV - cpg Tt4)`
- Thrust: `F = ṁ Cv V + (Ps - P0) A`; `TSFC = 3600 ṁf / F`
- Stress: `σ = ρm ω² rm hb K` (blade), `σ = Ps3 r/t` (casing)

Assumed constants: LHV 43.1 MJ/kg, ηb 0.995, shaft ηm 0.99, inlet recovery 0.99,
burner pressure ratio 0.95, duct pressure ratio 0.98, N1 5000 rpm at 100 %.

## Run

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest
streamlit run app.py
```

## Cycle modes

- Initial preset: Week 2 recorded temperature and pressure ratios.
- Revised preset: component efficiencies, shaft work balance and cooling bleed.

## Validation summary

| Preset | Quantity | Computed | Reported | Error % |
|---|---|---|---|---|
| Initial | m_core | 46.8750 | 46.88 | -0.011 |
| Initial | m_byp | 253.1250 | 253.12 | +0.002 |
| Initial | m_gas | 48.2158 | 48.22 | -0.009 |
| Initial | A2 | 1.6829 | 1.6829 | -0.001 |
| Initial | A13 | 0.9819 | 0.9818 | +0.006 |
| Initial | A25 | 0.1818 | 0.1818 | +0.014 |
| Initial | A3 | 0.0197 | 0.0197 | +0.015 |
| Initial | A4 | 0.0793 | 0.0793 | -0.022 |
| Initial | A45 | 0.0925 | 0.0925 | -0.000 |
| Initial | A5 | 0.1794 | 0.1794 | +0.009 |
| Initial | A9 | 0.1258 | 0.1258 | -0.017 |
| Initial | A8 | 0.7011 | 0.701 | +0.011 |
| Initial | D_fan | 1.5450 | 1.545 | +0.003 |
| Initial | D9 | 0.4002 | 0.4 | +0.046 |
| Initial | D8 | 1.3049 | 1.305 | -0.011 |
| Initial | A_ref | 0.1464 | 0.1464 | -0.024 |
| Initial | L_comb | 0.3655 | 0.366 | -0.137 |
| Initial | length | 2.6800 | 2.68 | +0.000 |
| Initial | blade_stress | 171.2368 | 171.3 | -0.037 |
| Initial | hoop_stress | 241.2540 | 241.3 | -0.019 |
| Initial | thrust | 111.8348 | 108.96 | +2.638 |
| Initial | tsfc | 43.1620 | 44.3 | -2.569 |
| Revised | A2_geom | 2.0196 | 2.019 | +0.028 |
| Revised | D_fan | 1.7051 | 1.705 | +0.008 |
| Revised | thrust | 93.0024 | 102.3 | -9.089 |
| Revised | tsfc | 37.0810 | 38.47 | -3.611 |
| Revised | A9 | 0.2462 | 0.162 | +51.954 |
| Revised | D9 | 0.5598 | 0.454 | +23.314 |

Tolerance is 0.1 %, except combustor length, checked to its three-decimal rounding.

## Known limitations

- The recorded Tt3 of 718.1 K is below the isentropic exit temperature, so it is not physical.
- Thrust, TSFC and A9 quoted in the brief are not reproduced; they are strict expected failures in the tests.
- The revised cycle gives about 93 kN, below the 104.5 kN 5B6 rating, so it is not yet validated.
- Fan tip relative Mach is about 1.40 at 100 % N1 in the revised preset, above the 1.35 limit.
- One-dimensional, design-point model with constant specific heats. Fan diameter was calibrated to the published value.

## Sources

EASA TCDS E.003 (length, thrust ratings, rotor speeds). Fan diameter and TSFC are from secondary published data.
