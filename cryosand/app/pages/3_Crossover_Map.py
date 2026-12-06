"""Crossover Map: t* over radius x environment for each propellant, with a
homogeneous-minus-surface difference map. Loads the latest sweep saved by
scripts/sweep.py (PHASE3.md WP6/WP7).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repo root on path

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from cryosand.app.components import compute, figures  # noqa: E402

st.set_page_config(page_title="Crossover Map", layout="wide")
st.title("Crossover Map")
st.caption("Where closing the tank pays, and where the mixing assumption changes the answer. "
           "Cells show the crossover band (first–last days); grey cells are flagged "
           "(liquid-full or no finite crossover).")

sweep = compute.load_latest_sweep()
if sweep is None:
    st.info("No sweep found. Generate one first:\n\n"
            "```\npython scripts/sweep.py --save map\n```\n\n"
            "This page loads the most recent sweep saved by scripts/sweep.py.")
    st.stop()

df = sweep["df"]
st.caption(f"Loaded {Path(sweep['path']).name} — {len(df)} rows.")

c1, c2, c3, c4 = st.columns(4)
defn = c1.radio("Definition", sorted(df["definition"].unique()), horizontal=True)
pv = c2.selectbox("Vent pressure [bar]", sorted(df["p_vent_bar"].unique()))
fill = c3.selectbox("Fill fraction", sorted(df["fill"].unique()))
closure = c4.selectbox("Closure", ["vented", "surface", "homogeneous"], index=1)

first = pd.to_numeric(df["first_days"], errors="coerce").to_numpy()
vmax = float(np.nanpercentile(first[np.isfinite(first)], 95)) if np.isfinite(first).any() else None

for prop in list(dict.fromkeys(df["propellant"])):
    st.subheader(prop)
    left, right = st.columns(2)
    sl = compute.map_slice(df, defn, pv, fill, prop, closure)
    left.plotly_chart(figures.crossover_heatmap_fig(sl, f"{prop} — {closure}", vmax),
                      use_container_width=True)
    hom = compute.map_slice(df, defn, pv, fill, prop, "homogeneous")
    surf = compute.map_slice(df, defn, pv, fill, prop, "surface")
    diff = hom["first"] - surf["first"]
    right.plotly_chart(
        figures.crossover_diff_fig(diff, hom["radii"], hom["envs"], f"{prop} — homogeneous − surface"),
        use_container_width=True)

st.caption("A positive difference means the well-mixed (homogeneous) bound puts the crossover "
           "later than the two-zone surface bound — closing looks less attractive under mixing. "
           "The gap grows with radius and distance, most of all for LO2 and LCH4.")
