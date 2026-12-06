"""How far the passive/active crossover moves with the un-sourced register
parameters (PHASE3.md WP4).

For one propellant/environment/closure it reports, in days:
  * the baseline crossover band;
  * each swept register knob held at its range low and high, one at a time;
  * a seeded Monte Carlo band (every knob uniform over its range, N samples).

Swept knobs are the ranged, un-sourced parameters that move t* at the baseline
configuration (the Carnot fraction, reject temperature, controller factor,
cooler floor, power and radiator specific mass, and a foam layer). Ranged knobs
that are inert at baseline are listed, not swept.

Examples
--------
    python scripts/sensitivity.py --fluid LH2 --closure hom --save sens_lh2_hom
    python scripts/sensitivity.py --fluid LO2 --closure surf --definition report1 --n 200
"""
from __future__ import annotations

import argparse
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import register as R  # noqa: E402
from cryosand import scenario as S  # noqa: E402
from cryosand import sensitivity as SENS  # noqa: E402
from cryosand import trade as T  # noqa: E402
from cryosand.core import constants as C  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.layers import l5_closure as L5  # noqa: E402
from cryosand.model import ClosedTankSpec, LiquidFullError, anchor_provider, stored_energy  # noqa: E402

DAY = C.SECONDS_PER_DAY
CLOSURES = {"hom": UllageClosure.HOMOGENEOUS, "surf": UllageClosure.SURFACE}
ACTIVE = {"report1": (Design.ZBO,), "fair": (Design.PARTIAL, Design.ZBO)}


