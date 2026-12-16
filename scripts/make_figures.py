"""Report 3 outputs: every figure, table and result macro, from a committed tree.

Requires CoolProp: every fluid property is regenerated from it.
    pip install -r requirements.txt
    git commit ...                              # Gate C: the tree must be clean
    python scripts/make_figures.py              # -> report3/figures, results_macros.tex, gen_*.tex
    python scripts/make_figures.py --draft      # watermarked, allowed on a dirty/unsourced tree

The single entry point that regenerates everything Report 3 quotes (PHASE3.md
WP8): the Phase 1/2 figures whose numbers changed (cooler asymmetry, mass vs
duration, hold-time band, architecture schematics) and the Phase 3 additions
(crossover band table, controller/wall-penalty effect, sensitivity band,
Plachta & Kittel benchmark, crossover map + difference map, and the validation
bracket/MHTB figures when the owner has supplied data).

Gate C (PHASE3.md): report outputs are refused when the git tree is dirty or a
t*-driving parameter is still provisional without a range, unless --draft adds a
watermark. The rule itself lives in cryosand.gate so a test shares it.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import bracket as BR  # noqa: E402
from cryosand import gate  # noqa: E402
from cryosand import register as REG  # noqa: E402
from cryosand import scenario as S  # noqa: E402
from cryosand import sensitivity as SENS  # noqa: E402
from cryosand import validation as VAL  # noqa: E402
from cryosand.core import constants as C  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.layers import l2_wall as L2  # noqa: E402
from cryosand.layers import l3_ullage as L3  # noqa: E402
from cryosand.layers import l4_cooling as L4  # noqa: E402
from cryosand.layers import l5_closure as L5  # noqa: E402
from cryosand.model import (ClosedTankSpec, LiquidFullError, anchor_provider,  # noqa: E402
                            stored_energy, warm_zone_initial)
from cryosand.trade import (Q_leak, SweepCell, TradeCase, best_design, best_passive,  # noqa: E402
                            best_zbo, crossover_band, sweep, t_crossover, zbo_mass)

UC = UllageClosure
FAIR = (Design.PARTIAL, Design.ZBO)
REP1 = (Design.ZBO,)
FLUIDS = ["Hydrogen", "Methane", "Oxygen"]
LABEL = {"Hydrogen": "LH$_2$", "Methane": "LCH$_4$", "Oxygen": "LO$_2$"}
SHORT = {"Hydrogen": "LH2", "Methane": "LCH4", "Oxygen": "LO2"}
TAG = {"Hydrogen": "H", "Methane": "M", "Oxygen": "O"}
DAY = C.SECONDS_PER_DAY
KG_LB = 2.2046226218          # kg -> lb, for the US secondary axes (figure standard)


# ============================================================= Gate C ======
def git_dirty() -> bool:
    """True if the working tree has uncommitted changes (or git can't be read,
    which we treat as dirty so a broken check never silently 'publishes')."""
    try:
        r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                           capture_output=True, text=True)
        return r.returncode != 0 or bool(r.stdout.strip())
    except OSError:
        return True


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report-dir", default="report3",
                    help="where to write figures/, results.json, results_macros.tex, gen_*.tex "
                         "(default report3)")
    ap.add_argument("--register", default=None, help="parameter register YAML (default the repo's)")
    ap.add_argument("--draft", action="store_true",
                    help="write watermarked outputs even if Gate C is not satisfied")
    ap.add_argument("--band-grid", type=int, default=1500,
                    help="log-spaced durations for the headline band scans "
                         "(fair-trade table, macros, fig5, sensitivity; default 1500, "
                         "matching scripts/crossover_band.py so the staircase band resolves)")
    ap.add_argument("--map-grid", type=int, default=60,
                    help="log-spaced durations for the crossover-map sweep (fig8); kept "
                         "coarse because the map reads one edge per cell (default 60)")
    return ap.parse_args(argv)


# ============================================================= setup ========
ARGS = parse_args()
if not props.coolprop_available():
    sys.exit("CoolProp is required: pip install -r requirements.txt")

PAR = S.load_params(ARGS.register)
ENTRIES = REG.load_register(ARGS.register)
PROBLEMS = gate.gate_c_problems(git_dirty(), ENTRIES)
DRAFT = bool(ARGS.draft)
if PROBLEMS and not DRAFT:
    sys.exit("Gate C: refusing to write Report 3 outputs (PHASE3.md WP8):\n  - "
             + "\n  - ".join(PROBLEMS)
             + "\nCommit the tree and source/range the parameters above, or pass --draft "
               "to write watermarked outputs.")
if PROBLEMS:
    print("Gate C NOT satisfied; writing DRAFT (watermarked) outputs:\n  - " + "\n  - ".join(PROBLEMS))
WATERMARK = "DRAFT" if DRAFT else ""

REPORT_DIR = ROOT / ARGS.report_dir
OUT = REPORT_DIR / "figures"
OUT.mkdir(parents=True, exist_ok=True)

P0 = PAR.P_storage
SRC = "CoolProp"
SAT = {f: S.saturated(f, PAR) for f in FLUIDS}
ETA = PAR.eta_carnot
T_REJECT, T_RAD, EPS_RAD = PAR.T_reject, PAR.T_rad, PAR.eps_rad
EPS_OUT = PAR.eps_out
BLANKET_T, K_EFF = PAR.unit_thickness, PAR.k_eff
G_STRUT, T_WALL, K_WALL = PAR.G_strut, PAR.wall_thickness, PAR.k_wall
FILL, P_MAX = PAR.fill, PAR.P_vent
UNIT = PAR.unit_layers


def env_presets():
    envs = {S.environment(PAR, k)["label"]: S.environment(PAR, k) for k in PAR.environments}
    F_leo = S.environment(PAR, "leo")["F_planet"]
    return {k: dict(q_abs=v["q_abs"], T_s=v["T_s"]) for k, v in envs.items()}, F_leo


def geom(r):
    g = S.tank(PAR, r)
    return g.volume, g.surface_area


def case(fluid, T_s, r, **kw):
    return S.trade_case(PAR, fluid, T_s, r, **kw)


# ----------------------------------------------------------------- style ---
COL = {"Hydrogen": "#2a78d6", "Methane": "#1baf7a", "Oxygen": "#eb6834"}  # validated slots 1-3
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "lines.linewidth": 1.6, "legend.frameon": False, "savefig.dpi": 300})


def save(fig, name):
    fig.tight_layout()
    if WATERMARK:
        fig.text(0.5, 0.5, WATERMARK, fontsize=60, color="0.82", ha="center", va="center",
                 rotation=28, alpha=0.5, zorder=1000)
    fig.savefig(OUT / f"{name}.pdf")
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)


def add_lb_axis(ax):
    """US secondary mass axis [lb] opposite the SI [kg] axis (figure standard)."""
    sec = ax.secondary_yaxis("right", functions=(lambda kg: kg * KG_LB, lambda lb: lb / KG_LB))
    sec.set_ylabel("[lb]")
    return sec


results = {"property_source": SRC, "gate": {"git_dirty": git_dirty(), "draft": DRAFT,
                                            "problems": PROBLEMS}}

# ======================================================= L0 environments ===
ENV, F_leo = env_presets()
results["environments"] = ENV
results["F_leo"] = F_leo

# ================================================ Fig 1: cooler asymmetry ===
Tc = np.linspace(15, 125, 300)
fig, ax = plt.subplots(1, 2, figsize=(6.5, 2.6))
for eta, ls, lab in [(1.0, ":", "Carnot"), (0.20, "--", "20 % Carnot"), (0.075, "-", "7.5 % Carnot")]:
    phi = np.array([L4.specific_power(t, T_REJECT, eta) for t in Tc])
    ax[0].semilogy(Tc, phi, ls, color=INK2, lw=1.2, label=lab)
    ax[1].semilogy(Tc, (1 + phi) / L4.radiator_flux(EPS_RAD, T_RAD, C.T_DEEP_SPACE) * 1e2,
                   ls, color=INK2, lw=1.2)
for f in FLUIDS:
    T = SAT[f]["T_sat"]
    phi = L4.specific_power(T, T_REJECT, ETA[f])
    arad = (1 + phi) / L4.radiator_flux(EPS_RAD, T_RAD, C.T_DEEP_SPACE) * 1e2
    for a, y in [(ax[0], phi), (ax[1], arad)]:
        a.plot(T, y, "o", ms=6, color=COL[f], mec="white", mew=1.2, zorder=5)
        a.annotate(LABEL[f], (T, y), xytext=(5, 5), textcoords="offset points", color=INK)
    results.setdefault("cooler", {})[f] = dict(phi=phi, A_rad_per_100W=arad)
ax[0].set(xlabel="Cold-end temperature $T_c$ [K]", ylabel="$W_{in}/\\dot Q_{lift}$ [W/W]")
ax[1].set(xlabel="Cold-end temperature $T_c$ [K]", ylabel="Radiator area per 100 W lift [m$^2$]")
ax[0].legend(loc="upper right", fontsize=7.5)
save(fig, "fig1_cooler_asymmetry")

# ======================================== Fig 2: mass vs mission duration ===
r0 = PAR.radius
T_leo = ENV["LEO 400 km"]["T_s"]
days = np.logspace(0, 3.3, 200)
fig, ax = plt.subplots(1, 2, figsize=(6.5, 2.7), sharey=False)
for a, f in zip(ax, ["Hydrogen", "Oxygen"]):
    c = case(f, T_leo, r0)
    mp = [best_passive(c, d * DAY, UC.VENTED, 0.0)[0] for d in days]
    mz, nz = best_zbo(c)
    ts = t_crossover(c, UC.VENTED, 0.0, (Design.ZBO,)) / DAY
    a.loglog(days, mp, color=COL[f], label="Passive (vented), best $n$")
    a.axhline(mz, color=INK2, ls="--", lw=1.2, label="ZBO, best $n$")
    a.plot(ts, mz, "o", ms=7, color=COL[f], mec="white", mew=1.2, zorder=5)
    a.annotate(f"$t^*$ = {ts:.0f} d" if ts >= 10 else f"$t^*$ = {ts:.1f} d", (ts, mz),
               xytext=(8, -14), textcoords="offset points", color=INK)
    a.set_ylim(bottom=0.55 * min(mp))
    a.set(xlabel="Mission duration [days]", ylabel="Mass penalty [kg]")
    add_lb_axis(a)
    V, A = geom(r0)
    results.setdefault("fig2", {})[f] = dict(t_star_days=ts, m_zbo=mz, n_zbo=nz, V=V, A=A,
                                             Q_leak_n1=Q_leak(c, 1), Q_leak_nzbo=Q_leak(c, nz))
ax[0].legend(loc="upper left", fontsize=7.5)
save(fig, "fig2_mass_vs_duration")

# ================================================ Fig 3: crossover map (lines) ===
radii = np.linspace(0.75, 5.0, 18)
fig, ax = plt.subplots(figsize=(6.5, 3.0))
styles = {"LEO 400 km": "-", "Deep space, 1 AU": "--", "Mars transfer, 1.52 AU": ":"}
cmap = {}
for f in FLUIDS:
    for e, ls in styles.items():
        ts = [t_crossover(case(f, ENV[e]["T_s"], r), UC.VENTED, 0.0, (Design.ZBO,)) / DAY
              for r in radii]
        ax.semilogy(radii, ts, ls, color=COL[f])
        cmap[f"{f} | {e}"] = dict(zip([round(r, 3) for r in radii], ts))
    ax.annotate(LABEL[f], (radii[-1], cmap[f"{f} | LEO 400 km"][round(radii[-1], 3)]),
                xytext=(4, 0), textcoords="offset points", color=INK, va="center")
for e, ls in styles.items():
    ax.plot([], [], ls, color=INK2, label=e)
ax.legend(loc="upper right", fontsize=7.5, ncol=3, bbox_to_anchor=(1.0, 1.15))
ax.set(xlabel="Tank radius $r$ [m]  (cylinder length 1.5 $r$)",
       ylabel="Crossover duration $t^*$ [days]", xlim=(0.6, 5.5))
save(fig, "fig3_crossover_map")
results["crossover_map_days"] = cmap

# ===================== Fig 4: closed-tank hold-time band ===================
from scipy.optimize import brentq  # noqa: E402

fig, ax = plt.subplots(figsize=(6.5, 2.8))
frac = np.logspace(-4, 0, 121)
hold = {}
for f in ["Hydrogen", "Oxygen"]:
    s = SAT[f]
    c = case(f, T_leo, r0)
    _, n_p = best_passive(c, results["fig2"][f]["t_star_days"] * DAY, UC.VENTED, 0.0)
    Q = Q_leak(c, n_p)
    V, A = geom(r0)
    g = S.tank(PAR, r0)
    m = s["rho_l"] * FILL * V
    E_of = lambda x, f=f, g=g: stored_energy(UC.SURFACE, f, g, P0,  # noqa: E731
                                             ClosedTankSpec(P_MAX, min(x, 1.0)))
    E_h = stored_energy(UC.HOMOGENEOUS, f, g, P0, ClosedTankSpec(P_MAX))
    E_s = np.array([E_of(x) for x in frac])
    t_h = E_s / Q / DAY
    rho_v_max = props.rho_v_sat(f, P_MAX)
    dry = np.array([warm_zone_initial(UC.SURFACE, f, g, P0,
                                      ClosedTankSpec(P_MAX, x))[1] < rho_v_max for x in frac])
    f_dry = float(frac[dry].max()) if dry.any() else 0.0
    cp, k = props.cp_l_sat(f, s["T_sat"]), props.k_l_sat(f, P0)
    alpha = k / (s["rho_l"] * cp)
    A_int = math.pi * r0**2
    m_c = lambda t: L3.m_surf_conduction(s["rho_l"], alpha, A_int, t)  # noqa: E731
    t_cond = brentq(lambda t: E_of(m_c(t) / m) - Q * t, 1.0, 10.0 * E_h / Q, xtol=1.0)
    f_cond = m_c(t_cond) / m
    ax.loglog(frac[~dry], t_h[~dry], color=COL[f])
    ax.loglog(frac[dry], t_h[dry], ":", color=COL[f])
    ax.plot(1.0, E_h / Q / DAY, "s", ms=6, color=COL[f], mec="white", mew=1.2, zorder=5)
    ax.axhline(results["fig2"][f]["t_star_days"], color=COL[f], ls="--", lw=1.1)
    ax.plot(f_cond, t_cond / DAY, "D", ms=6, color=COL[f], mec="white", mew=1.2, zorder=5)
    i_lab = 55 if f == "Hydrogen" else 60
    ax.annotate(f"{LABEL[f]} surface bound", (frac[i_lab], t_h[i_lab]),
                xytext=(0, 8) if f == "Hydrogen" else (0, -18),
                textcoords="offset points", ha="right" if f == "Hydrogen" else "center",
                color=INK)
    x_vent, dy = (2e-3, 3) if f == "Hydrogen" else (2e-3, -10)
    ax.annotate(f"{LABEL[f]} vented $t^*$", (x_vent, results["fig2"][f]["t_star_days"]),
                xytext=(2, dy), textcoords="offset points", color=INK2, fontsize=7.5)
    hold[f] = dict(Q_leak=Q, n=n_p, m_liquid=m, T_max=props.T_sat(f, P_MAX),
                   dT=props.T_sat(f, P_MAX) - s["T_sat"], alpha=alpha, cp=cp, k=k,
                   E_hom=E_h, E_surf_1e3=E_of(1e-3), t_hold_homog_days=E_h / Q / DAY,
                   t_hold_s3_days=E_of(1e-3) / Q / DAY, t_hold_cond_days=t_cond / DAY,
                   m_cond_frac=f_cond, E_cond=E_of(f_cond), f_dry=f_dry)
ax.plot([], [], "s", color=INK2, label="homogeneous bound")
ax.plot([], [], "D", color=INK2, label="conduction-layer anchor")
ax.plot([], [], ":", color=INK2, label="layer dries out before 3 bar")
ax.legend(loc="lower right", fontsize=7.5)
ax.set(xlabel="Interface-layer mass fraction $m_{surf}/m_{liquid}$",
       ylabel="Hold time to 3 bar [days]")
save(fig, "fig4_hold_time_band")
results["hold_time"] = hold

# NOTE (PHASE3.md review item 2): the legacy single-bisection closed_crossover_days
# (s3 / cond / hom) is gone. Report 3 takes every crossover from the fair_trade band
# (below), which reports the true staircase instead of one arbitrary switch.

# ======================================================================= ===
# ======================  PHASE 3 OUTPUTS (Report 3)  =================== ===
# ======================================================================= ===
BAND_GRID = np.geomspace(1.0 * DAY, 3000.0 * DAY, ARGS.band_grid)   # headline bands (dense)
MAP_GRID = np.geomspace(1.0 * DAY, 3000.0 * DAY, ARGS.map_grid)     # fig8 crossover map (coarse)


def closed_E(fluid, g, p_vent):
    """E_store per closure for a closed tank: a float for HOMOGENEOUS, the
    per-design conduction-anchor provider for SURFACE, 0 for VENTED. Closures
    whose stored energy is undefined (liquid-full) map to None."""
    E = {UC.VENTED: 0.0}
    try:
        E[UC.HOMOGENEOUS] = L5.usable_energy(
            stored_energy(UC.HOMOGENEOUS, fluid, g, P0, ClosedTankSpec(p_vent)), 0.0)
    except LiquidFullError:
        E[UC.HOMOGENEOUS] = None
    try:
        E[UC.SURFACE] = anchor_provider(fluid, g, P0, p_vent, 0.0)
    except (LiquidFullError, ValueError):
        E[UC.SURFACE] = None
    return E


def band_days(b):
    """(first, last) band edges in days, or None if the band is undefined."""
    if b.first_s is None:
        return None
    return b.first_s / DAY, b.last_s / DAY


def fmt_days(x):
    """Day count for display: one decimal below 10 d, whole days at or above
    (Report 3 display rule, PHASE3.md review item 7). None -> en dash."""
    if x is None:
        return "--"
    return f"{x:.1f}" if x < 10.0 else f"{x:.0f}"


def band_cell(b):
    """Human-readable band cell: 'a-b d', 'a d' (single), or a status word."""
    bd = band_days(b)
    if bd is None:
        return {"single": "active at 0", "band": "-", "active_from_start": "active at 0",
                "passive_throughout": "never", "closed_never_pays": "never"}.get(b.status, b.status)
    a, z = bd
    return f"{fmt_days(a)} d" if b.status == "single" else f"{fmt_days(a)}--{fmt_days(z)} d"


# --------------- Fair-trade band table: propellant x closure x definition ---
# Baseline (r = 2 m, LEO). Both closure bounds and both crossover definitions are
# first-class (PHASE3.md). The conduction anchor is solved per design (D1).
fair = {}
g0 = S.tank(PAR, r0)
for f in FLUIDS:
    c = case(f, T_leo, r0)
    E = closed_E(f, g0, P_MAX)
    fair[f] = {}
    for clo in (UC.VENTED, UC.SURFACE, UC.HOMOGENEOUS):
        fair[f][clo.name.lower()] = {}
        for defn, active in (("fair", FAIR), ("report1", REP1)):
            if clo is not UC.VENTED and E[clo] is None:
                fair[f][clo.name.lower()][defn] = dict(status="liquid_full", cell="liquid-full")
                continue
            b = crossover_band(c, clo, active, E[clo], BAND_GRID)
            bd = band_days(b)
            fair[f][clo.name.lower()][defn] = dict(
                status=b.status, first_days=(bd[0] if bd else None),
                last_days=(bd[1] if bd else None), cell=band_cell(b),
                optimizer_at_edge=b.optimizer_at_edge)
results["fair_trade"] = fair

# --------------- Fig 5: mass saved by a cooler vs duration, with band -------
# The closed-tank crossover is a band (whole sub-blankets): the lighter design can
# alternate over a range of durations (PHASE3.md D2). Homogeneous (slow) bound.
daysf = np.geomspace(1.0, 3000.0, 240)
fig, axs = plt.subplots(1, 2, figsize=(6.5, 2.9))
for a, f in zip(axs, ["Hydrogen", "Oxygen"]):
    c = case(f, T_leo, r0)
    E = closed_E(f, g0, P_MAX)[UC.HOMOGENEOUS]
    margin = []
    for d in daysf:
        t = d * DAY
        mp = best_design(c, t, UC.HOMOGENEOUS, Design.PASSIVE, E)[0]
        ma = min(best_design(c, t, UC.HOMOGENEOUS, dz, E)[0] for dz in FAIR)
        margin.append(mp - ma)
    b = crossover_band(c, UC.HOMOGENEOUS, FAIR, E, BAND_GRID)
    bd = band_days(b)
    if bd:
        a.axvspan(bd[0], bd[1], color="0.90", lw=0, zorder=0)
    a.axhline(0, color="0.35", lw=0.8)
    a.plot(daysf, margin, color=COL[f], lw=1.6, zorder=2)
    a.set_xscale("log")
    a.set(xlabel="Mission duration [days]", ylabel="Mass saved by a cooler [kg]",
          title=f"{LABEL[f]} (closed, homogeneous bound)")
    add_lb_axis(a)
    if bd:
        lbl = (f"band {fmt_days(bd[0])}--{fmt_days(bd[1])} d" if b.status != "single"
               else f"$t^*$ {fmt_days(bd[0])} d")
        a.annotate(lbl, (math.sqrt(bd[0] * bd[1]), 0),
                   xytext=(0, 12), textcoords="offset points", ha="center", color="0.25",
                   fontsize=7.5)
save(fig, "fig5_mass_saved_band")

# --------------- Controller mass and wall-penalty effect (table) ------------
# Both options default OFF (Report 2 baseline). The table shows what turning each
# on does to the baseline mass, with the provisional register values. The
# controller factor used is the high end of the register's provisional range.
cf_entry = ENTRIES.get("cryocooler.controller_factor")
cf_on = cf_entry.high if (cf_entry and cf_entry.has_range) else 1.4
options = {}
for f in ["Hydrogen", "Oxygen"]:
    c0 = case(f, T_leo, r0)
    c_cf = case(f, T_leo, r0, controller_factor=cf_on)
    mz0, _ = best_zbo(c0)
    mz_cf = min(zbo_mass(c_cf, n) for n in range(1, c_cf.n_max + 1))
    c_wall = case(f, T_leo, r0, wall_penalty=True, p_vent=P_MAX)
    options[f] = dict(m_zbo=mz0, m_zbo_controller=mz_cf,
                      controller_factor=cf_on, controller_delta=mz_cf - mz0,
                      wall_penalty_kg=c_wall.wall_penalty)
results["options"] = options

# --------------- Sensitivity: LH2 vented t* (unique) and homogeneous band edges -
# N = 500 Monte Carlo on both (PHASE3.md review item 4). The homogeneous band is the
# headline (drives fig6 and the macros); the vented crossover is a single value.
# FOAM: it enters the model only as a SERIES resistance (R_foam, in series with the
# blankets and wall) and carries NO mass term, so the foam.thickness knob can only
# lengthen t* by cutting the heat leak -- never add a mass penalty. Reported as a
# model limitation, not a result.
sens = None
FOAM_NOTE = ("foam is a SERIES resistance (R_foam) with no mass term in the current "
             "model; the foam.thickness knob only reduces heat leak, never adds mass")


def _ser_sens(s):
    """Serialise a sensitivity() result to days for results.json."""
    return dict(
        base=dict(first_days=(s["base"].first_s / DAY if s["base"].first_s else None),
                  last_days=(s["base"].last_s / DAY if s["base"].last_s else None),
                  status=s["base"].status),
        monte_carlo={k: (v / DAY if isinstance(v, float) and v == v and v > 1e4 else v)
                     for k, v in s["monte_carlo"].items()},
        knobs=[dict(name=r["name"], low=r["low"], high=r["high"], base=r["base"],
                    first_low_days=(r["first_low_s"] / DAY if r["first_low_s"] else None),
                    first_high_days=(r["first_high_s"] / DAY if r["first_high_s"] else None),
                    status_low=r["status_low"], status_high=r["status_high"])
               for r in s["one_at_a_time"]])


try:
    f = "Hydrogen"
    c = case(f, T_leo, r0)
    E = closed_E(f, g0, P_MAX)[UC.HOMOGENEOUS]
    knobs = SENS.build_knobs(ENTRIES, c, f, PAR.foam_k)
    sens = SENS.sensitivity(c, UC.HOMOGENEOUS, FAIR, E, knobs, BAND_GRID, n_mc=500, seed=0)
    sens_v = SENS.sensitivity(c, UC.VENTED, FAIR, 0.0, knobs, BAND_GRID, n_mc=500, seed=0)
    results["sensitivity"] = dict(fluid=f, foam_note=FOAM_NOTE,
                                  homogeneous=_ser_sens(sens), vented=_ser_sens(sens_v))
    # tornado: span of first-edge t* as each knob moves low->high (homogeneous band)
    oat = results["sensitivity"]["homogeneous"]["knobs"]
    def _span(r):
        vals = [x for x in (r["first_low_days"], r["first_high_days"]) if x is not None]
        return (min(vals), max(vals)) if len(vals) == 2 else None
    nice = {"cryocooler.eta_carnot.Hydrogen": "Fraction of Carnot $\\eta$",
            "cryocooler.T_reject": "Reject temperature",
            "cryocooler.controller_factor": "Controller factor $k_{ctrl}$",
            "cryocooler.floor_mass": "Cooler floor mass",
            "power_system.specific_mass": "Power-system specific mass",
            "radiator.areal_density": "Radiator areal density",
            "foam.thickness": "Foam thickness (no mass term)"}
    bars = [(nice.get(r["name"], r["name"].split(".")[-1].replace("_", " ")), _span(r))
            for r in oat if _span(r)]
    if bars:
        base_days = results["sensitivity"]["homogeneous"]["base"]["first_days"] or 0.0
        fig, a = plt.subplots(figsize=(6.5, 0.45 * len(bars) + 1.1))
        for i, (nm, (lo, hi)) in enumerate(sorted(bars, key=lambda b: b[1][1] - b[1][0])):
            a.barh(i, hi - lo, left=lo, height=0.6, color="#9cc0ec", edgecolor=INK2)
            a.text(hi, i, f" {lo:.0f}-{hi:.0f}", va="center", fontsize=7.5, color=INK)
        a.set_yticks(range(len(bars)),
                     [nm for nm, _ in sorted(bars, key=lambda b: b[1][1] - b[1][0])])
        a.axvline(base_days, color=INK, lw=1.0, ls="--")
        a.set(xlabel="First crossover edge $t^*$ [days]  (dashed = baseline)")
        a.grid(axis="y", visible=False)
        save(fig, "fig6_sensitivity")
except Exception as exc:  # noqa: BLE001  (sensitivity is reported either way)
    print("WARNING: sensitivity figure skipped:", exc)

# --------------- Plachta & Kittel (2003) benchmark --------------------------
bench = None
if PAR.pk2003:
    ref = PAR.pk2003.get("reference_days", {})
    bench = {}
    geo = PAR.pk2003.get("geometry", {})
    for f in FLUIDS:
        c_pk = S.pk2003_case(PAR, f)                     # at the P&K tank body (sphere)
        ours = t_crossover(c_pk, UC.VENTED, 0.0, (Design.ZBO,)) / DAY
        rd = float(ref.get(f)) if ref.get(f) is not None else None
        gf = geo.get(f, {})
        bench[f] = dict(ours_days=ours, reference_days=rd,
                        ratio=(ours / rd if rd else None),
                        diameter_m=(float(gf["diameter_m"]) if gf else None),
                        shape=gf.get("shape"))
    results["benchmark"] = bench
    fig, a = plt.subplots(figsize=(6.5, 2.8))
    x = np.arange(len(FLUIDS))
    a.bar(x - 0.19, [bench[f]["ours_days"] for f in FLUIDS], 0.36, color="#9cc0ec",
          edgecolor=INK2, label="CryoSand crossover $t^*$")
    a.bar(x + 0.19, [bench[f]["reference_days"] or 0 for f in FLUIDS], 0.36, color="0.75",
          edgecolor=INK2, label="Plachta and Kittel crossover")
    a.set_yscale("log")
    a.set_xticks(x, [LABEL[f] for f in FLUIDS])
    a.set(ylabel="Crossover $t^*$ [days]")
    a.legend(fontsize=7.5)
    save(fig, "fig7_benchmark")

# --------------- Crossover map + difference map (PHASE3.md WP6) -------------
MAP_RADII = [1.0, 2.0, 4.0]
MAP_ENVS = list(PAR.environments)                       # register order
CLOSURE_ORDER = [UC.VENTED, UC.SURFACE, UC.HOMOGENEOUS]
try:
    cells = []
    for f in FLUIDS:
        for r in MAP_RADII:
            g = S.tank(PAR, r, FILL)
            E = closed_E(f, g, P_MAX)
            lf = {clo: (clo is not UC.VENTED and E[clo] is None) for clo in CLOSURE_ORDER}
            for en in MAP_ENVS:
                e = S.environment(PAR, en)
                labels = dict(propellant=SHORT[f], env=en, radius=r, fill=FILL,
                              p_vent_bar=round(P_MAX / 1e5, 3))
                try:
                    c = case(f, e["T_s"], r, p_vent=P_MAX,
                             q_rad_env=S.radiator_environment_flux(PAR, en))
                    cells.append(SweepCell(labels, c, E, lf))
                except ValueError:
                    cells.append(SweepCell(labels, None, {}, {}, radiator_cannot_reject=True))
    df = sweep(cells, tuple(CLOSURE_ORDER), {"fair": FAIR, "report1": REP1}, MAP_GRID, tol_kg=1.0)
    results["crossover_map_rows"] = int(len(df))
    dmap = df[(df["definition"] == "fair")]

    def grid_vals(dp, clo):
        val = np.full((len(MAP_RADII), len(MAP_ENVS)), np.nan)
        note = [["" for _ in MAP_ENVS] for _ in MAP_RADII]
        for i, r in enumerate(MAP_RADII):
            for j, en in enumerate(MAP_ENVS):
                cell = dp[(dp["closure"] == clo) & (dp["radius"] == r) & (dp["env"] == en)]
                if cell.empty:
                    continue
                row = cell.iloc[0]
                st = row["status"]
                if st in ("liquid_full", "radiator_cannot_reject"):
                    note[i][j] = st.replace("_", "\n")
                    continue
                a_, z_ = row.get("first_days"), row.get("last_days")
                if a_ is None or (isinstance(a_, float) and not np.isfinite(a_)):
                    note[i][j] = "passive\nalways" if st in ("passive_throughout",
                                                             "closed_never_pays") else st
                    continue
                val[i, j] = a_
                note[i][j] = (f"{fmt_days(a_)} d" if abs(a_ - z_) < 0.5
                              else f"{fmt_days(a_)}-\n{fmt_days(z_)}")
        return val, note

    SHORTENV = {"leo": "LEO", "deep": "Deep", "mars": "Mars"}
    envlab = [SHORTENV.get(en, en) for en in MAP_ENVS]

    def _ink(rgba):
        r_, g_, b_ = rgba[:3]
        return INK if (0.299 * r_ + 0.587 * g_ + 0.114 * b_) > 0.55 else "white"

    def _cells(ax, ylabels=True):
        ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_xticks(range(len(MAP_ENVS)), envlab, fontsize=8)
        ax.set_yticks(range(len(MAP_RADII)), [f"{r:g}" for r in MAP_RADII] if ylabels
                      else [""] * len(MAP_RADII), fontsize=8)
        ax.tick_params(length=0)

    # Explicit grid: three closures, their colorbar, a spacer, the difference panel and its
    # colorbar, so no colorbar sits on top of a panel.
    fig = plt.figure(figsize=(11.0, 7.4))
    gs = fig.add_gridspec(len(FLUIDS), 7, width_ratios=[1, 1, 1, 0.06, 0.42, 1, 0.06],
                          wspace=0.12, hspace=0.42, left=0.08, right=0.925, top=0.95, bottom=0.07)
    for pi, f in enumerate(FLUIDS):
        dp = dmap[dmap["propellant"] == SHORT[f]]
        gvals = {clo: grid_vals(dp, clo.name.lower()) for clo in CLOSURE_ORDER}
        # Per-row colour scale: each propellant spans a very different t* range.
        allvals = np.concatenate([gvals[clo][0].ravel() for clo in CLOSURE_ORDER])
        fin = allvals[np.isfinite(allvals)]
        vmax = float(np.nanpercentile(fin, 95)) if fin.size else 1.0
        cmap = plt.get_cmap("viridis")
        im = None
        for ci, clo in enumerate(CLOSURE_ORDER):
            val, note = gvals[clo]
            ax = fig.add_subplot(gs[pi, ci])
            im = ax.imshow(np.ma.masked_invalid(val), origin="lower", aspect="auto",
                           cmap=cmap, vmin=0, vmax=vmax)
            ax.set_facecolor("0.85")
            _cells(ax, ylabels=(ci == 0))
            if ci == 0:
                ax.set_ylabel(f"{LABEL[f]}\nradius [m]", fontsize=9)
            if pi == 0:
                ax.set_title(clo.name.lower(), fontsize=10)
            for i in range(len(MAP_RADII)):
                for j in range(len(MAP_ENVS)):
                    v = val[i, j]
                    col = _ink(cmap(min(v / vmax, 1.0))) if np.isfinite(v) else INK
                    ax.text(j, i, note[i][j].replace("-\n", "\u2013") + ("" if not np.isfinite(v)
                            or note[i][j].endswith(" d") else " d"),
                            ha="center", va="center", fontsize=7, color=col)
        cb = fig.colorbar(im, cax=fig.add_subplot(gs[pi, 3]))
        cb.set_label(f"{LABEL[f]} $t^*$ [d]", fontsize=8)
        cb.ax.tick_params(labelsize=7)
        cb.outline.set_visible(False)
        diff = gvals[UC.HOMOGENEOUS][0] - gvals[UC.SURFACE][0]
        dmax = float(np.nanmax(np.abs(diff))) if np.isfinite(diff).any() else 1.0
        cmd = plt.get_cmap("coolwarm")
        axd = fig.add_subplot(gs[pi, 5])
        imd = axd.imshow(np.ma.masked_invalid(diff), origin="lower", aspect="auto", cmap=cmd,
                         vmin=-dmax, vmax=dmax)
        axd.set_facecolor("0.85")
        _cells(axd, ylabels=False)
        if pi == 0:
            axd.set_title("homogeneous $-$ surface", fontsize=10)
        for i in range(len(MAP_RADII)):
            for j in range(len(MAP_ENVS)):
                v = diff[i, j]
                if np.isfinite(v):
                    axd.text(j, i, f"{v:+.0f} d", ha="center", va="center", fontsize=7,
                             color=_ink(cmd(0.5 + 0.5 * v / dmax)))
        cbd = fig.colorbar(imd, cax=fig.add_subplot(gs[pi, 6]))
        cbd.set_label("difference [d]", fontsize=8)
        cbd.ax.tick_params(labelsize=7)
        cbd.outline.set_visible(False)
    if WATERMARK:
        fig.text(0.5, 0.5, WATERMARK, fontsize=60, color="0.82", ha="center", va="center",
                 rotation=28, alpha=0.5, zorder=1000)
    fig.savefig(OUT / "fig8_crossover_map.pdf")   # no tight_layout: the grid above sets the spacing
    fig.savefig(OUT / "fig8_crossover_map.png")
    plt.close(fig)
except Exception as exc:  # noqa: BLE001
    print("WARNING: crossover map skipped:", exc)
    results["crossover_map_rows"] = 0

# --------------- Validation: bracket + MHTB (Gate B; data from the owner) ---
press = VAL.list_datasets("pressure")
flux = VAL.list_datasets("flux")
boil = VAL.list_datasets("boiloff")
results["validation"] = dict(pressure=press, flux=flux, boiloff=boil)
if not (press or flux or boil):
    fig, a = plt.subplots(figsize=(6.5, 2.2))
    a.axis("off")
    a.text(0.5, 0.5, "No validation datasets supplied yet (Gate B open).\n"
           "Digitize Aydelott / Lin / Van Dresar pressure histories and the MHTB\n"
           "heat-flux and boil-off data into data/validation/ to populate these figures.",
           ha="center", va="center", fontsize=10, color=INK2)
    save(fig, "fig9_validation_pending")
    results["validation"]["status"] = "no data (Gate B open)"
else:
    results["validation"]["status"] = "data present"
    # Bracket plots for each pressure dataset
    for name in press:
        try:
            ds = VAL.load_dataset(name)
            chk = BR.check_dataset(ds)
            t = np.array(ds.points["time_s"]) / DAY
            P = np.array(ds.points["P_Pa"]) / 1e5
            fb = BR.f_band(ds, chk["f_min"], 5, chk["P_max_Pa"])
            slow, two_zone, _ = BR.bounds(ds, np.array(ds.points["time_s"]), fb, chk["P_max_Pa"])
            fig, a = plt.subplots(figsize=(6.5, 3.0))
            a.plot(t, np.array(slow) / 1e5, color="#2a78d6", label="slow (homogeneous)")
            fast = two_zone[fb[0]]
            if fast is not None:
                a.plot(t, np.array(fast) / 1e5, color="#eb6834", label="fast (thin layer)")
            a.plot(t, P, "ko", ms=4, label=f"data: {ds.citation}")
            a.set(xlabel="Time [days]", ylabel="Pressure [bar]")
            a.legend(fontsize=7.5)
            save(fig, f"fig_bracket_{name}")
        except Exception as exc:  # noqa: BLE001
            print(f"WARNING: bracket figure for {name} skipped:", exc)
    results["validation"]["mhtb_flux"] = {}
    for name in flux:
        try:
            ds = VAL.load_dataset(name)
            gap = VAL.mli_flux_gap(ds)
            results["validation"]["mhtb_flux"][name] = dict(trend_miss=gap["trend_miss"],
                                                            k_eff_fit=gap["k_eff_fit"])
            fig, a = plt.subplots(figsize=(6.5, 3.0))
            Tw = [p["T_warm_K"] for p in gap["points"]]
            a.plot(Tw, [p["flux_measured"] for p in gap["points"]], "ko", label="measured")
            a.plot(Tw, [p["flux_const_keff"] for p in gap["points"]], "-", color="#2a78d6",
                   label="constant $k_{eff}$ fit")
            a.set(xlabel="Warm-boundary temperature [K]", ylabel="MLI boundary flux [W/m$^2$]")
            a.legend(fontsize=7.5)
            save(fig, f"fig_mhtb_flux_{name}")
        except Exception as exc:  # noqa: BLE001
            print(f"WARNING: MHTB flux figure for {name} skipped:", exc)

# --------------- architecture / heat-path / closures schematics -------------
try:
    spec = importlib.util.spec_from_file_location("make_schematics", ROOT / "scripts" / "make_schematics.py")
    sch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sch)
    sch.build(OUT)
except Exception as exc:  # noqa: BLE001
    print("WARNING: schematics skipped:", exc)

# ================================================ scalars for the report ===
V, A = geom(r0)
R_b1 = BLANKET_T / (K_EFF * A)
results["wall"] = dict(R_wall=L2.R_wall_plane(T_WALL, K_WALL, A), R_blanket_1=R_b1,
                       ratio=L2.R_wall_plane(T_WALL, K_WALL, A) / R_b1)
results["baseline"] = dict(r=r0, V=V, A=A, T_leo=T_leo)
(REPORT_DIR / "results.json").write_text(json.dumps(results, indent=2, default=float))


# ---------------------------------- LaTeX macros: report numbers stay in sync
def sci(x, d=1):
    m, e = f"{x:.{d}e}".split("e")
    return f"{m}\\times10^{{{int(e)}}}"


def g3(x):
    return f"{x:.3g}" if x < 100 else f"{x:.0f}"


E, F2, CM, HT = ENV, results["fig2"], results["crossover_map_days"], hold
cz = {f: case(f, T_leo, r0) for f in FLUIDS}
nz = {f: best_zbo(cz[f])[1] for f in FLUIDS}
Qz = {f: Q_leak(cz[f], nz[f]) for f in FLUIDS}
macros = {
    "PropSource": "computed with CoolProp",
    "DraftStamp": "DRAFT" if DRAFT else "",
    "GateStatus": ("clean, committed" if not PROBLEMS else f"DRAFT ({len(PROBLEMS)} open)"),
    "FLeo": f"{F_leo:.3f}",
    "qLeo": f"{E['LEO 400 km']['q_abs']:.0f}", "TsLeo": f"{E['LEO 400 km']['T_s']:.0f}",
    "qDeep": f"{E['Deep space, 1 AU']['q_abs']:.0f}", "TsDeep": f"{E['Deep space, 1 AU']['T_s']:.0f}",
    "qMars": f"{E['Mars transfer, 1.52 AU']['q_abs']:.0f}",
    "TsMars": f"{E['Mars transfer, 1.52 AU']['T_s']:.0f}",
    "Vbase": f"{V:.1f}", "Abase": f"{A:.1f}",
    "Rwall": sci(results["wall"]["R_wall"]), "Rblanket": f"{R_b1:.2f}",
    "WallRatio": sci(results["wall"]["ratio"]),
    "PhiH": f"{results['cooler']['Hydrogen']['phi']:.0f}",
    "PhiO": f"{results['cooler']['Oxygen']['phi']:.1f}",
    "PhiM": f"{results['cooler']['Methane']['phi']:.1f}",
    "ArH": f"{results['cooler']['Hydrogen']['A_rad_per_100W']:.1f}",
    "ArO": f"{results['cooler']['Oxygen']['A_rad_per_100W']:.1f}",
    "ArM": f"{results['cooler']['Methane']['A_rad_per_100W']:.1f}",
    "tsH": f"{F2['Hydrogen']['t_star_days']:.0f}", "tsO": f"{F2['Oxygen']['t_star_days']:.1f}",
    "tsM": f"{CM['Methane | LEO 400 km'][2.0]:.1f}",
    "mzH": f"{F2['Hydrogen']['m_zbo']:.0f}", "mzO": f"{F2['Oxygen']['m_zbo']:.0f}",
    "nzH": f"{UNIT * nz['Hydrogen']}", "QzH": f"{Qz['Hydrogen']:.1f}",
    "StrutShareH": f"{100 * G_STRUT * (T_leo - SAT['Hydrogen']['T_sat']) / Qz['Hydrogen']:.0f}",
    "tsHsmall": f"{CM['Hydrogen | LEO 400 km'][0.75]:.0f}", "tsHbig": f"{CM['Hydrogen | LEO 400 km'][5.0]:.0f}",
    "tsOsmall": f"{CM['Oxygen | LEO 400 km'][0.75]:.1f}", "tsObig": f"{CM['Oxygen | LEO 400 km'][5.0]:.1f}",
    "tsMsmall": f"{CM['Methane | LEO 400 km'][0.75]:.1f}", "tsMbig": f"{CM['Methane | LEO 400 km'][5.0]:.1f}",
    "EnvSpread": f"{max(100 * (max(CM[f'{fl} | {e}'][r] for e in ENV) / min(CM[f'{fl} | {e}'][r] for e in ENV) - 1) for fl in FLUIDS for r in CM[f'{FLUIDS[0]} | LEO 400 km']):.0f}",
}
for f, tag in [("Hydrogen", "H"), ("Oxygen", "O")]:
    h = HT[f]
    # Hold-time-band macros only (fig4). The conduction-anchor and legacy
    # closed-crossover macros (tcond/fcond/tcv/tcs/tcc/tch) were removed with the
    # single-bisection path (PHASE3.md review item 2); crossovers come from xfair*.
    macros.update({
        f"Qhold{tag}": f"{h['Q_leak']:.1f}", f"mliq{tag}": f"{h['m_liquid']:,.0f}".replace(",", "{,}"),
        f"dT{tag}": f"{h['dT']:.1f}", f"thom{tag}": f"{h['t_hold_homog_days']:.0f}",
        f"fdry{tag}": sci(h['f_dry'], 0) if h['f_dry'] else "0",
    })

# ---- Phase 3 macros: fair-trade headline, options, sensitivity, benchmark ---
# Band-edge macros (first/last), not one collapsed value, so prose quotes the band
# directly. For a single crossover first == last; for a liquid-full cell both are "--".
for f in FLUIDS:
    tag = TAG[f]
    hom = results["fair_trade"][f]["homogeneous"]
    for defn, stem in (("fair", "xfair"), ("report1", "xrepone")):
        d = hom[defn]
        macros[f"{stem}{tag}first"] = fmt_days(d.get("first_days"))
        macros[f"{stem}{tag}last"] = fmt_days(d.get("last_days"))
    macros[f"xvent{tag}"] = fmt_days(results["fair_trade"][f]["vented"]["fair"].get("first_days"))
for f in ["Hydrogen", "Oxygen"]:
    tag = TAG[f]
    macros[f"mzctrl{tag}"] = f"{results['options'][f]['m_zbo_controller']:.0f}"
    macros[f"wallpen{tag}"] = f"{results['options'][f]['wall_penalty_kg']:.0f}"
macros["ctrlFactor"] = f"{cf_on:g}"
if sens is not None:
    hb = results["sensitivity"]["homogeneous"]
    mc, sb = hb["monte_carlo"], hb["base"]
    macros["sensBase"] = g3(sb["first_days"]) if sb["first_days"] else sb["status"]
    macros["sensBaseLast"] = g3(sb["last_days"]) if sb["last_days"] else sb["status"]
    macros["sensMClo"] = g3(mc["p05"]) if mc.get("p05") == mc.get("p05") else "--"
    macros["sensMCmid"] = g3(mc["p50"]) if mc.get("p50") == mc.get("p50") else "--"
    macros["sensMChi"] = g3(mc["p95"]) if mc.get("p95") == mc.get("p95") else "--"
    macros["sensNfinite"] = f"{mc['n_finite']}"
    macros["sensN"] = f"{mc['n']}"
    # vented crossover sensitivity (unique t*, single value)
    vb = results["sensitivity"]["vented"]
    vmc, vsb = vb["monte_carlo"], vb["base"]
    macros["sensVentBase"] = fmt_days(vsb["first_days"]) if vsb["first_days"] else vsb["status"]
    macros["sensVentMClo"] = fmt_days(vmc["p05"]) if vmc.get("p05") == vmc.get("p05") else "--"
    macros["sensVentMChi"] = fmt_days(vmc["p95"]) if vmc.get("p95") == vmc.get("p95") else "--"
if bench is not None:
    for f in FLUIDS:
        tag = TAG[f]
        macros[f"pkOurs{tag}"] = g3(bench[f]["ours_days"])
        macros[f"pkRef{tag}"] = (f"{bench[f]['reference_days']:g}" if bench[f]["reference_days"]
                                 else "--")
        macros[f"pkRatio{tag}"] = (f"{bench[f]['ratio']:.1f}" if bench[f]["ratio"] else "--")
macros["ValidationStatus"] = results["validation"]["status"]

tex = "% AUTO-GENERATED by scripts/make_figures.py - do not edit by hand\n"
tex += "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in macros.items())
(REPORT_DIR / "results_macros.tex").write_text(tex)


# ---------------------------------- generated LaTeX tables (data, not prose) -
def _tex_escape(s: str) -> str:
    for a, b in (("\\", "\\textbackslash{}"), ("&", "\\&"), ("_", "\\_"), ("%", "\\%"),
                 ("#", "\\#"), ("$", "\\$"), ("^", "\\^{}"), ("{", "\\{"), ("}", "\\}")):
        s = s.replace(a, b)
    return s


def write_fair_trade_table():
    rows = []
    for f in FLUIDS:
        for clo in ("vented", "surface", "homogeneous"):
            d = results["fair_trade"][f][clo]
            rows.append(f"{LABEL[f]} & {clo} & {d['fair']['cell']} & {d['report1']['cell']} \\\\")
    body = "\n".join(rows)
    tex = ("% AUTO-GENERATED by scripts/make_figures.py\n"
           "\\begin{table}[H]\n\\centering\n"
           "\\caption{Passive/active crossover band at the baseline ($r=2$~m, LEO 400~km, "
           "$P_{vent}=3$~bar), by propellant, ullage closure and definition. "
           "``fair'' compares passive against the lighter of PARTIAL and ZBO; "
           "``report-1'' against ZBO alone. Bands shown as first--last day.}\n"
           "\\label{tab:fairtrade}\n"
           "\\begin{tabular}{llcc}\n\\toprule\n"
           "Propellant & Closure & Fair $t^*$ & Report-1 $t^*$ \\\\\n\\midrule\n"
           f"{body}\n\\bottomrule\n\\end{{tabular}}\n\\end{{table}}\n")
    (REPORT_DIR / "gen_fair_trade.tex").write_text(tex)


def write_benchmark_table():
    if bench is None:
        return
    rows = "\n".join(
        f"{LABEL[f]} & {macros['pkOurs' + TAG[f]]} & {macros['pkRef' + TAG[f]]} & "
        f"{macros['pkRatio' + TAG[f]]} \\\\" for f in FLUIDS)
    tex = ("% AUTO-GENERATED by scripts/make_figures.py\n"
           "\\begin{table}[H]\n\\centering\n"
           "\\caption{Plachta \\& Kittel benchmark (NASA/TM-2003-211691): CryoSand vented "
           "crossover $t^*$ beside their reported body crossover times, each evaluated at the "
           "paper's tank body (LH$_2$ 3.3~m sphere; LO$_2$, LCH$_4$ 2.2~m spheres) under their "
           "assumptions (243~K MLI boundary, 273~K reject, controller factor 1.4, "
           "$k_{eff}\\times1.8$). Both columns are crossovers. Reference values must be verified "
           "against the paper before citation.}\n"
           "\\label{tab:benchmark}\n"
           "\\begin{tabular}{lccc}\n\\toprule\n"
           "Propellant & CryoSand $t^*$ [d] & P\\&K $t^*$ [d] & ratio \\\\\n\\midrule\n"
           f"{rows}\n\\bottomrule\n\\end{{tabular}}\n\\end{{table}}\n")
    (REPORT_DIR / "gen_benchmark.tex").write_text(tex)


def write_sensitivity_table():
    if sens is None:
        return
    rows = []
    for r in results["sensitivity"]["homogeneous"]["knobs"]:
        lo = fmt_days(r['first_low_days']) if r["first_low_days"] else r["status_low"]
        hi = fmt_days(r['first_high_days']) if r["first_high_days"] else r["status_high"]
        rows.append(f"{_tex_escape(r['name'])} & {r['low']:g} & {r['high']:g} & {lo} & {hi} \\\\")
    body = "\n".join(rows)
    tex = ("% AUTO-GENERATED by scripts/make_figures.py\n"
           "\\begin{table}[H]\n\\centering\n"
           "\\caption{One-at-a-time sensitivity of the baseline LH$_2$ crossover (homogeneous, fair) "
           "to each un-sourced, ranged parameter, with the first crossover edge $t^*$ [days] at the "
           "low and high end of its range. Baseline $t^*="
           + (macros.get('sensBase', '--')) + "$~d; Monte Carlo band (N="
           + macros.get('sensN', '--') + ") $t^*\\in["
           + macros.get('sensMClo', '--') + ", " + macros.get('sensMChi', '--') + "]$~d.}\n"
           "\\label{tab:sensitivity}\n"
           "\\begin{tabular}{lcccc}\n\\toprule\n"
           "Parameter & low & high & $t^*$(low) & $t^*$(high) \\\\\n\\midrule\n"
           f"{body}\n\\bottomrule\n\\end{{tabular}}\n\\end{{table}}\n")
    (REPORT_DIR / "gen_sensitivity.tex").write_text(tex)


def write_register_appendix():
    """Appendix C: the parameter register as a table (data, not prose). Shows
    every numeric entry with its value, unit, range, provenance and note so the
    reader can see exactly which numbers are sourced and which are provisional."""
    rows = []
    for name in sorted(ENTRIES):
        e = ENTRIES[name]
        rng = f"[{e.low:g}, {e.high:g}]" if e.has_range else "--"
        val = f"{e.value:g}"
        note = _tex_escape((e.source or e.note or "")[:60])
        rows.append(f"{_tex_escape(name)} & {val} & {_tex_escape(e.unit) or '--'} & {rng} & "
                    f"{e.status} & {note} \\\\")
    body = "\n".join(rows)
    tex = ("% AUTO-GENERATED by scripts/make_figures.py\n"
           "\\chapter{Parameter Register}\\label{app:register}\n"
           "% CHECK: this table is generated from data/parameters.yaml; source the "
           "provisional rows (above all MLI $k_{eff}$, strut conductance, $\\eta$, specific "
           "masses) before publication.\n"
           "{\\footnotesize\n\\begin{longtable}{p{4.5cm}rlp{2.3cm}ll}\n"
           "\\caption{Parameter register (SI units). Status is sourced, provisional or "
           "assumption; a range is given for every provisional parameter that enters the "
           "sensitivity band.}\\label{tab:register}\\\\\n\\toprule\n"
           "Parameter & Value & Unit & Range & Status & Source / note \\\\\n\\midrule\n"
           "\\endfirsthead\n\\toprule\nParameter & Value & Unit & Range & Status & "
           "Source / note \\\\\n\\midrule\n\\endhead\n\\bottomrule\n\\endfoot\n"
           f"{body}\n") + "\\end{longtable}}\n"
    (REPORT_DIR / "appC_parameter_register.tex").write_text(tex)


def write_testlist_appendix():
    """Appendix D: the test suite as a table (data, not prose), collected from
    pytest so it always matches the code the report is built against. Handles
    both pytest output styles: node ids ('path::test') and the per-module summary
    ('path: count'); parametrised tests make per-module counts the honest figure."""
    import re as _re
    counts: dict[str, int] = {}
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
        lines = r.stdout.splitlines()
    except OSError:
        lines = []
    node = {}
    for ln in lines:
        if "::" in ln:                                        # node-id style
            path = ln.split("::", 1)[0].strip()
            node[path] = node.get(path, 0) + 1
        else:
            m = _re.match(r"\s*(\S+\.py):\s*(\d+)\s*$", ln)   # 'path: count' summary
            if m:
                counts[m.group(1)] = int(m.group(2))
    counts = counts or node
    rows = "\n".join(f"{_tex_escape(p)} & {counts[p]} \\\\" for p in sorted(counts))
    n = sum(counts.values())
    body = (f"{rows}\n\\midrule\n\\textbf{{Total}} & \\textbf{{{n}}} \\\\"
            if counts else "(pytest collection unavailable at build time) & -- \\\\")
    tex = ("% AUTO-GENERATED by scripts/make_figures.py\n"
           "\\chapter{Test List}\\label{app:tests}\n"
           f"The suite has {n} tests, collected directly from the code this report is built "
           "against. Analytic-limit and property-free tests guard the physics; the CoolProp "
           "tests exercise the closed-tank pressure bounds and the published benchmarks.\n\n"
           "\\begin{table}[H]\n\\centering\n"
           "\\caption{Automated test suite by module (pytest collection).}\\label{tab:tests}\n"
           "\\begin{tabular}{lr}\n\\toprule\nTest module & Tests \\\\\n\\midrule\n"
           f"{body}\n\\bottomrule\n\\end{{tabular}}\n\\end{{table}}\n")
    (REPORT_DIR / "appD_test_list.tex").write_text(tex)


write_fair_trade_table()
write_benchmark_table()
write_sensitivity_table()
write_register_appendix()
write_testlist_appendix()

print(f"Wrote {REPORT_DIR.name}/: {len(macros)} macros, results.json, figures/, gen_*.tex"
      + ("  [DRAFT]" if DRAFT else "  [clean]"))
