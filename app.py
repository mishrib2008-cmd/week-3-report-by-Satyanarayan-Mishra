"""Streamlit dashboard for the Week 3 sizing model. Run: streamlit run app.py"""
from dataclasses import replace, asdict
import json
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import physics_engine as pe

NAVY, SLATE, TEXT, AMBER, SKY = "#1B365D", "#0F1B2D", "#E6ECF5", "#F2A93B", "#6CB4EE"
GREEN, RED, GREY = "#3FB67A", "#E5605C", "#8794A8"
INITIAL, REVISED = list(pe.PRESETS)

st.set_page_config(page_title="CFM56-5B class sizing", layout="wide")
st.markdown(f"""<style>
[data-testid="stMetric"] {{border-left:3px solid {SKY}; padding:.2rem .8rem; background:{NAVY};}}
footer {{visibility:hidden;}}
</style>""", unsafe_allow_html=True)

SLIDERS = [  # field, label, min, max, step, display scale
    ("m_total", "Mass flow (kg/s)", 250.0, 450.0, 1.0, 1),
    ("bpr", "Bypass ratio", 4.5, 6.5, 0.1, 1),
    ("opr", "Overall pressure ratio", 25.0, 36.0, 0.5, 1),
    ("tt4", "Turbine entry Tt4 (K)", 1450.0, 1700.0, 10.0, 1),
    ("m2", "Fan-face Mach M2", 0.38, 0.52, 0.005, 1),
    ("kb", "Blockage factor Kb", 0.90, 1.00, 0.01, 1),
    ("nu", "Hub-to-tip ratio", 0.28, 0.40, 0.01, 1),
    ("bleed", "HPT cooling bleed (%)", 0.0, 10.0, 0.5, 100),
    ("n1_percent", "Fan speed N1 (%)", 60.0, 104.0, 1.0, 1),
]


def load_preset():
    p = pe.PRESETS[st.session_state.preset]
    for field, *_, scale in SLIDERS:
        st.session_state[field] = float(round(getattr(p, field) * scale, 4))


if "preset" not in st.session_state:
    st.session_state.preset = INITIAL
    load_preset()

with st.sidebar:
    st.radio("Model preset", list(pe.PRESETS), key="preset", on_change=load_preset)
    values = {}
    for field, label, lo, hi, step, scale in SLIDERS:
        values[field] = st.slider(label, lo, hi, step=step, key=field,
                                  format="%.3f" if field == "m2" else None) / scale

inputs = replace(pe.PRESETS[st.session_state.preset], **values)
st.title("Turbofan component sizing and validation")
st.caption("CFM56-5B class, sea-level static takeoff")
try:
    res = pe.solve(inputs)
except ValueError as err:
    st.error(f"No solution: {err}")
    st.stop()
for w in res["warnings"]:
    st.warning(w)


def style(fig, height=380, **layout):
    fig.update_layout(template="plotly_dark", paper_bgcolor=SLATE, plot_bgcolor=SLATE,
                      font_color=TEXT, height=height, margin=dict(l=10, r=10, t=45, b=10), **layout)
    return fig


def schematic(r):
    fan, d8, cowl, d9 = r["D_fan"] / 2, r["D8"] / 2, r["core_cowl"] / 2, r["D9"] / 2
    fig = go.Figure()

    def body(x, radius, name, color):
        fig.add_trace(go.Scatter(x=x + x[::-1], y=radius + [-v for v in radius[::-1]], name=name,
                                 mode="lines", fill="toself", line=dict(color=color, width=2)))

    body([0, .45, 1.2, 2.1], [fan, fan, d8, d8], "Fan and bypass duct", SKY)
    body([.45, 1.37, 1.74, 2.42, 2.68], [cowl, cowl, cowl, cowl, d9], "Core cowl and nozzle", AMBER)
    for x, name in [(0.02, "2"), (0.6, "13/25"), (1.37, "3"), (1.74, "4"), (1.95, "45"),
                    (2.42, "5"), (2.68, "9")]:
        fig.add_vline(x=x, line_dash="dot", line_color=GREY)
        fig.add_annotation(x=x, y=-fan - .1, text=name, showarrow=False)
    fig.add_annotation(x=2.1, y=d8, text="8")
    fig.update_yaxes(scaleanchor="x", title="Radius (m)")
    fig.update_xaxes(title="Axial position (m)")
    return style(fig, 460, title=f"Fan {r['D_fan']:.3f} m, bypass {r['D8']:.3f} m, "
                                 f"core nozzle {r['D9']:.3f} m", legend=dict(orientation="h"))