def _run_case_module():
    spec = importlib.util.spec_from_file_location("run_case", ROOT / "scripts" / "run_case.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    return rc


def _days(x):
    return None if x is None or not math.isfinite(x) else x / DAY


def _band_str(b) -> str:
    if b.status == T.BAND_SINGLE:
        return f"single {_days(b.first_s):.1f} d"
    if b.status == T.BAND_BAND:
        return f"band {_days(b.first_s):.1f}-{_days(b.last_s):.1f} d ({b.switches} sw)"
    return b.status


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", help="parameter register YAML (default data/parameters.yaml)")
    ap.add_argument("--fluid", default="LH2", help="LH2 | LO2 | LCH4 (default LH2)")
    ap.add_argument("--env", default="leo", help="environment key (default leo)")
    ap.add_argument("--closure", choices=list(CLOSURES), default="hom",
                    help="hom (homogeneous, fast; the research-claim bound) or surf (default hom)")
    ap.add_argument("--definition", choices=list(ACTIVE), default="fair",
                    help="report1 (passive vs ZBO) or fair (passive vs partial or ZBO) (default fair)")
    ap.add_argument("--radius", type=float, help="tank radius [m] (default: register)")
    ap.add_argument("--fill", type=float, help="fill fraction (default: register)")
    ap.add_argument("--p-vent", help="vent pressure [Pa] or 'base' (default: register P_vent)")
    ap.add_argument("--n", type=int, default=500, help="Monte Carlo samples (default 500)")
    ap.add_argument("--seed", type=int, default=0, help="Monte Carlo seed (default 0)")
    ap.add_argument("--grid", type=int, default=250,
                    help="log-spaced durations 1..3000 d for the band scan (default 250)")
    ap.add_argument("--tol", type=float, default=1.0, help="band mass tolerance [kg] (default 1)")
    ap.add_argument("--save", metavar="NAME", help="save to runs/<timestamp>_NAME.json/.csv")
    a = ap.parse_args(argv)

    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    rc = _run_case_module()
    p = S.load_params(a.register)
    fluid = rc.ALIASES.get(a.fluid.lower())
    if fluid is None:
        sys.exit(f"unknown fluid {a.fluid!r}; use LH2, LO2 or LCH4")
    radius = p.radius if a.radius is None else a.radius
    fill = p.fill if a.fill is None else a.fill
    if a.p_vent is None:
        p_vent = p.P_vent
    elif str(a.p_vent).lower() == "base":
        p_vent = p.P_base
    else:
        p_vent = float(a.p_vent)

    closure = CLOSURES[a.closure]
    active = ACTIVE[a.definition]
    e = S.environment(p, a.env)
    g = S.tank(p, radius, fill)
    c = S.trade_case(p, fluid, e["T_s"], radius, p_vent, False, None, None,
                     q_rad_env=S.radiator_environment_flux(p, a.env))

    # E_store: the single leak-independent float for HOMOGENEOUS, the per-design
    # conduction-anchor provider for SURFACE (PHASE3.md D1).
    try:
        if closure is UllageClosure.HOMOGENEOUS:
            E_store = L5.usable_energy(
                stored_energy(closure, fluid, g, p.P_storage, ClosedTankSpec(p_vent)), 0.0)
        else:
            E_store = anchor_provider(fluid, g, p.P_storage, p_vent, 0.0)
    except LiquidFullError:
        sys.exit(f"{fluid}: liquid-full before {p_vent:.0f} Pa; no closed-tank crossover to vary")

    knobs = SENS.build_knobs(R.load_register(a.register), c, fluid, p.foam_k)
    t_grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, a.grid)
    res = SENS.sensitivity(c, closure, active, E_store, knobs, t_grid,
                           tol_kg=a.tol, n_mc=a.n, seed=a.seed)

    # --------------------------------------------------------------- report ---
    print(f"\n=== Sensitivity: {fluid} | {a.env} | {a.closure} | {a.definition} | "
          f"r = {radius:.2f} m | vent {p_vent / 1e5:.2f} bar ===")
    print(f"Baseline crossover: {_band_str(res['base'])}")
    print(f"\nOne at a time ({len(knobs)} ranged, un-sourced knobs):")
    print(f"  {'parameter':34s}{'low':>10s}{'t*(low)':>14s}{'high':>10s}{'t*(high)':>14s}")
    rows = []
    for row in res["one_at_a_time"]:
        lo_d, hi_d = _days(row["first_low_s"]), _days(row["first_high_s"])
        lo_s = f"{lo_d:.1f} d" if lo_d is not None else row["status_low"]
        hi_s = f"{hi_d:.1f} d" if hi_d is not None else row["status_high"]
        print(f"  {row['name']:34s}{row['low']:>10g}{lo_s:>14s}{row['high']:>10g}{hi_s:>14s}")
        rows.append(dict(kind="one_at_a_time", **row,
                         first_low_days=lo_d, last_low_days=_days(row["last_low_s"]),
                         first_high_days=hi_d, last_high_days=_days(row["last_high_s"])))

    mc = res["monte_carlo"]
    base_single = T.t_crossover(c, closure, E_store, active)
    bs = _days(base_single)
    print(f"\nMonte Carlo (N = {mc['n']}, seed {mc['seed']}): "
          f"{mc['n_finite']} crossed, {mc['n_floor']} at floor, {mc['n_inf']} never")
    print("  statistic: one representative crossover per sample (t_crossover, as Report 2);"
          f" baseline = {('%.1f d' % bs) if bs else 'none'}")
    if mc["n_finite"]:
        print("  t* band [days]  p05 {:.1f}   p50 {:.1f}   p95 {:.1f}   (min {:.1f}, max {:.1f})".format(
            _days(mc["p05"]), _days(mc["p50"]), _days(mc["p95"]), _days(mc["min"]), _days(mc["max"])))
    rows.append(dict(kind="monte_carlo", **mc, base_single_days=bs,
                     **{f"{k}_days": _days(mc[k]) for k in ("p05", "p50", "p95", "min", "max")}))

    print("\nRanged but inert at this configuration (not swept):")
    for name, why in res["inert"].items():
        if name in R.load_register(a.register):
            print(f"  {name:34s} {why}")
        rows.append(dict(kind="inert", name=name, reason=why))

    if a.save:
        meta = dict(rc.provenance(p), tool="sensitivity.py", closure=a.closure,
                    definition=a.definition, fluid=fluid, env=a.env, radius=radius,
                    fill=fill, p_vent=p_vent, n_mc=a.n, seed=a.seed, grid=a.grid)
        keys = list(dict.fromkeys(k for r in rows for k in r))
        rows = [{k: r.get(k) for k in keys} for r in rows]
        stem = rc.save(a.save, meta, rows)
        print(f"\nSaved {stem.name}.json and .csv in runs/.")


if __name__ == "__main__":
    main()
