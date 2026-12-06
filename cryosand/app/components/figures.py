"""Plotly figure builders: a results dict in, a go.Figure out.

No physics, no streamlit. Colours and styles are defined once here so every
page reads the same (PHASE2.md WP3). Propellant/design colours match report 1.
"""
from __future__ import annotations

import plotly.graph_objects as go

from cryosand.app.components import units as U

DESIGN_COLORS = {"passive": "#2a78d6", "ZBO": "#eb6834", "partial": "#1baf7a"}
INK = "#0b0b0b"


def _layout(fig: go.Figure, title: str, xaxis: str, yaxis: str) -> go.Figure:
    fig.update_layout(title=title, xaxis_title=xaxis, yaxis_title=yaxis,
                      template="simple_white", font=dict(family="serif", size=13),
                      margin=dict(l=60, r=20, t=50, b=50),
                      legend=dict(orientation="h", y=1.12))
    return fig


def mass_vs_duration(r: dict) -> go.Figure:
    """Best passive (vented) mass vs duration, ZBO flat, crossover + chosen day."""
    sys = r["units"]
    x = r["duration_days"]
    passive = [U.mass(m, sys) for m in r["duration_passive"]]
    zbo = U.mass(r["duration_zbo"], sys)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=passive, mode="lines", name="passive (vented)",
                             line=dict(color=DESIGN_COLORS["passive"], width=2)))
    fig.add_trace(go.Scatter(x=x, y=[zbo] * len(x), mode="lines", name="ZBO",
                             line=dict(color=DESIGN_COLORS["ZBO"], width=2, dash="dash")))
    ts = r["t_star_vented_days"]
    fig.add_trace(go.Scatter(x=[ts], y=[zbo], mode="markers+text", name="vented t*",
                             text=[f"t* = {ts:.1f} d"], textposition="top center",
                             marker=dict(color=INK, size=9)))
    fig.add_vline(x=r["days"], line=dict(color="#999999", dash="dot"))
    fig.update_xaxes(type="log")
    fig.update_yaxes(type="log")
    return _layout(fig, "Mass penalty vs mission duration (vented)",
                   "Mission duration [days]", f"Mass penalty [{U.mass_unit(sys)}]")


def mass_breakdown(r: dict) -> go.Figure:
    """Stacked mass terms for passive vs ZBO at the chosen duration."""
    sys = r["units"]
    terms = ["m_insulation", "m_cooler", "m_power", "m_radiator", "m_lost"]
    labels = ["insulation", "cooler", "power", "radiator", "boil-off"]
    designs = [("passive", r["breakdown_passive"]), ("ZBO", r["breakdown_zbo"])]
    fig = go.Figure()
    for term, lab in zip(terms, labels):
        fig.add_trace(go.Bar(name=lab, x=[d[0] for d in designs],
                             y=[U.mass(d[1][term], sys) for d in designs]))
    fig.update_layout(barmode="stack")
    return _layout(fig, f"Mass breakdown at {r['days']:.0f} days",
                   "design", f"Mass [{U.mass_unit(sys)}]")


def pressure_history_fig(d: dict) -> go.Figure:
    """Closed-tank pressure rise to the vent line, slow and fast bounds."""
    color = {"homogeneous": DESIGN_COLORS["passive"], "surface": DESIGN_COLORS["ZBO"]}
    fig = go.Figure()
    for name, cur in d["curves"].items():
        if cur.get("liquid_full"):
            continue
        fig.add_trace(go.Scatter(x=cur["days"], y=cur["bar"], mode="lines", name=name,
                                 line=dict(color=color[name], width=2)))
        fig.add_trace(go.Scatter(x=[cur["hold_days"]], y=[d["p_vent_bar"]], mode="markers",
                                 marker=dict(color=color[name], size=8), showlegend=False))
    fig.add_hline(y=d["p_vent_bar"], line=dict(color="#999999", dash="dash"),
                  annotation_text="vent pressure")
    return _layout(fig, "Pressure rise in a closed tank", "Time [days]", "Pressure [bar]")


