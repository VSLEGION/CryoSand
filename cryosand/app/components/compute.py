"""App compute layer: an AppCase in, a plain results dict out.

Holds NO physics (PHASE2.md WP3). It builds model inputs through cryosand.scenario
and calls model/trade, exactly as scripts/run_case.py does, then returns plain
numbers for the figures and number cards. No streamlit import here, so it is
testable on its own; the app wraps evaluate() in st.cache_data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cryosand import bracket as B
from cryosand import scenario as S
from cryosand import trade as T
from cryosand import validation as V
from cryosand.core import constants as C
from cryosand.core import properties as props
from cryosand.core.types import Design, UllageClosure
from cryosand.layers import l3_ullage as L3
from cryosand.layers import l4_cooling as L4
from cryosand.layers import l5_closure as L5
from cryosand.model import (ClosedTankSpec, LiquidFullError, anchor_provider,
                            conduction_anchor_fraction, pressure_history, stored_energy)

DAY = C.SECONDS_PER_DAY
ROOT = Path(__file__).resolve().parents[3]
BAND_GRID_N = 120          # log-spaced durations for the app's crossover band scan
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

    # crossover as a band, not one value (PHASE3.md D2 / WP7). The SURFACE anchor
    # is priced per design through the provider (D1); HOMOGENEOUS/VENTED use the
    # single float E already computed.
    grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, BAND_GRID_N)
    surf_provider = None
    if "surface" in case.closures and f_surf == f_surf and f_surf > 0.0:
        try:
            surf_provider = anchor_provider(case.fluid, g, p.P_storage, case.p_vent,
                                            case.storage_margin)
        except LiquidFullError:
            surf_provider = None
    for name in case.closures:
        d = closures[name]
        cl = CLOSURE_BY_NAME[name]
        if d["liquid_full"]:
            d["band"] = dict(status="liquid_full", first_days=None, last_days=None, switches=0)
            continue
        E_trade = surf_provider if (cl is UllageClosure.SURFACE and surf_provider is not None) \
            else d["E_store"]
        band = T.crossover_band(c, cl, active, E_trade, grid)
        d["band"] = dict(status=band.status,
                         first_days=None if band.first_s is None else band.first_s / DAY,
                         last_days=None if band.last_s is None else band.last_s / DAY,
                         switches=band.switches, optimizer_at_edge=band.optimizer_at_edge)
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


def band_label(band: dict) -> str:
    """Human-readable crossover band for a number card (PHASE3.md WP7): edges, not
    one value. 'single 41.6 d', 'band 93.6–229.5 d', or the status word."""
    st = band["status"]
    if st == "liquid_full":
        return "LIQUID-FULL"
    if st == "active_from_start":
        return "cooled from day 0"
    if st in ("passive_throughout", "closed_never_pays"):
        return "passive always"
    a, z = band["first_days"], band["last_days"]
    if a is None:
        return st
    if z is None or abs(a - z) < 0.05:
        return f"single {a:.1f} d"
    return f"band {a:.1f}–{z:.1f} d"


# ----------------------------------------------------- crossover map (WP6/7) ---
def load_latest_sweep(runs_dir: str | Path | None = None) -> dict | None:
    """The most recent sweep saved by scripts/sweep.py, as {df, meta, path}, or
    None if none has been saved. Lets the map page load the latest grid."""
    import json

    import pandas as pd
    runs = Path(runs_dir) if runs_dir else ROOT / "runs"
    if not runs.is_dir():
        return None
    latest = None
    for jp in sorted(runs.glob("*.json")):
        try:
            meta = json.loads(jp.read_text()).get("meta", {})
        except (ValueError, OSError):
            continue
        if meta.get("tool") == "sweep.py":
            latest = jp
    if latest is None:
        return None
    data = json.loads(latest.read_text())
    return dict(df=pd.DataFrame(data["results"]), meta=data.get("meta", {}), path=str(latest))


def map_slice(df, definition: str, pvent_bar: float, fill: float, propellant: str, closure: str):
    """Rows for one (definition, P_vent, fill, propellant, closure), indexed as a
    radius x environment grid of the band first/last edges and status."""
    import numpy as np
    sel = df[(df["definition"] == definition) & (np.isclose(df["p_vent_bar"], pvent_bar))
             & (np.isclose(df["fill"], fill)) & (df["propellant"] == propellant)
             & (df["closure"] == closure)]
    radii = sorted(df["radius"].unique())
    envs = list(dict.fromkeys(df["env"]))
    first = np.full((len(radii), len(envs)), np.nan)
    last = np.full((len(radii), len(envs)), np.nan)
    status = [["" for _ in envs] for _ in radii]
    custom = [[["", "n/a", "n/a", "n/a", "n/a", "n/a"] for _ in envs] for _ in radii]

    def _num(x):
        return x if (x is not None and np.isfinite(x)) else np.nan

    for i, r in enumerate(radii):
        for j, en in enumerate(envs):
            cell = sel[(np.isclose(sel["radius"], r)) & (sel["env"] == en)]
            if cell.empty:
                continue
            row = cell.iloc[0]
            status[i][j] = row["status"]
            fd, ld = _num(row.get("first_days")), _num(row.get("last_days"))
            if fd == fd:
                first[i, j] = fd
            if ld == ld:
                last[i, j] = ld
            custom[i][j] = [row["status"],
                            "n/a" if fd != fd else f"{fd:.0f}",
                            "n/a" if ld != ld else f"{ld:.0f}",
                            _cell_str(row.get("n_passive")), _cell_str(row.get("n_active")),
                            str(row.get("active_design", "n/a"))]
    return dict(radii=radii, envs=envs, first=first, last=last, status=status, custom=custom)


def _cell_str(x) -> str:
    try:
        import numpy as np
        return "n/a" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{int(x)}"
    except (TypeError, ValueError):
        return "n/a"


# ------------------------------------------------------ validation (WP5/7) ---
def validation_datasets(kind: str | None = None) -> list[str]:
    return V.list_datasets(kind)


def bracket_curves(name: str, f_min: float = 1.0e-3, n_band: int = 5) -> dict:
    """Dense slow/fast bounds and the data points for one pressure dataset, plus
    the classification result, ready for a plotly bracket figure."""
    ds = V.load_dataset(name)
    t = np.array(ds.points["time_s"])
    P = np.array(ds.points["P_Pa"])
    P_max = float(P.max())
    tg = np.linspace(float(t.min()), float(t.max()), 120)
    fb = B.f_band(ds, f_min, n_band, P_max)
    slow, two_zone, _ = B.bounds(ds, tg, fb, P_max)
    fast = two_zone[fb[0]]
    return dict(name=name, fluid=ds.fluid, citation=ds.citation, f_min=fb[0],
                tg_days=(tg / DAY).tolist(), slow_bar=(slow / 1e5).tolist(),
                fast_bar=None if fast is None else (fast / 1e5).tolist(),
                data_days=(t / DAY).tolist(), data_bar=(P / 1e5).tolist(),
                result=B.check_dataset(ds, f_min, n_band))


def mhtb_flux_tables() -> list[dict]:
    return [V.mli_flux_gap(V.load_dataset(n)) | {"name": n} for n in V.list_datasets("flux")]


def mhtb_boiloff_rows() -> list[dict]:
    rows = []
    for name in V.list_datasets("boiloff"):
        ds = V.load_dataset(name)
        Q = ds.heat_input_W(ds.geometry.surface_area)
        h_fg = props.h_fg(ds.fluid, float(ds.meta.get("P0_Pa", 101325.0)))
        model = L3.boiloff_rate_vented(Q, h_fg)
        meas = ds.measured_boiloff_kg_s
        rows.append(dict(name=name, fluid=ds.fluid, Q_W=Q, model_kg_day=model * DAY,
                         meas_kg_day=meas * DAY, err=(model - meas) / meas, citation=ds.citation))
    return rows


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
