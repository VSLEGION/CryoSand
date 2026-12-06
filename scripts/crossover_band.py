"""Find the fair closed-tank crossover band for each propellant and closure.

Insulation comes in whole sub-blankets, so for a closed tank the lighter of
(best passive) and (best partial or ZBO) can switch back and forth over a range
of durations (second report, Section 5.2). trade.t_crossover bisects and returns
one of those switches. This script scans durations with the model's own trade
functions and reports the band instead:

    first_days : first duration at which a cooled design is lighter
    last_days  : duration after which a cooled design is always lighter
    switches   : number of times the lighter design changes in between

Each edge is given twice: with ties going to the passive design (tol = 0) and
with mass differences below --tol kg ignored. The largest lead of each side
inside the band is also reported.

Examples
--------
    python scripts/crossover_band.py --save bands
    python scripts/crossover_band.py --fluid LH2 --controller-factor 1.4 --save bands_controller
    python scripts/crossover_band.py --wall-penalty --save bands_wall
    python scripts/crossover_band.py --fluid LH2 --curve hom --save fig5_1     # Fig. 5.1 data too

Every case uses the same inputs as scripts/run_case.py (register defaults,
conduction anchor at the run duration). Default durations: 57 days for LH2,
30 days for LO2 and LCH4, as in the saved baseline runs.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import scenario as S  # noqa: E402
from cryosand.core import constants as C  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.model import anchor_provider  # noqa: E402
from cryosand import trade as T  # noqa: E402

DAY = C.SECONDS_PER_DAY
CLOSURES = {"surf": UllageClosure.SURFACE, "hom": UllageClosure.HOMOGENEOUS}
DEFAULT_DAYS = {"Hydrogen": 57.0, "Oxygen": 30.0, "Methane": 30.0}


def _run_case_module():
    """Import scripts/run_case.py so this script uses exactly the same case setup."""
    spec = importlib.util.spec_from_file_location("run_case", ROOT / "scripts" / "run_case.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    return rc


# ------------------------------------------------------------------ core ---
def margin(c: T.TradeCase, t: float, closure: UllageClosure, E: float) -> tuple[float, float, float]:
    """(best passive - best cooled [kg], best passive [kg], best cooled [kg]) at duration t [s].
    A positive margin means a cooled design (partial or ZBO) is lighter."""
    pas = T.best_design(c, t, closure, Design.PASSIVE, E)[0]
    act = min(T.best_design(c, t, closure, d, E)[0] for d in (Design.PARTIAL, Design.ZBO))
    return pas - act, pas, act


def _refine(f, lo: float, hi: float, tol: float) -> float:
    """Bisect on log duration between lo (cooled not ahead by more than tol) and hi (ahead)."""
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        if f(mid) > tol:
            hi = mid
        else:
            lo = mid
        if hi / lo - 1.0 < 1e-9:
            break
    return math.sqrt(lo * hi)


def edges(t_grid: np.ndarray, d: np.ndarray, f, tol: float) -> dict:
    """Band edges from margins d on t_grid, refined with f; tol in kg."""
    ahead = d > tol
    switches = [i for i in range(1, len(t_grid)) if ahead[i] != ahead[i - 1]]
    if ahead[0]:
        return dict(first_days=None, last_days=None, switches=len(switches),
                    note="cooled design already ahead at the shortest duration scanned")
    if not ahead[-1]:
        return dict(first_days=None, last_days=None, switches=len(switches),
                    note="cooled design never stays ahead within the durations scanned")
    i_first, i_last = switches[0], switches[-1]
    first = _refine(f, t_grid[i_first - 1], t_grid[i_first], tol)
    last = _refine(f, t_grid[i_last - 1], t_grid[i_last], tol)
    inside = d[(t_grid >= first) & (t_grid <= last)]
    return dict(first_days=first / DAY, last_days=last / DAY, switches=len(switches),
                max_cooled_lead_kg=float(inside.max()) if inside.size else 0.0,
                max_passive_lead_kg=float(max(0.0, -inside.min())) if inside.size else 0.0,
                note="")


def band_case(p, rc, fluid: str, days: float, tol: float, n_grid: int, wall_penalty: bool,
              controller_factor: float | None, storage_margin: float,
              layers_per_step: int | None = None) -> list[dict]:
    """All closed-tank band rows for one propellant."""
    base = rc.run(p, fluid, "leo", p.radius, p.fill, days, p.P_vent, None,
                  storage_margin=storage_margin, wall_penalty=wall_penalty,
                  controller_factor=controller_factor, layers_per_step=layers_per_step)
    e = S.environment(p, "leo")
    c = S.trade_case(p, fluid, e["T_s"], p.radius, p.P_vent, wall_penalty, controller_factor,
                     layers_per_step, q_rad_env=S.radiator_environment_flux(p, "leo"))
    t_grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, n_grid)
    rows = []
    for tag, closure in CLOSURES.items():
        E = base[f"E_store_{tag}"]
        row = dict(fluid=fluid, closure=tag, days=days, wall_penalty=wall_penalty,
                   controller_factor=controller_factor, storage_margin=storage_margin,
                   surf_fraction=base["surf_fraction"], E_store=E,
                   t_hold_days=base[f"t_hold_{tag}_days"],
                   t_star_vented_days=base["t_star_vented_days"],
                   t_star_report1_days=base[f"t_star_{tag}_days"],
                   t_star_fair_search_days=base[f"t_star_{tag}_fair_days"])
        if base.get(f"liquid_full_{tag}") or not math.isfinite(E):
            row.update(note="liquid-full: no closed-tank band")
            rows.append(row)
            continue
        # SURFACE is priced per design at its own leak (PHASE3.md D1); HOMOGENEOUS
        # keeps its single leak-independent E. row["E_store"] stays the headline float.
        E_trade = (anchor_provider(fluid, S.tank(p, p.radius, p.fill), p.P_storage, p.P_vent,
                                   storage_margin) if closure is UllageClosure.SURFACE else E)
        d = np.array([margin(c, t, closure, E_trade)[0] for t in t_grid])
        f = lambda t, cl=closure, E=E_trade: margin(c, t, cl, E)[0]  # noqa: E731
        for label, tl in (("tol0", 0.0), (f"tol{tol:g}kg", tol)):
            for k, v in edges(t_grid, d, f, tl).items():
                row[f"{k}_{label}"] = v
        rows.append(row)
        print(f"  {fluid:8s} {tag:4s} done")
    return rows


def curve(p, rc, fluid: str, days: float, tag: str, lo: float, hi: float, n: int,
          wall_penalty: bool, controller_factor: float | None,
          layers_per_step: int | None = None) -> list[dict]:
    """Margin and best masses on a linear duration grid (data for the band figure)."""
    base = rc.run(p, fluid, "leo", p.radius, p.fill, days, p.P_vent, None,
                  wall_penalty=wall_penalty, controller_factor=controller_factor,
                  layers_per_step=layers_per_step)
    e = S.environment(p, "leo")
    c = S.trade_case(p, fluid, e["T_s"], p.radius, p.P_vent, wall_penalty, controller_factor,
                     layers_per_step, q_rad_env=S.radiator_environment_flux(p, "leo"))
    E = base[f"E_store_{tag}"]
    closure = CLOSURES[tag]
    E_trade = (anchor_provider(fluid, S.tank(p, p.radius, p.fill), p.P_storage, p.P_vent, 0.0)
               if closure is UllageClosure.SURFACE and math.isfinite(E) else E)
    out = []
    for td in np.linspace(lo, hi, n):
        dm, pas, act = margin(c, td * DAY, closure, E_trade)
        out.append(dict(days=float(td), margin_kg=dm, best_passive_kg=pas, best_cooled_kg=act))
    return out


# ------------------------------------------------------------- printing ---
def show(rows: list[dict], tol: float) -> None:
    lab = f"tol{tol:g}kg"
    print(f"\n{'fluid':9s}{'closure':8s}{'report-1':>10s}{'search':>9s}"
          f"{'band (ties to passive)':>26s}{'band (ignore <' + f'{tol:g} kg)':>24s}{'switches':>10s}")
    for r in rows:
        if r.get("note") and "first_days_tol0" not in r:
            print(f"{r['fluid']:9s}{r['closure']:8s}  {r['note']}")
            continue

        def b(k):
            a, z = r.get(f"first_days_{k}"), r.get(f"last_days_{k}")
            if a is None or z is None:
                return r.get(f"note_{k}", "n/a")[:24]
            return f"{a:.1f}" if abs(a - z) < 0.05 else f"{a:.1f} to {z:.1f}"
        print(f"{r['fluid']:9s}{r['closure']:8s}{r['t_star_report1_days']:10.1f}"
              f"{r['t_star_fair_search_days']:9.1f}{b('tol0'):>26s}{b(lab):>24s}"
              f"{r.get('switches_tol0', 0):>10d}")


# ------------------------------------------------------------------ CLI ---
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", help="parameter register YAML (default data/parameters.yaml)")
    ap.add_argument("--fluid", action="append",
                    help="LH2 | LO2 | LCH4; repeat for several (default: all three)")
    ap.add_argument("--days", type=float, help="run duration for every fluid "
                                               "(default: 57 for LH2, 30 for LO2 and LCH4)")
    ap.add_argument("--tol", type=float, default=1.0,
                    help="mass tolerance [kg] for the second set of edges (default 1)")
    ap.add_argument("--grid", type=int, default=1500,
                    help="log-spaced durations scanned from 1 to 3000 days (default 1500)")
    ap.add_argument("--wall-penalty", action="store_true", help="include the wall pressure penalty")
    ap.add_argument("--controller-factor", type=float, default=None,
                    help="cooler controller mass / cooler mass (P&K use 1.4)")
    ap.add_argument("--storage-margin", type=float, default=0.0,
                    help="usable-energy haircut for closed tanks, in [0, 1) (default 0)")
    ap.add_argument("--layers-per-step", type=int, default=None,
                    help="MLI layers per insulation design-unit (default 10; 1 = single-layer "
                         "steps, PHASE3.md WP2)")
    ap.add_argument("--curve", choices=list(CLOSURES),
                    help="also write margin vs duration for this closure (first --fluid only)")
    ap.add_argument("--curve-range", default="60:260:201",
                    help="start:stop:n days for --curve (default 60:260:201)")
    ap.add_argument("--save", metavar="NAME", help="save to runs/<timestamp>_NAME.json/.csv")
    a = ap.parse_args(argv)

    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    rc = _run_case_module()
    p = S.load_params(a.register)
    names = a.fluid or ["LH2", "LO2", "LCH4"]
    fluids = []
    for nm in names:
        fl = rc.ALIASES.get(nm.lower())
        if fl is None:
            sys.exit(f"unknown fluid {nm!r}; use LH2, LO2 or LCH4")
        fluids.append(fl)

    print(f"Scanning {a.grid} durations per closure; this takes a minute or two per fluid.")
    rows = []
    for fl in fluids:
        days = a.days if a.days is not None else DEFAULT_DAYS[fl]
        rows += band_case(p, rc, fl, days, a.tol, a.grid, a.wall_penalty,
                          a.controller_factor, a.storage_margin, a.layers_per_step)
    show(rows, a.tol)

    curve_rows = []
    if a.curve:
        lo, hi, n = a.curve_range.split(":")
        fl = fluids[0]
        days = a.days if a.days is not None else DEFAULT_DAYS[fl]
        curve_rows = curve(p, rc, fl, days, a.curve, float(lo), float(hi), int(n),
                           a.wall_penalty, a.controller_factor, a.layers_per_step)
        print(f"\nCurve: {len(curve_rows)} points, {fl} {a.curve}, {lo} to {hi} days")

    if a.save:
        meta = dict(rc.provenance(p), tool="crossover_band.py", tol_kg=a.tol, grid=a.grid)
        keys = list(dict.fromkeys(k for r in rows for k in r))
        rows = [{k: r.get(k) for k in keys} for r in rows]
        stem = rc.save(a.save, meta, rows)
        msg = f"\nSaved {stem.name}.json and .csv"
        if curve_rows:
            path = stem.with_name(stem.name + "_curve.csv")
            with path.open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(curve_rows[0]))
                w.writeheader()
                w.writerows(curve_rows)
            msg += f", and {path.name}"
        print(msg + " in runs/.")


if __name__ == "__main__":
    main()
