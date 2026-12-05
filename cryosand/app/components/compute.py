"""App compute layer: an AppCase in, a plain results dict out.

Holds NO physics (PHASE2.md WP3). It builds model inputs through cryosand.scenario
and calls model/trade, exactly as scripts/run_case.py does, then returns plain
numbers for the figures and number cards. No streamlit import here, so it is
testable on its own; the app wraps evaluate() in st.cache_data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cryosand import scenario as S
from cryosand import trade as T
from cryosand.core import constants as C
from cryosand.core.types import Design, UllageClosure
from cryosand.layers import l4_cooling as L4
from cryosand.layers import l5_closure as L5
from cryosand.model import (ClosedTankSpec, LiquidFullError, conduction_anchor_fraction,
                            pressure_history, stored_energy)

DAY = C.SECONDS_PER_DAY
CLOSURE_BY_NAME = {"vented": UllageClosure.VENTED, "homogeneous": UllageClosure.HOMOGENEOUS,
                   "surface": UllageClosure.SURFACE}
ACTIVE_BY_DEF = {"fair": (Design.PARTIAL, Design.ZBO), "report-1": (Design.ZBO,)}


@dataclass(frozen=True)
class AppCase:
    """Every sidebar input, frozen so st.cache_data can key on it."""
    fluid: str                      # CoolProp name: Hydrogen / Oxygen / Methane
    env: str                        # register environment key
    radius: float                   # m
    fill: float                     # liquid volume fraction
    days: float                     # mission duration
    p_vent: float                   # Pa
    surf_fraction: float | None     # None = per-case conduction anchor (D3)
    closures: tuple[str, ...]       # subset of CLOSURE_BY_NAME
    definition: str                 # "fair" | "report-1"
    units: str                      # "SI" | "US"
    storage_margin: float = 0.0     # usable-energy haircut in [0, 1) (WP4)
    wall_penalty: bool = False      # include the closed-tank wall pressure penalty (WP4)
    controller_factor: float = 0.0  # cooler controller mass / cooler mass (WP5)
    register: str | None = None


def evaluate(case: AppCase) -> dict:
    """Resolve one case to a results dict. Pure assembly: scenario + model + trade."""
    p = S.load_params(case.register)
    e = S.environment(p, case.env)
    sat = S.saturated(case.fluid, p)
    g = S.tank(p, case.radius, case.fill)
    c = S.trade_case(p, case.fluid, e["T_s"], case.radius, case.p_vent, case.wall_penalty,
                     case.controller_factor)
    t = case.days * DAY
    active = ACTIVE_BY_DEF[case.definition]

    m_pas, n_pas = T.best_passive(c, t, UllageClosure.VENTED, 0.0)     # vented passive optimum
    Q_pas = T.Q_leak(c, n_pas)
    m_zbo, n_zbo = T.best_zbo(c)
    Q_zbo = T.Q_leak(c, n_zbo)
    W_zbo = L4.work_input(Q_zbo, c.T_cold, c.T_reject, c.eta_carnot)
    A_rad = L4.radiator_area(Q_zbo + W_zbo, p.eps_rad, p.T_rad, C.T_DEEP_SPACE)

    out = dict(
        fluid=case.fluid, env_label=e["label"], units=case.units, definition=case.definition,
        days=case.days, p_vent=case.p_vent,
        T_surface=e["T_s"], q_abs=e["q_abs"], T_sat=sat["T_sat"], h_fg=sat["h_fg"],
        V_tank=g.volume, A_tank=g.surface_area, m_liquid=sat["rho_l"] * case.fill * g.volume,
        n_passive=n_pas, layers_passive=n_pas * p.unit_layers, Q_leak_passive=Q_pas,
        Q_strut_passive=c.G_strut * (c.T_hot - c.T_cold), mdot_boil=Q_pas / sat["h_fg"],
        n_zbo=n_zbo, layers_zbo=n_zbo * p.unit_layers, Q_leak_zbo=Q_zbo, W_in_zbo=W_zbo,
        A_rad_zbo=A_rad, m_passive=m_pas, m_zbo=m_zbo,
    )
    out["winner"] = "passive" if m_pas < m_zbo else "ZBO"
    out["t_star_vented_days"] = T.t_crossover(c, UllageClosure.VENTED, 0.0, active) / DAY

    f_surf = case.surf_fraction
    if f_surf is None:
        try:
            f_surf = conduction_anchor_fraction(case.fluid, g, p.P_storage, case.p_vent, Q_pas)
        except (LiquidFullError, ValueError):
            f_surf = math.nan
    out["surf_fraction"] = f_surf

    closures = {}
    for name in case.closures:
        cl = CLOSURE_BY_NAME[name]
        if cl is UllageClosure.VENTED:
            closures[name] = dict(E_store=0.0, t_hold_days=0.0,
                                  t_star_days=out["t_star_vented_days"], liquid_full=False)
            continue
        f = 1.0 if cl is UllageClosure.HOMOGENEOUS else f_surf
        try:
            if cl is UllageClosure.SURFACE and not (f > 0.0):      # NaN or <= 0
                raise LiquidFullError("conduction anchor undefined")
            E = stored_energy(cl, case.fluid, g, p.P_storage, ClosedTankSpec(case.p_vent, f))
            E = L5.usable_energy(E, case.storage_margin)
            closures[name] = dict(E_store=E, t_hold_days=E / Q_pas / DAY,
                                  t_star_days=T.t_crossover(c, cl, E, active) / DAY,
                                  liquid_full=False)
        except LiquidFullError:
            closures[name] = dict(E_store=math.nan, t_hold_days=math.nan,
                                  t_star_days=math.nan, liquid_full=True)
    out["closures"] = closures

    # mass vs mission duration (vented): passive optimum per duration, ZBO flat
    lo, hi, npts = math.log10(1.0), math.log10(2000.0), 60
    days_grid = [10.0 ** (lo + i * (hi - lo) / (npts - 1)) for i in range(npts)]
    out["duration_days"] = days_grid
    out["duration_passive"] = [T.best_passive(c, d * DAY, UllageClosure.VENTED, 0.0)[0]
                               for d in days_grid]
    out["duration_zbo"] = m_zbo

    out["breakdown_passive"] = T.passive_breakdown(c, n_pas, t, UllageClosure.VENTED, 0.0)
    out["breakdown_zbo"] = T.zbo_breakdown(c, n_zbo)
    return out


def _case_inputs(case: AppCase):
    """Shared setup: (params, geom, trade_case, passive-optimum leak)."""
    p = S.load_params(case.register)
    e = S.environment(p, case.env)
    g = S.tank(p, case.radius, case.fill)
    c = S.trade_case(p, case.fluid, e["T_s"], case.radius, case.p_vent, case.wall_penalty,
                     case.controller_factor)
    _, n_pas = T.best_passive(c, case.days * DAY, UllageClosure.VENTED, 0.0)
    return p, e, g, c, T.Q_leak(c, n_pas)


def _resolve_f(case: AppCase, p, g, Q: float) -> float:
    if case.surf_fraction is not None:
        return case.surf_fraction
    try:
        return conduction_anchor_fraction(case.fluid, g, p.P_storage, case.p_vent, Q)
    except (LiquidFullError, ValueError):
        return math.nan


def pressure_curves(case: AppCase) -> dict:
    """Closed-tank P(t) up to the vent pressure, for the homogeneous bound and
    the two-zone surface bound at the chosen (or anchor) layer fraction."""
    p, e, g, c, Q = _case_inputs(case)
    f_surf = _resolve_f(case, p, g, Q)
    curves = {}
    for name, cl, f in (("homogeneous", UllageClosure.HOMOGENEOUS, 1.0),
                        ("surface", UllageClosure.SURFACE, f_surf)):
        try:
            if cl is UllageClosure.SURFACE and not (f > 0.0):
                raise LiquidFullError("conduction anchor undefined")
            spec = ClosedTankSpec(case.p_vent, f)
            E = stored_energy(cl, case.fluid, g, p.P_storage, spec)
            ts = np.linspace(0.0, E / Q, 80)
            P = pressure_history(cl, case.fluid, g, p.P_storage, Q, ts, spec)
            curves[name] = dict(days=(ts / DAY).tolist(), bar=(P / 1.0e5).tolist(),
                                hold_days=E / Q / DAY, liquid_full=False)
        except LiquidFullError:
            curves[name] = dict(liquid_full=True)
    return dict(curves=curves, p_vent_bar=case.p_vent / 1.0e5,
                p0_bar=p.P_storage / 1.0e5, f_surf=f_surf)


def estore_vs_f(case: AppCase) -> dict:
    """Stored energy before vent vs surface-layer fraction (the swept result):
    the surface bound rises to the homogeneous value at f = 1."""
    p, e, g, c, Q = _case_inputs(case)
    try:
        E_hom = stored_energy(UllageClosure.HOMOGENEOUS, case.fluid, g, p.P_storage,
                              ClosedTankSpec(case.p_vent))
    except LiquidFullError:
        E_hom = math.nan
    fs = np.logspace(-4.0, 0.0, 60)
    E_surf = []
    for f in fs:
        try:
            E_surf.append(stored_energy(UllageClosure.SURFACE, case.fluid, g, p.P_storage,
                                        ClosedTankSpec(case.p_vent, float(f))))
        except LiquidFullError:
            E_surf.append(math.nan)
    f_anchor = _resolve_f(case, p, g, Q)
    E_anchor = math.nan
    if f_anchor == f_anchor and f_anchor > 0.0:
        try:
            E_anchor = stored_energy(UllageClosure.SURFACE, case.fluid, g, p.P_storage,
                                     ClosedTankSpec(case.p_vent, f_anchor))
        except LiquidFullError:
            pass
    return dict(f=fs.tolist(), E_surf=E_surf, E_hom=E_hom,
                f_anchor=f_anchor, E_anchor=E_anchor)


def sankey_flows(case: AppCase) -> dict:
    """ZBO heat flow [W]: leak Q and electrical W_in both reach the radiator,
    which rejects Q + W_in. The absorbed environment power is reported too."""
    p, e, g, c, _ = _case_inputs(case)
    _, n_zbo = T.best_zbo(c)
    Q = T.Q_leak(c, n_zbo)
    W = L4.work_input(Q, c.T_cold, c.T_reject, c.eta_carnot)
    return dict(Q=Q, W=W, Q_reject=Q + W, q_env_W=e["q_abs"] * g.surface_area)


def leak_vs_layers(case: AppCase) -> dict:
    """Heat leak vs number of sub-blankets, split into the series blanket path
    (falls as 1/n) and the parallel strut path (constant floor)."""
    p, e, g, c, _ = _case_inputs(case)
    ns = list(range(1, c.n_max + 1))
    Q_strut = c.G_strut * (c.T_hot - c.T_cold)
    return dict(n=ns, Q_blanket=[T.Q_leak(c, n) - Q_strut for n in ns], Q_strut=Q_strut)


def mass_vs_layers(case: AppCase) -> dict:
    """Passive and ZBO mass vs sub-blankets at the chosen duration, with optima."""
    p, e, g, c, _ = _case_inputs(case)
    t = case.days * DAY
    ns = list(range(1, c.n_max + 1))
    _, n_pas = T.best_passive(c, t, UllageClosure.VENTED, 0.0)
    _, n_zbo = T.best_zbo(c)
    return dict(n=ns, n_max=c.n_max, n_pas=n_pas, n_zbo=n_zbo,
                m_passive=[T.passive_mass(c, n, t, UllageClosure.VENTED, 0.0) for n in ns],
                m_zbo=[T.zbo_mass(c, n) for n in ns])


def specific_power_curve(case: AppCase) -> dict:
    """Specific power W_in/Q_lift vs cold-end temperature: Carnot, the chosen
    efficiency, and each propellant at its own saturation temperature."""
    p, e, g, c, _ = _case_inputs(case)
    Tc = np.linspace(15.0, 125.0, 120)
    markers = {fl: dict(Tc=S.saturated(fl, p)["T_sat"],
                        phi=L4.specific_power(S.saturated(fl, p)["T_sat"], p.T_reject,
                                              p.eta_carnot[fl])) for fl in S.FLUIDS}
    return dict(Tc=Tc.tolist(), eta=c.eta_carnot,
                carnot=[L4.specific_power(T, c.T_reject, 1.0) for T in Tc],
                real=[L4.specific_power(T, c.T_reject, c.eta_carnot) for T in Tc],
                markers=markers)


def radiator_temp_curve(case: AppCase) -> dict:
    """Active-hardware mass vs radiator temperature (cooler rejects at T_rad),
    for the ZBO design. Shows the interior optimum the trade does not exploit."""
    p, e, g, c, _ = _case_inputs(case)
    _, n_zbo = T.best_zbo(c)
    Q = T.Q_leak(c, n_zbo)
    Trads = np.linspace(200.0, 400.0, 100)
    m_active = []
    for Trad in Trads:
        phi = L4.specific_power(c.T_cold, float(Trad), c.eta_carnot)
        W = phi * Q
        A_rad = (Q + W) / L4.radiator_flux(p.eps_rad, float(Trad), C.T_DEEP_SPACE)
        m_active.append(L4.cooler_mass_strobridge(Q, c.T_cold, float(Trad))
                        + p.s_pow * W + p.s_rad * A_rad)
    i = int(np.argmin(m_active))
    return dict(T_rad=Trads.tolist(), m_active=m_active, T_opt=float(Trads[i]),
                m_opt=float(m_active[i]), T_current=p.T_rad)
