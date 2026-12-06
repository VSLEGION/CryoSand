"""Validation: measured data over the model's bounds (PHASE3.md WP5/WP7).

For each pressure dataset, the digitized self-pressurisation history over the
homogeneous (slow) and two-zone (fast) bounds, with an inside / above / below
table. For MHTB, the boundary-flux gap and the boil-off comparison. Reads only
data/validation/; shows "no data" with the file format until the owner supplies it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repo root on path

import streamlit as st  # noqa: E402

from cryosand.app.components import compute, figures  # noqa: E402

st.set_page_config(page_title="Validation", layout="wide")
st.title("Validation")
st.caption("Experimental data over the model bounds — a finding, not a pass/fail. "
           "The code invents no data points; every dataset is owner-supplied with a citation.")

pressure = compute.validation_datasets("pressure")
flux = compute.validation_datasets("flux")
boiloff = compute.validation_datasets("boiloff")

if not (pressure or flux or boiloff):
    st.info("No validation datasets in `data/validation/`. Drop files in there to populate this "
            "page — see `data/validation/README.md` for the format "
            "(`pressure`, `flux`, `boiloff` kinds, each with a figure/table citation).")
    st.stop()

if pressure:
    st.header("Self-pressurisation bracket")
    for name in pressure:
        d = compute.bracket_curves(name)
        st.plotly_chart(figures.bracket_fig(d), use_container_width=True)
        r = d["result"]
        c = r["counts"]
        st.write(f"**{name}** ({d['fluid']}) — {d['citation']}")
        cols = st.columns(4)
        cols[0].metric("inside bounds", c["inside"])
        cols[1].metric("above fast bound", c["above_fast"])
        cols[2].metric("below slow bound", c["below_slow"])
        cols[3].metric("anchor f", "n/a" if not r["anchor_f"] else f"{r['anchor_f']:.3f}")
        if r["faster_than_fast"]:
            st.warning(f"Data rises faster than the thinnest-layer (f={r['f_min']:.0e}) two-zone "
                       f"bound from {r['first_above_fast_s'] / 86400.0:.2f} d — reported, not hidden.")

if flux:
    st.header("MHTB boundary flux")
    for g in compute.mhtb_flux_tables():
        st.plotly_chart(figures.mhtb_flux_fig(g), use_container_width=True)
        st.write(f"Flux ratio {g['flux_ratio']:.2f} vs ΔT ratio {g['dT_ratio']:.2f} — constant "
                 f"k_eff misses the temperature trend by {(g['trend_miss'] - 1) * 100:+.0f}%. "
                 f"({g['citation']})")

if boiloff:
    st.header("MHTB boil-off")
    rows = compute.mhtb_boiloff_rows()
    st.dataframe([{"dataset": r["name"], "fluid": r["fluid"], "Q [W]": round(r["Q_W"], 2),
                   "model [kg/day]": round(r["model_kg_day"], 3),
                   "measured [kg/day]": round(r["meas_kg_day"], 3),
                   "error": f"{r['err'] * 100:+.1f}%"} for r in rows], use_container_width=True)
