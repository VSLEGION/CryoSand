"""Insulation and Cooler: how the leak and system mass respond to insulation,
and why refrigeration is cheap for oxygen and punishing for hydrogen.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repo root on path

import streamlit as st  # noqa: E402

from cryosand.app.components import compute, figures  # noqa: E402
from cryosand.app.components.sidebar import sidebar  # noqa: E402

st.set_page_config(page_title="Insulation and Cooler", layout="wide")
case = sidebar()

st.title("Insulation and Cooler")
st.caption("More blankets cut the leak as 1/n, but the strut path is a floor they cannot touch. "
           "And cold is expensive: every watt lifted at 20 K costs far more than at 90 K.")

lv = compute.leak_vs_layers(case)
mv = compute.mass_vs_layers(case)
sp = compute.specific_power_curve(case)
rt = compute.radiator_temp_curve(case)

left, right = st.columns(2)
left.plotly_chart(figures.leak_vs_layers_fig(lv), use_container_width=True)
right.plotly_chart(figures.mass_vs_layers_fig(mv, case.units), use_container_width=True)
for who, n_opt in (("passive", mv["n_pas"]), ("ZBO", mv["n_zbo"])):
    if n_opt == 1 or n_opt == mv["n_max"]:
        st.warning(f"The {who} optimum sits at the edge of the layer range (n = {n_opt}); "
                   "widen the range or check the inputs before trusting it.")

left2, right2 = st.columns(2)
left2.plotly_chart(figures.specific_power_fig(sp), use_container_width=True)
right2.plotly_chart(figures.radiator_temp_fig(rt, case.units), use_container_width=True)
st.caption(f"The trade holds the radiator fixed at {rt['T_current']:.0f} K; this page only shows "
           f"that an interior optimum exists (here near {rt['T_opt']:.0f} K). Optimising T_rad "
           "inside the trade is deferred to spring.")
