"""Sidebar: all inputs -> one frozen AppCase (PHASE2.md WP3).

The register is read once to populate the environment list, so new presets
appear automatically.
"""
from __future__ import annotations

import streamlit as st

from cryosand import scenario as S
from cryosand.app.components.compute import AppCase

_FLUIDS = {"LH2": "Hydrogen", "LO2": "Oxygen", "LCH4": "Methane"}
_P = S.load_params()
_ENVS = {_P.environments[k].get("label", k): k for k in _P.environments}
_DAYS = [1, 3, 7, 14, 30, 57, 90, 180, 365, 730, 1825, 3650]
_FRACTIONS = [1e-4, 1e-3, 1e-2, 1e-1, 0.5, 1.0]


def sidebar() -> AppCase:
    s = st.sidebar
    s.header("Case")
    # keyed widgets so values persist as the viewer moves between pages
    fluid = _FLUIDS[s.selectbox("Propellant", list(_FLUIDS), index=0, key="fluid")]
    env = _ENVS[s.selectbox("Environment", list(_ENVS), index=0, key="env")]
    radius = s.slider("Tank radius [m]", 0.5, 5.0, 2.0, 0.1, key="radius")
    fill = s.slider("Fill fraction", 0.10, 0.95, 0.90, 0.01, key="fill")
    days = s.select_slider("Mission duration [days]", options=_DAYS, value=57, key="days")
    p_vent = s.slider("Vent pressure [bar]", 1.5, 6.0, 3.0, 0.1, key="p_vent") * 1.0e5
    closures = s.multiselect("Closures", ["vented", "homogeneous", "surface"],
                             default=["vented", "homogeneous", "surface"], key="closures")
    use_anchor = s.checkbox("Surface layer: use conduction anchor", value=True, key="anchor")
    surf = None if use_anchor else s.select_slider(
        "m_surf / m_liquid", options=_FRACTIONS, value=1e-2, key="surf")
    margin = s.slider("Storage margin (usable energy)", 0.0, 0.9, 0.0, 0.05, key="storage_margin",
                      help="hold back part of the stored energy; 0 uses all of it, "
                           "higher approaches a vented tank")
    wall_pen = s.checkbox("Tank-wall pressure penalty", value=False, key="wall_penalty",
                          help="charge closed PASSIVE/PARTIAL designs for extra wall mass at "
                               "P_vent; register values are provisional")
    controller = s.slider("Cooler controller factor", 0.0, 1.4, 0.0, 0.1, key="controller_factor",
                          help="controller mass as a fraction of cooler mass; Plachta & Kittel use 1.4")
    definition = s.radio("Crossover definition", ["fair", "report-1"], index=0, key="definition",
                         help="fair = max(vented, hold); report-1 = vented + hold")
    units = s.radio("Units", ["SI", "US"], index=0, horizontal=True, key="units")
    return AppCase(fluid=fluid, env=env, radius=float(radius), fill=float(fill),
                   days=float(days), p_vent=float(p_vent), surf_fraction=surf,
                   closures=tuple(closures), definition=definition, units=units,
                   storage_margin=float(margin), wall_penalty=bool(wall_pen),
                   controller_factor=float(controller))
