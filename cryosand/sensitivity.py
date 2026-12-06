"""Parameter sensitivity of the passive/active crossover (PHASE3.md WP4).

Report 2 reported single crossover numbers from one register. This module shows
how far t* moves when the un-sourced register parameters take the extremes of
their declared ranges -- one at a time, and all together by Monte Carlo -- so
Report 3 can give t* as a band whose width is owned by the missing sources.

Pure Python: no CoolProp and no numpy. Each swept knob maps to a single
``TradeCase`` field (or, for foam, to its series resistance), so a perturbation
is one ``dataclasses.replace`` and never re-touches CoolProp. The caller builds
the base ``TradeCase`` and the ``E_store`` (float for HOMOGENEOUS/VENTED, or the
per-design provider for the SURFACE anchor) once and passes them in.

Only parameters that are (a) not yet sourced, (b) ranged, and (c) felt at the
baseline configuration are swept. Three ranged-but-inert knobs are deliberately
left out and reported as such: ``foam.k_eff`` and ``struts.scaling_exponent``
have no effect while foam thickness is 0 and the radius equals the strut
reference radius, and ``tank_structure.*`` act only through the (off-by-default)
wall penalty.
"""
from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable

from cryosand import trade as T
from cryosand.core.types import Design, UllageClosure

#: Ranged register entries that do not move t* at the baseline configuration,
#: with the reason. Reported for a complete accounting, never swept here.
INERT_AT_BASELINE = {
    "foam.k_eff": "no effect while foam thickness is 0 (baseline); matters only with foam.thickness",
    "struts.scaling_exponent": "no effect at radius == strut r_ref (baseline); matters only off the reference radius",
    "tank_structure.sigma_allow": "acts only through the wall penalty (off by default)",
    "tank_structure.density": "acts only through the wall penalty (off by default)",
    "tank_structure.safety_factor": "acts only through the wall penalty (off by default)",
    "tank_structure.min_gauge": "acts only through the wall penalty (off by default)",
    "tank_structure.P_base": "acts only through the wall penalty / vent-at-base option (off by default)",
}


@dataclasses.dataclass(frozen=True)
class Knob:
    """A swept register parameter: its range and how it perturbs a TradeCase."""
    name: str
    low: float
    high: float
    base: float
    apply: Callable[[T.TradeCase, float], T.TradeCase]


def _replace(field: str) -> Callable[[T.TradeCase, float], T.TradeCase]:
    return lambda c, v: dataclasses.replace(c, **{field: v})


def build_knobs(entries: dict, c: T.TradeCase, fluid: str, foam_k: float) -> list[Knob]:
    """The swept knobs for one fluid, from the register entries and base case.
    `entries` is register.load_register(); `c` the base TradeCase; `foam_k` the
    register's foam conductivity (needed to turn a foam thickness into R_foam)."""
    def foam(c, v):
        return dataclasses.replace(c, R_foam=(v / (foam_k * c.A) if v > 0.0 else 0.0))

    mapping: dict[str, Callable[[T.TradeCase, float], T.TradeCase]] = {
        f"cryocooler.eta_carnot.{fluid}": _replace("eta_carnot"),
        "cryocooler.T_reject": _replace("T_reject"),
        "cryocooler.controller_factor": _replace("controller_factor"),
        "cryocooler.floor_mass": _replace("cooler_floor"),
        "power_system.specific_mass": _replace("s_pow"),
        "radiator.areal_density": _replace("s_rad"),
        "foam.thickness": foam,
    }
    knobs = []
    for name, ap in mapping.items():
        e = entries.get(name)
        if e is not None and e.has_range:
            knobs.append(Knob(name, e.low, e.high, e.value, ap))
    return knobs


def one_at_a_time(c: T.TradeCase, closure: UllageClosure, active: tuple[Design, ...],
                  E_store, knobs: list[Knob], t_grid, tol_kg: float = 1.0):
    """Base crossover band, then the band with each knob held at its low and at
    its high (all others at base). Returns (base_band, [row, ...])."""
    base = T.crossover_band(c, closure, active, E_store, t_grid, tol_kg=tol_kg)
    rows = []
    for k in knobs:
        lo = T.crossover_band(k.apply(c, k.low), closure, active, E_store, t_grid, tol_kg=tol_kg)
        hi = T.crossover_band(k.apply(c, k.high), closure, active, E_store, t_grid, tol_kg=tol_kg)
        rows.append(dict(name=k.name, low=k.low, high=k.high, base=k.base,
                         first_low_s=lo.first_s, last_low_s=lo.last_s, status_low=lo.status,
                         first_high_s=hi.first_s, last_high_s=hi.last_s, status_high=hi.status))
    return base, rows


def monte_carlo(c: T.TradeCase, closure: UllageClosure, active: tuple[Design, ...],
                E_store, knobs: list[Knob], n: int = 500, seed: int = 0,
                t_lo: float = 3600.0) -> dict:
    """Sample every knob uniformly over its range, all at once, N times (seeded),
    and summarise the single crossover t* [s]. Samples that never cross (inf) or
    that sit on the search floor are counted out of the percentile band, so no
    sentinel is mistaken for a crossover (PHASE3.md D2)."""
    rng = random.Random(seed)
    finite: list[float] = []
    n_inf = n_floor = 0
    for _ in range(n):
        cc = c
        for k in knobs:
            cc = k.apply(cc, rng.uniform(k.low, k.high))
        tc = T.t_crossover(cc, closure, E_store, active, t_lo=t_lo)
        if not math.isfinite(tc):
            n_inf += 1
        elif tc <= t_lo * 1.0001:
            n_floor += 1
        else:
            finite.append(tc)
    finite.sort()

    def pct(q: float) -> float:
        if not finite:
            return math.nan
        return finite[min(len(finite) - 1, max(0, int(round(q * (len(finite) - 1)))))]

    return dict(n=n, seed=seed, n_finite=len(finite), n_inf=n_inf, n_floor=n_floor,
                p05=pct(0.05), p50=pct(0.50), p95=pct(0.95),
                min=(finite[0] if finite else math.nan),
                max=(finite[-1] if finite else math.nan))


def sensitivity(c: T.TradeCase, closure: UllageClosure, active: tuple[Design, ...],
                E_store, knobs: list[Knob], t_grid, *, tol_kg: float = 1.0,
                n_mc: int = 500, seed: int = 0) -> dict:
    """One-at-a-time band edges plus a seeded Monte Carlo t* band for `knobs`."""
    base, oat = one_at_a_time(c, closure, active, E_store, knobs, t_grid, tol_kg)
    mc = monte_carlo(c, closure, active, E_store, knobs, n_mc, seed)
    return dict(base=base, one_at_a_time=oat, monte_carlo=mc,
                inert=dict(INERT_AT_BASELINE))