tab1, tab2, tab3, tab4 = st.tabs(["Sizing and schematic", "Station math",
                                  "Benchmark and changelog", "Sensitivity and failure"])

with tab1:
    c = st.columns(4)

    def kpi(col, label, value, ref, fmt, unit):
        err = pe.percent_error(value, ref)
        col.metric(label, f"{value:{fmt}} {unit}", f"{err:+.2f}% vs {ref:{fmt}}",
                   delta_color="normal" if abs(err) <= 5 else "inverse")
        col.caption("Within 5%" if abs(err) <= 5 else "Outside 5%")

    kpi(c[0], "Fan diameter", res["D_fan"], pe.PUBLISHED["fan_diameter"], ".3f", "m")
    kpi(c[1], "Length", res["length"], pe.PUBLISHED["length"], ".3f", "m")
    kpi(c[2], "Net thrust", res["thrust"], pe.PUBLISHED["thrust_min"], ".2f", "kN")
    kpi(c[3], "TSFC", res["tsfc"], pe.PUBLISHED["tsfc"], ".2f", "")
    st.plotly_chart(schematic(res), width="stretch")
    st.caption("Length and takeoff thrust: EASA TCDS E.003. Fan diameter and TSFC: secondary "
               "published data. Internal axial positions are schematic and fixed.")

with tab2:
    cols = ["station", "M", "Tt", "Pt", "Ts", "Ps", "rho", "V", "A", "mdot"]
    df = pd.DataFrame(res["stations"].values())[cols]
    st.dataframe(df.round(4), hide_index=True, width="stretch")
    key = st.selectbox("Station", list(pe.STATION_NAMES),
                       format_func=lambda k: f"{k}: {pe.STATION_NAMES[k]}")
    with st.expander("Show Worked Equations"):
        for symbolic, numeric in pe.worked_equations(res, key):
            st.latex(symbolic)
            st.latex(numeric)
    a, b = st.columns(2)
    a.download_button("Download CSV", df.to_csv(index=False), "stations.csv", "text/csv")
    payload = {"inputs": asdict(inputs), "stations": res["stations"],
               "thrust_kN": res["thrust"], "tsfc": res["tsfc"], "warnings": res["warnings"]}
    b.download_button("Download JSON", json.dumps(payload, indent=2), "sizing.json",
                      "application/json")

with tab3:
    init, rev = pe.solve(pe.PRESETS[INITIAL]), pe.solve(pe.PRESETS[REVISED])
    rows = [("Fan diameter (m)", "D_fan", pe.PUBLISHED["fan_diameter"]),
            ("Length (m)", "length", pe.PUBLISHED["length"]),
            ("Net thrust (kN)", "thrust", pe.PUBLISHED["thrust_min"]),
            ("TSFC (kg/(kN h))", "tsfc", pe.PUBLISHED["tsfc"])]
    st.dataframe(pd.DataFrame([{
        "Metric": n, "Initial": round(init[k], 3), "Initial error %": round(pe.percent_error(init[k], p), 2),
        "Revised": round(rev[k], 3), "Revised error %": round(pe.percent_error(rev[k], p), 2),
        "Published": p} for n, k, p in rows]), hide_index=True, width="stretch")
    fig = go.Figure()
    for name, vals, color in [("Initial", [init[k] for _, k, _ in rows], GREY),
                              ("Revised", [rev[k] for _, k, _ in rows], SKY),
                              ("Published", [p for *_, p in rows], AMBER)]:
        fig.add_bar(
            name=name, x=[n for n, *_ in rows], marker_color=color,
            y=[v / p * 100 for v, (*_, p) in zip(vals, rows)],
            text=[f"{v:.3f}" for v in vals])
    st.plotly_chart(style(fig, barmode="group", yaxis_title="% of published value"), width="stretch")
    st.subheader("Before and after")
    st.dataframe(pd.DataFrame(
        [("Blockage Kb", "1.00", "0.96"), ("Hub-to-tip ratio", "0.32", "0.34"),
         ("Fan-face Mach", "0.500", "0.415"), ("HPT cooling bleed", "0%", "6%"),
         ("Tt4 (K)", "1650", "1510"),
         ("Tt3 (K)", f"{init['stations']['3']['Tt']:.1f}", f"{rev['stations']['3']['Tt']:.1f}"),
         ("A9 (m²)", f"{init['stations']['9']['A']:.4f}", f"{rev['stations']['9']['A']:.4f}")],
        columns=["Item", "Before", "After"]), hide_index=True, width="stretch")
    st.subheader("Report figures against computed values")
    for name in pe.PRESETS:
        st.markdown(f"**{name}**")
        t = pd.DataFrame(pe.compare_to_report(name),
                         columns=["Quantity", "Computed", "Reported", "Error %"])
        t["Within 0.1%"] = np.where(t["Error %"].abs() <= 0.1, "Yes", "No")
        st.dataframe(t.round(4), hide_index=True, width="stretch")


