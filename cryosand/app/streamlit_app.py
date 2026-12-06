"""CryoSand - Case Explorer (home page).

    streamlit run cryosand/app/streamlit_app.py

The app holds no physics (PHASE2.md): it builds an AppCase from the sidebar,
calls compute.evaluate, and draws plotly figures. Everything updates live.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # repo root on path

import streamlit as st  # noqa: E402

from cryosand.app.components import compute, figures  # noqa: E402
from cryosand.app.components import units as U  # noqa: E402
from cryosand.app.components.sidebar import sidebar  # noqa: E402

st.set_page_config(page_title="CryoSand - Case Explorer", layout="wide")
evaluate = st.cache_data(compute.evaluate)

st.title("CryoSand - Case Explorer")
st.caption("Insulate vs refrigerate for in-space cryogenic storage. "
           "Set the case in the sidebar; everything below updates.")

case = sidebar()
r = evaluate(case)
sys_u = r["units"]
mu = U.mass_unit(sys_u)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Outer surface", f"{r['T_surface']:.0f} K")
c1.metric("Heat leak (passive)", f"{r['Q_leak_passive']:.2f} W",
          help=f"struts carry {r['Q_strut_passive']:.2f} W")
c2.metric("Boil-off (passive)", f"{U.kg_per_day(r['mdot_boil']):.2f} kg/day")
c2.metric("ZBO cooler power", f"{r['W_in_zbo']:.0f} W")
c3.metric(f"Passive mass @ {r['days']:.0f} d", f"{U.mass(r['m_passive'], sys_u):.0f} {mu}")
c3.metric("ZBO mass", f"{U.mass(r['m_zbo'], sys_u):.0f} {mu}")
c4.metric("Lighter now", r["winner"])
c4.metric("Radiator area", f"{U.area(r['A_rad_zbo'], sys_u):.1f} {U.area_unit(sys_u)}")

st.subheader(f"Crossover t* [days] - {r['definition']} definition")
st.caption("Shown as a band: closed-tank insulation comes in whole sub-blankets, so the "
           "lighter design can switch over a range of durations (first–last edge).")
if r["closures"]:
    for col, (name, d) in zip(st.columns(len(r["closures"])), r["closures"].items()):
        col.metric(name, compute.band_label(d["band"]),
                   help=None if d["liquid_full"] else
                   f"single crossover {d['t_star_days']:.1f} d; hold {d['t_hold_days']:.1f} d")
else:
    st.caption("Select at least one closure in the sidebar.")

left, right = st.columns(2)
left.plotly_chart(figures.mass_vs_duration(r), use_container_width=True)
right.plotly_chart(figures.mass_breakdown(r), use_container_width=True)

st.subheader("Where the heat goes (zero-boil-off design)")
sk = compute.sankey_flows(case)
st.plotly_chart(figures.heat_flow_sankey_fig(sk), use_container_width=True)
st.caption(f"The outer surface absorbs {sk['q_env_W']:,.0f} W from sun and Earth - about "
           f"{sk['q_env_W'] / r['Q_leak_zbo']:,.0f}x the heat leak; the insulation stops "
           "almost all of it, which is why the Sankey shows only the few watts that get through.")

wall_note = ("tank-wall pressure penalty ON (provisional register values)"
             if case.wall_penalty else "tank-wall pressure penalty OFF")
st.info("Model limits in force: constant MLI k_eff, orbit-averaged full-sun flux, "
        f"4 K radiator sink, 1-D wall; {wall_note}. "
        "Several parameters are provisional (see the register).")