def estore_vs_f_fig(d: dict) -> go.Figure:
    """Stored energy vs surface-layer fraction; homogeneous line + anchor."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["f"], y=d["E_surf"], mode="lines", name="surface bound",
                             line=dict(color=DESIGN_COLORS["ZBO"], width=2)))
    if d["E_hom"] == d["E_hom"]:
        fig.add_hline(y=d["E_hom"], line=dict(color=DESIGN_COLORS["passive"], dash="dash"),
                      annotation_text="homogeneous")
    if d["f_anchor"] == d["f_anchor"] and d["E_anchor"] == d["E_anchor"]:
        fig.add_trace(go.Scatter(x=[d["f_anchor"]], y=[d["E_anchor"]], mode="markers+text",
                                 text=["conduction anchor"], textposition="top center",
                                 marker=dict(color=INK, size=9), name="anchor"))
    fig.update_xaxes(type="log")
    return _layout(fig, "Stored energy vs surface-layer fraction",
                   "m_surf / m_liquid", "E_store [J]")


def tank_cross_section_fig(fill: float, f_surf: float) -> go.Figure:
    """Schematic: liquid level from fill, warm surface layer from m_surf."""
    fig = go.Figure()
    fig.add_shape(type="rect", x0=0, y0=0, x1=1, y1=1, line=dict(color=INK, width=2))
    fig.add_shape(type="rect", x0=0, y0=0, x1=1, y1=fill, line_width=0,
                  fillcolor="rgba(42,120,214,0.30)")
    if f_surf == f_surf and f_surf > 0.0:
        h = min(max(min(f_surf, 1.0) * fill, 0.015), fill)
        fig.add_shape(type="rect", x0=0, y0=fill - h, x1=1, y1=fill, line_width=0,
                      fillcolor="rgba(235,104,52,0.65)")
    fig.add_annotation(x=0.5, y=(1.0 + fill) / 2.0, text="ullage (vapour)", showarrow=False)
    fig.add_annotation(x=0.5, y=fill / 2.0, text="cold liquid", showarrow=False,
                       font=dict(color="white"))
    fig.update_xaxes(visible=False, range=[-0.05, 1.05])
    fig.update_yaxes(visible=False, range=[-0.05, 1.05])
    fig.update_layout(title="Tank cross-section (schematic); warm layer in orange",
                      template="simple_white", height=380, margin=dict(l=20, r=20, t=50, b=20))
    return fig


def heat_flow_sankey_fig(flows: dict) -> go.Figure:
    """ZBO heat flow: leak and electrical input both reach the radiator."""
    Q, W, Qr = flows["Q"], flows["W"], flows["Q_reject"]
    fig = go.Figure(go.Sankey(
        node=dict(label=["Heat leak", "Electrical input", "Cooler", "Radiator"],
                  color=[DESIGN_COLORS["passive"], "#777777", DESIGN_COLORS["partial"],
                         DESIGN_COLORS["ZBO"]], pad=20, thickness=18),
        link=dict(source=[0, 1, 2], target=[2, 2, 3], value=[Q, W, Qr],
                  label=[f"{Q:.1f} W", f"{W:.0f} W", f"{Qr:.0f} W"])))
    fig.update_layout(title="Heat flow (ZBO): radiator rejects lift + work",
                      font=dict(family="serif", size=13), height=320,
                      margin=dict(l=20, r=20, t=50, b=20))
    return fig


def leak_vs_layers_fig(d: dict) -> go.Figure:
    """Stacked heat-leak paths vs insulation: strut floor + blanket (1/n)."""
    n = d["n"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=n, y=[d["Q_strut"]] * len(n), mode="lines", stackgroup="q",
                             name="struts (parallel)", line=dict(color=DESIGN_COLORS["partial"])))
    fig.add_trace(go.Scatter(x=n, y=d["Q_blanket"], mode="lines", stackgroup="q",
                             name="blankets (series)", line=dict(color=DESIGN_COLORS["passive"])))
    return _layout(fig, "Heat leak vs insulation",
                   "Number of 10-layer sub-blankets", "Heat leak [W]")


def mass_vs_layers_fig(d: dict, sys: str) -> go.Figure:
    """Passive and ZBO mass vs insulation, optima marked."""
    n = d["n"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=n, y=[U.mass(m, sys) for m in d["m_passive"]], mode="lines",
                             name="passive (vented)", line=dict(color=DESIGN_COLORS["passive"])))
    fig.add_trace(go.Scatter(x=n, y=[U.mass(m, sys) for m in d["m_zbo"]], mode="lines",
                             name="ZBO", line=dict(color=DESIGN_COLORS["ZBO"])))
    for key, color, series in (("n_pas", DESIGN_COLORS["passive"], "m_passive"),
                               ("n_zbo", DESIGN_COLORS["ZBO"], "m_zbo")):
        no = d[key]
        fig.add_trace(go.Scatter(x=[no], y=[U.mass(d[series][no - 1], sys)], mode="markers",
                                 marker=dict(color=color, size=11, symbol="circle-open",
                                             line=dict(width=2)), showlegend=False))
    return _layout(fig, "Mass vs insulation (optima marked)",
                   "Number of sub-blankets", f"Mass [{U.mass_unit(sys)}]")


def specific_power_fig(d: dict) -> go.Figure:
    """Specific power vs cold-end temperature: Carnot, chosen eta, propellants."""
    labels = {"Hydrogen": "LH2", "Oxygen": "LO2", "Methane": "LCH4"}
    pcol = {"Hydrogen": DESIGN_COLORS["passive"], "Oxygen": DESIGN_COLORS["ZBO"],
            "Methane": DESIGN_COLORS["partial"]}
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["Tc"], y=d["carnot"], mode="lines", name="Carnot (ideal)",
                             line=dict(color="#777777", dash="dot")))
    fig.add_trace(go.Scatter(x=d["Tc"], y=d["real"], mode="lines",
                             name=f"at eta = {d['eta']:.3g}", line=dict(color=INK, width=2)))
    for fl, m in d["markers"].items():
        fig.add_trace(go.Scatter(x=[m["Tc"]], y=[m["phi"]], mode="markers+text",
                                 text=[labels[fl]], textposition="top center", showlegend=False,
                                 marker=dict(color=pcol[fl], size=10)))
    fig.update_yaxes(type="log")
    return _layout(fig, "Specific power vs cold-end temperature",
                   "Cold-end temperature T_c [K]", "W_in / Q_lift [W/W]")


def crossover_heatmap_fig(sl: dict, title: str, vmax: float | None = None) -> go.Figure:
    """Crossover map for one (propellant, closure): colour by the first band edge,
    each cell annotated first–last (bands as bands), flagged cells left blank."""
    radii, envs, first, last, status = (sl["radii"], sl["envs"], sl["first"],
                                        sl["last"], sl["status"])
    text = []
    for i in range(len(radii)):
        row = []
        for j in range(len(envs)):
            st = status[i][j]
            if st in ("liquid_full", "radiator_cannot_reject"):
                row.append(st.replace("_", " "))
            elif st == "active_from_start":
                row.append("from 0")
            elif st in ("passive_throughout", "closed_never_pays"):
                row.append("passive")
            else:
                a, z = first[i][j], last[i][j]
                row.append("" if a != a else
                           (f"{a:.0f} d" if (z != z or abs(a - z) < 0.05) else f"{a:.0f}–{z:.0f} d"))
        text.append(row)
    fig = go.Figure(go.Heatmap(
        z=first, x=envs, y=[f"{r:g}" for r in radii],
        colorscale="Viridis", zmin=0, zmax=vmax, hoverongaps=False,
        text=text, texttemplate="%{text}", textfont=dict(size=10),
        customdata=sl.get("custom"),
        hovertemplate=("r=%{y} m, %{x}<br>status=%{customdata[0]}<br>"
                       "band %{customdata[1]}–%{customdata[2]} d<br>"
                       "n passive %{customdata[3]}, active %{customdata[4]} "
                       "(%{customdata[5]})<extra></extra>") if sl.get("custom") else None,
        colorbar=dict(title="first t* [d]")))
    return _layout(fig, title, "environment", "radius [m]")


def crossover_diff_fig(diff, radii, envs, title: str) -> go.Figure:
    """Difference map (homogeneous minus surface first edge, days): where the
    well-mixed assumption changes the answer."""
    text = [[("" if v != v else f"{v:+.0f}") for v in row] for row in diff]
    fig = go.Figure(go.Heatmap(z=diff, x=envs, y=[f"{r:g}" for r in radii],
                               colorscale="RdBu", zmid=0, hoverongaps=False,
                               text=text, texttemplate="%{text}", textfont=dict(size=10),
                               colorbar=dict(title="hom − surf [d]")))
    return _layout(fig, title, "environment", "radius [m]")


def bracket_fig(d: dict) -> go.Figure:
    """A pressure dataset over its slow (homogeneous) and fast (thinnest two-zone)
    bounds (PHASE3.md WP5)."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["tg_days"], y=d["slow_bar"], mode="lines",
                             name="homogeneous (slow)",
                             line=dict(color=DESIGN_COLORS["passive"], width=2)))
    if d["fast_bar"] is not None:
        fig.add_trace(go.Scatter(x=d["tg_days"], y=d["fast_bar"], mode="lines",
                                 name=f"two-zone f={d['f_min']:.0e} (fast)",
                                 line=dict(color=DESIGN_COLORS["ZBO"], width=2)))
    fig.add_trace(go.Scatter(x=d["data_days"], y=d["data_bar"], mode="markers",
                             name="data", marker=dict(color=INK, size=6)))
    return _layout(fig, f"{d['name']}: {d['fluid']} self-pressurisation vs bounds",
                   "time [days]", "pressure [bar]")


