"""Closed-tank pressure bounds for a validation dataset (PHASE3.md WP5/WP6).

Shared by scripts/bracket_check.py, the app's Validation page, and the tests, so
the bounds are built in exactly one place. Uses CoolProp through model/properties,
like model.py; the pure file/classification helpers stay in cryosand.validation.
"""
from __future__ import annotations

import numpy as np

from cryosand import validation as V
from cryosand.core.types import UllageClosure
from cryosand.model import (ClosedTankSpec, LiquidFullError, conduction_anchor_fraction,
                            pressure_history)


def anchor_fraction(ds: V.Dataset, P_max: float):
    """The conduction-anchor surface fraction for a pressure dataset at its own
    heat input and pressure span, or None where it is undefined (liquid-full)."""
    if P_max <= float(ds.meta["P0_Pa"]):
        return None
    try:
        return conduction_anchor_fraction(ds.fluid, ds.geometry, float(ds.meta["P0_Pa"]),
                                          P_max, ds.heat_input_W(ds.geometry.surface_area))
    except (LiquidFullError, ValueError):
        return None


def f_band(ds: V.Dataset, f_min: float, n_band: int, P_max: float) -> list[float]:
    """Surface fractions from f_min up to the conduction anchor (or 0.1 if the
    anchor is undefined), ascending. f_min is the fast bound; never fitted."""
    anchor = anchor_fraction(ds, P_max)
    f_hi = anchor if anchor else 0.1
    return sorted({f_min, *np.geomspace(f_min, max(f_hi, f_min * 1.0001), n_band).tolist()})


def bounds(ds: V.Dataset, t, f_band_vals, P_max):
    """Slow (homogeneous) and per-f two-zone pressure histories [Pa] on grid t.
    Returns (slow, {f: history_or_None}, Q)."""
    g, fluid, P0 = ds.geometry, ds.fluid, float(ds.meta["P0_Pa"])
    Q = ds.heat_input_W(g.surface_area)
    slow = pressure_history(UllageClosure.HOMOGENEOUS, fluid, g, P0, Q, t, ClosedTankSpec(P_max))
    two_zone = {}
    for f in f_band_vals:
        try:
            two_zone[f] = pressure_history(UllageClosure.SURFACE, fluid, g, P0, Q, t,
                                           ClosedTankSpec(P_max, f))
        except LiquidFullError:
            two_zone[f] = None
    return slow, two_zone, Q


def check_dataset(ds: V.Dataset, f_min: float = 1.0e-3, n_band: int = 5) -> dict:
    """Classify one pressure dataset against the slow (homogeneous) and fast
    (thinnest two-zone) bounds. A finding, not a pass/fail (PHASE3.md WP5)."""
    t = np.array(ds.points["time_s"])
    P = np.array(ds.points["P_Pa"])
    P_max = float(P.max())
    Q = ds.heat_input_W(ds.geometry.surface_area)
    anchor = anchor_fraction(ds, P_max)
    fb = f_band(ds, f_min, n_band, P_max)
    slow, two_zone, _ = bounds(ds, t, fb, P_max)
    fast = two_zone[fb[0]]
    labels = (V.classify(P, slow, fast) if fast is not None
              else [V.ABOVE_FAST] * len(P))
    counts = {k: labels.count(k) for k in (V.BELOW_SLOW, V.INSIDE, V.ABOVE_FAST)}

    def first_time(label):
        for ti, lab in zip(t, labels):
            if lab == label:
                return float(ti)
        return None

    return dict(name=ds.name, fluid=ds.fluid, citation=ds.citation, n_points=len(P),
                Q_W=Q, P0_Pa=float(ds.meta["P0_Pa"]), P_max_Pa=P_max, anchor_f=anchor,
                f_min=fb[0], counts=counts,
                first_above_fast_s=first_time(V.ABOVE_FAST),
                first_below_slow_s=first_time(V.BELOW_SLOW),
                faster_than_fast=counts[V.ABOVE_FAST] > 0)
