"""Inside the Tank: self-pressurisation of a closed tank.

Where the incoming heat goes sets how fast pressure rises -- the research
question. The slow (homogeneous) and fast (two-zone surface) bounds bracket it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repo root on path

import streamlit as st  # noqa: E402

from cryosand.app.components import compute, figures  # noqa: E402
from cryosand.app.components.sidebar import sidebar  # noqa: E402

st.set_page_config(page_title="Inside the Tank", layout="wide")
case = sidebar()

st.title("Inside the Tank")
st.caption("A closed tank stores the heat leak as rising pressure until it reaches the vent "
           "line. How long that takes depends on where inside the tank the heat goes.")

pc = compute.pressure_curves(case)
ef = compute.estore_vs_f(case)

full = [name for name, cur in pc["curves"].items() if cur.get("liquid_full")]
if full:
    st.warning("Liquid-full before the vent pressure for: " + ", ".join(full)
               + ". The liquid swells to fill the tank first (physics, not a bug) - "
               "raise the vent pressure or lower the fill fraction.")

left, right = st.columns(2)
left.plotly_chart(figures.pressure_history_fig(pc), use_container_width=True)
right.plotly_chart(figures.estore_vs_f_fig(ef), use_container_width=True)

st.plotly_chart(figures.tank_cross_section_fig(case.fill, pc["f_surf"]),
                use_container_width=False)
st.caption(f"Surface-layer fraction m_surf/m_liquid = {pc['f_surf']:.4g} "
           + ("(conduction anchor)" if case.surf_fraction is None else "(set in the sidebar)")
           + ". The thin warm layer is where the surface bound puts all the heat.")