def mhtb_flux_fig(g: dict) -> go.Figure:
    """Measured MLI boundary flux vs the constant-k_eff prediction (PHASE3.md WP5)."""
    temps = [p["T_warm_K"] for p in g["points"]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=temps, y=[p["flux_measured"] for p in g["points"]],
                             mode="markers+lines", name="measured",
                             marker=dict(color=INK, size=9)))
    fig.add_trace(go.Scatter(x=temps, y=[p["flux_const_keff"] for p in g["points"]],
                             mode="lines", name="constant k_eff",
                             line=dict(color=DESIGN_COLORS["passive"], dash="dash")))
    return _layout(fig, f"MLI boundary flux — {g.get('name', '')}",
                   "warm-boundary temperature [K]", "flux [W/m^2]")


def radiator_temp_fig(d: dict, sys: str) -> go.Figure:
    """Active-hardware mass vs radiator temperature, with the interior optimum."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["T_rad"], y=[U.mass(m, sys) for m in d["m_active"]],
                             mode="lines", name="active mass",
                             line=dict(color=DESIGN_COLORS["ZBO"], width=2)))
    fig.add_trace(go.Scatter(x=[d["T_opt"]], y=[U.mass(d["m_opt"], sys)], mode="markers+text",
                             text=[f"optimum {d['T_opt']:.0f} K"], textposition="top center",
                             marker=dict(color=INK, size=10), showlegend=False))
    fig.add_vline(x=d["T_current"], line=dict(color="#999999", dash="dot"),
                  annotation_text=f"model holds {d['T_current']:.0f} K")
    return _layout(fig, "Active mass vs radiator temperature",
                   "Radiator temperature T_rad [K]", f"Active hardware mass [{U.mass_unit(sys)}]")