def sweep(field, xs, out):
    ys = []
    for x in xs:
        try:
            ys.append(out(pe.solve(replace(inputs, **{field: float(x)}))))
        except ValueError:
            ys.append(None)
    return ys


def gauge(value, limit, title, suffix):
    ok = value < limit
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=value, title={"text": title},
        number={"suffix": suffix, "valueformat": ".2f" if limit < 10 else ".1f"},
        gauge={"axis": {"range": [0, max(limit * 1.3, value * 1.1)]},
               "bar": {"color": GREEN if ok else RED},
               "threshold": {"value": limit, "line": {"color": TEXT, "width": 4}}}))
    return style(fig, 260), ok


with tab4:
    left, right = st.columns(2)
    fig = go.Figure()
    for kb in (1.0, 0.96, 0.93):
        xs = np.linspace(.38, .52, 60)
        ys = []
        for x in xs:
            ys.append(pe.solve(replace(inputs, m2=float(x), kb=kb))["D_fan"])
        fig.add_scatter(x=xs, y=ys, name=f"Kb {kb:.2f}")
    fig.add_scatter(x=[inputs.m2], y=[res["D_fan"]], name="Current", mode="markers",
                    marker=dict(size=12, color=TEXT))
    fig.add_hline(y=1.735, line_dash="dash", line_color=AMBER, annotation_text="Published")
    left.plotly_chart(style(fig, title="Fan diameter vs M2", xaxis_title="M2",
                            yaxis_title="m"), width="stretch")
    bleeds = np.linspace(0, .10, 41)
    fig = go.Figure()
    fig.add_scatter(x=bleeds * 100, y=sweep("bleed", bleeds, lambda r: r["tsfc"]), name="TSFC")
    fig.add_scatter(x=bleeds * 100, y=sweep("bleed", bleeds, lambda r: r["stations"]["9"]["A"]),
                    name="A9 (m²)", yaxis="y2", line=dict(color=AMBER))
    right.plotly_chart(style(fig, title="TSFC and A9 vs cooling bleed", xaxis_title="Bleed (%)",
                             yaxis_title="TSFC", yaxis2=dict(overlaying="y", side="right"),
                             legend=dict(orientation="h", y=-.25)), width="stretch")
    checks = [(res["tip_mach"], pe.TIP_MACH_LIMIT, "Fan tip relative Mach", ""),
              (res["blade_stress"], pe.BLADE_LIMIT, "HPT blade stress", " MPa"),
              (res["hoop_stress"], pe.CASE_LIMIT, "HPC casing hoop stress", " MPa")]
    for col, args in zip(st.columns(3), checks):
        fig, ok = gauge(*args)
        col.plotly_chart(fig, width="stretch")
        (col.success if ok else col.error)(f"{'Pass' if ok else 'Fail'}: limit {args[1]}{args[3]}")
    st.caption("The blade limit assumes metal cooled to 1150 K; an uncooled blade in 1650 K gas "
               "would fail. The casing limit assumes Inconel 718.")

st.divider()
st.caption("Written by Satyanarayan Mishra | Visuals & Interactive Model Built for "
           "Week 3 Propulsion Validation.")
