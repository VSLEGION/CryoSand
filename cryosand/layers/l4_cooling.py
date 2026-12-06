"""L4 - Active cooling and heat rejection.

COP_carnot = T_cold / (T_hot - T_cold)
W_in       = Q_lift / (eta_carnot * COP_carnot)
Q_reject   = Q_lift + W_in          <- the radiator rejects BOTH
A_rad      = Q_reject / (eps * sigma * (T_rad^4 - T_sink^4))

T_rad has an interior optimum (larger T_rad shrinks A_rad but raises W_in via
T_hot). Held fixed here; the optimum is noted, not exploited.
Thermodynamic vent system: deferred.
"""
from __future__ import annotations

import math

from cryosand.core.constants import SIGMA


def cop_carnot(T_cold: float, T_hot: float) -> float:
    if not T_hot > T_cold > 0:
        raise ValueError("need T_hot > T_cold > 0")
    return T_cold / (T_hot - T_cold)


def carnot_fraction(Q_lift: float, eta_const: float, points: tuple = ()) -> float:
    """Fraction of Carnot the cooler achieves (PHASE3.md WP3, D4). With no table
    (`points` empty) this is the constant `eta_const` -- the Report 2 baseline.
    When the owner supplies `points` = ((Q1, eta1), (Q2, eta2), ...) ascending in Q
    (provisional, SOURCE NEEDED: Strobridge/Radebaugh surveys), eta is log-Q linearly
    interpolated and clamped to the end points (small coolers are less efficient)."""
    if not points:
        return eta_const
    pts = sorted(points)
    if Q_lift <= pts[0][0]:
        return pts[0][1]
    if Q_lift >= pts[-1][0]:
        return pts[-1][1]
    for (q0, e0), (q1, e1) in zip(pts, pts[1:]):
        if q0 <= Q_lift <= q1:
            w = (math.log(Q_lift) - math.log(q0)) / (math.log(q1) - math.log(q0))
            return e0 + w * (e1 - e0)
    return eta_const  # unreachable


def specific_power(T_cold: float, T_hot: float, eta_carnot: float) -> float:
    """phi = W_in / Q_lift [W/W] = 1 / (eta * COP_carnot)."""
    return 1.0 / (eta_carnot * cop_carnot(T_cold, T_hot))


def work_input(Q_lift: float, T_cold: float, T_hot: float, eta_carnot: float) -> float:
    """Electrical input power W_in [W]."""
    return Q_lift * specific_power(T_cold, T_hot, eta_carnot)


def heat_rejected(Q_lift: float, W_in: float) -> float:
    """Q_reject = Q_lift + W_in [W] (first law on the cooler)."""
    return Q_lift + W_in


def radiator_flux(eps: float, T_rad: float, T_sink: float) -> float:
    """Gross radiated flux per unit radiator area [W/m^2] (one-sided)."""
    return eps * SIGMA * (T_rad**4 - T_sink**4)


def radiator_net_flux(eps: float, T_rad: float, T_sink: float,
                      q_env_rad: float = 0.0) -> float:
    """Net rejected flux [W/m^2] after the radiator re-absorbs an environmental flux
    q_env_rad (PHASE3.md WP3, D4). q_env_rad = 0 (the default) recovers the gross
    radiator_flux -- the Report 2 baseline. Raises if the radiator cannot reject
    (q_net <= 0): the environment is as warm as the radiator."""
    q = radiator_flux(eps, T_rad, T_sink) - q_env_rad
    if q <= 0.0:
        raise ValueError(
            f"radiator cannot reject heat: gross flux {radiator_flux(eps, T_rad, T_sink):.1f} "
            f"<= absorbed environmental flux {q_env_rad:.1f} W/m^2 (raise T_rad or shade it)")
    return q


def radiator_area(Q_reject: float, eps: float, T_rad: float, T_sink: float) -> float:
    """A_rad [m^2]."""
    return Q_reject / radiator_flux(eps, T_rad, T_sink)


def cooler_mass_strobridge(Q_lift: float, T_cold: float, T_reject: float) -> float:
    """Cryocooler mass [kg] from the Strobridge correlation scaled by 0.2 for
    modern coolers: m = 0.2 * Q^0.7 * ((T_h - T_c)/T_c)^1.45, Q in W.
    Source: Plachta & Kittel (2003), NTRS 20030067928.
    Concave in Q (economy of scale), so specific mass falls as Q^-0.3."""
    if Q_lift <= 0.0:
        return 0.0
    return 0.2 * Q_lift**0.7 * ((T_reject - T_cold) / T_cold) ** 1.45


def cooler_mass(Q_lift: float, T_cold: float, T_reject: float,
                floor_mass: float = 0.0) -> float:
    """Cryocooler mass [kg]: the Strobridge correlation, floored at floor_mass for
    small coolers (PHASE3.md WP3, D4). floor_mass = 0 (default) is the Report 2
    baseline. No cooler (Q_lift <= 0) weighs nothing -- the floor applies only to a
    design that actually carries a cooler."""
    if Q_lift <= 0.0:
        return 0.0
    return max(cooler_mass_strobridge(Q_lift, T_cold, T_reject), floor_mass)
