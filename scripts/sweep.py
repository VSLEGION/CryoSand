"""Sweep the crossover over the design grid and save it (PHASE3.md WP6).

One tidy row per (propellant, environment, radius, fill, P_vent, closure,
definition): band edges (days), status, optimum n per side, Q_leak, Q_lift, hold
time, and the flags `liquid_full`, `optimizer_at_edge`, `radiator_cannot_reject`.
The saved CSV/JSON feeds scripts/crossover_map.py and the app.

Default grid (PHASE3.md WP6): propellants {LH2, LO2, LCH4} x radius {1, 2, 4} m x
every environment preset x fill {0.90, 0.95} x closures {vented, surface,
homogeneous} x definitions {fair, report-1}, at P_vent = 3 bar and again at
P_base.

    python scripts/sweep.py --save map                 # full default grid
    python scripts/sweep.py --fluid LH2 --env leo --save map_lh2_leo
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import scenario as S  # noqa: E402
from cryosand import trade as T  # noqa: E402
from cryosand.core import constants as C  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.layers import l5_closure as L5  # noqa: E402
from cryosand.model import ClosedTankSpec, LiquidFullError, anchor_provider, stored_energy  # noqa: E402

DAY = C.SECONDS_PER_DAY
ALIASES = {"lh2": "Hydrogen", "lo2": "Oxygen", "lox": "Oxygen", "lch4": "Methane",
           "hydrogen": "Hydrogen", "oxygen": "Oxygen", "methane": "Methane"}
SHORT = {"Hydrogen": "LH2", "Oxygen": "LO2", "Methane": "LCH4"}
CLOSURES = (UllageClosure.VENTED, UllageClosure.SURFACE, UllageClosure.HOMOGENEOUS)
ACTIVE_SETS = {"fair": (Design.PARTIAL, Design.ZBO), "report1": (Design.ZBO,)}


def _probe_surface(prov, c, t_grid) -> None:
    """Force any conduction-anchor liquid-full failure to surface here (in the
    builder, where it is caught) rather than mid-sweep. The binding case is the
    largest leak (thinnest insulation, n=1); interior leaks are safer."""
    Q_big = T.Q_leak(c, 1)
    Q_small = T.Q_leak(c, c.n_max)
    for Q in (Q_big, Q_small):
        prov(Q, float(t_grid[0]), Design.PASSIVE)
    for t in (float(t_grid[0]), float(t_grid[-1])):
        prov(Q_big, t, Design.PARTIAL)


def build_cell(p, fluid, env_key, radius, fill, p_vent, t_grid,
               wall_penalty: bool = False) -> T.SweepCell:
    e = S.environment(p, env_key)
    g = S.tank(p, radius, fill)
    labels = dict(propellant=SHORT[fluid], env=env_key, radius=radius, fill=fill,
                  p_vent=p_vent, p_vent_bar=round(p_vent / 1e5, 3),
                  wall_penalty=wall_penalty)
    try:
        c = S.trade_case(p, fluid, e["T_s"], radius, p_vent, wall_penalty, None, None,
                         q_rad_env=S.radiator_environment_flux(p, env_key))
    except ValueError:                               # radiator net flux <= 0
        return T.SweepCell(labels, None, {}, {}, radiator_cannot_reject=True)

    E = {UllageClosure.VENTED: 0.0}
    lf = {UllageClosure.VENTED: False}
    try:
        E[UllageClosure.HOMOGENEOUS] = L5.usable_energy(
            stored_energy(UllageClosure.HOMOGENEOUS, fluid, g, p.P_storage, ClosedTankSpec(p_vent)), 0.0)
        lf[UllageClosure.HOMOGENEOUS] = False
    except LiquidFullError:
        lf[UllageClosure.HOMOGENEOUS] = True
    try:
        prov = anchor_provider(fluid, g, p.P_storage, p_vent, 0.0)
        _probe_surface(prov, c, t_grid)
        E[UllageClosure.SURFACE] = prov
        lf[UllageClosure.SURFACE] = False
    except (LiquidFullError, ValueError):
        lf[UllageClosure.SURFACE] = True
    return T.SweepCell(labels, c, E, lf)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", help="parameter register YAML (default data/parameters.yaml)")
    ap.add_argument("--fluid", action="append", help="restrict to these fluids (default all three)")
    ap.add_argument("--env", action="append", help="restrict to these environments (default all)")
    ap.add_argument("--radius", action="append", type=float, help="radii [m] (default 1 2 4)")
    ap.add_argument("--fill", action="append", type=float, help="fills (default 0.90 0.95)")
    ap.add_argument("--pvent-base", action="store_true", default=True,
                    help="also sweep P_vent = P_base (default on)")
    ap.add_argument("--no-pvent-base", dest="pvent_base", action="store_false")
    ap.add_argument("--wall-penalty", action="store_true",
                    help="also add a wall-pressure-penalty-on slice at P_vent = 3 bar "
                         "(default: penalty off everywhere, the Report 2 baseline)")
    ap.add_argument("--grid", type=int, default=60,
                    help="log-spaced durations 1..3000 d for the band scan (default 60)")
    ap.add_argument("--tol", type=float, default=1.0, help="band mass tolerance [kg] (default 1)")
    ap.add_argument("--save", metavar="NAME", help="save to runs/<timestamp>_NAME.json/.csv")
    a = ap.parse_args(argv)

    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    p = S.load_params(a.register)
    fluids = ([ALIASES[f.lower()] for f in a.fluid] if a.fluid
              else ["Hydrogen", "Oxygen", "Methane"])
    envs = a.env or list(p.environments)
    radii = a.radius or [1.0, 2.0, 4.0]
    fills = a.fill or [0.90, 0.95]
    pvents = [p.P_vent] + ([p.P_base] if a.pvent_base else [])
    t_grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, a.grid)

    # (p_vent, wall_penalty) slices: penalty always off (Report 2 baseline), plus a
    # penalty-on slice at P_vent = 3 bar only when asked (PHASE3.md review item 6;
    # at P_vent = P_base the penalty is zero, so no penalty-on slice is added there).
    pv_wp = [(pv, False) for pv in pvents]
    if a.wall_penalty:
        pv_wp.append((p.P_vent, True))

    combos = [(fl, en, r, fi, pv, wp) for fl in fluids for en in envs
              for r in radii for fi in fills for (pv, wp) in pv_wp]
    print(f"Sweeping {len(combos)} cells x {len(CLOSURES)} closures x {len(ACTIVE_SETS)} "
          f"definitions = {len(combos) * len(CLOSURES) * len(ACTIVE_SETS)} rows "
          f"(band grid {a.grid}).")

    frames, t0 = [], time.time()
    for i, (fl, en, r, fi, pv, wp) in enumerate(combos, 1):
        try:
            cell = build_cell(p, fl, en, r, fi, pv, t_grid, wp)
            df = T.sweep([cell], CLOSURES, ACTIVE_SETS, t_grid, tol_kg=a.tol)
        except (LiquidFullError, ValueError):        # unexpected mid-sweep anchor failure
            cell = build_cell(p, fl, en, r, fi, pv, t_grid, wp)
            cell.liquid_full[UllageClosure.SURFACE] = True
            df = T.sweep([cell], CLOSURES, ACTIVE_SETS, t_grid, tol_kg=a.tol)
        frames.append(df)
        if i % 10 == 0 or i == len(combos):
            print(f"  {i}/{len(combos)} cells  ({time.time() - t0:.0f}s)")

    import pandas as pd
    table = pd.concat(frames, ignore_index=True)
    print(f"\nDone: {len(table)} rows in {time.time() - t0:.0f}s.")
    _summary(table)

    if a.save:
        import importlib.util
        spec = importlib.util.spec_from_file_location("run_case", ROOT / "scripts" / "run_case.py")
        rc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rc)
        meta = dict(rc.provenance(p), tool="sweep.py", grid=a.grid, tol_kg=a.tol,
                    fluids=fluids, envs=envs, radii=radii, fills=fills,
                    pvents_bar=[round(x / 1e5, 3) for x in pvents])
        stem = rc.save(a.save, meta, table.to_dict(orient="records"))
        print(f"Saved {stem.name}.json and .csv in runs/.")


def _summary(table) -> None:
    """A quick read of where closing pays and where the closure choice flips things."""
    n_flagged = int((table["liquid_full"] | table.get("radiator_cannot_reject", False)).sum())
    print(f"Flagged cells (liquid-full / radiator): {n_flagged} of {len(table)} rows.")
    statuses = table["status"].value_counts().to_dict()
    print("Status counts:", {k: int(v) for k, v in statuses.items()})


if __name__ == "__main__":
    main()
