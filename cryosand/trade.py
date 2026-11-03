"""Parameter sweeps and the passive/active crossover.

Design variables: number of MLI blankets n (integer) and cryocooler lift.
Because m_penalty is concave in Q_lift (linear boil-off/power/radiator terms
plus a concave Q^0.7 cooler mass), its minimum over 0 <= Q_lift <= Q_leak is
at an end point: fully passive or full zero-boil-off (ZBO). So the trade
compares min_n(passive) against min_n(ZBO).

Every function that depends on ullage physics takes an explicit closure and
the stored energy E_store (0 for VENTED) computed by model.stored_energy.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from cryosand.core.types import Design, UllageClosure
from cryosand.layers import l1_insulation as L1
from cryosand.layers import l4_cooling as L4
from cryosand.layers import l5_closure as L5


@dataclass(frozen=True)
class TradeCase:
    h_fg: float            # J/kg
    T_cold: float          # K (propellant T_sat)
    T_hot: float           # K (outer surface)
    A: float               # m^2
    G_strut: float         # W/K
    t_blanket: float       # m
    k_eff: float           # W/(m K)
    rho_A_blanket: float   # kg/m^2 per blanket
    R_wall: float          # K/W
    eta_carnot: float
    T_reject: float        # K
    s_pow: float           # kg/W
    s_rad: float           # kg/m^2
    q_rad: float           # W/m^2
    n_max: int = 180
    P_vent: float = 0.0     # Pa, vent set point (0 = unset, e.g. hand-built cases)
    h_fg_vent: float = 0.0  # J/kg at P_vent; closed boil-off vents here (WP4).
    # When 0, closed boil-off falls back to the storage h_fg (WP2 behaviour).
    wall_penalty: float = 0.0  # kg, extra wall mass for a closed PASSIVE/PARTIAL design (WP4)
    controller_factor: float = 0.0  # cooler controller mass as a fraction of m_cool (WP5)
    R_foam: float = 0.0     # K/W, optional foam layer in series with the blankets (WP5)


def Q_leak(c: TradeCase, n: int) -> float:
    R_b = n * c.t_blanket / (c.k_eff * c.A)
    return (c.T_hot - c.T_cold) / (R_b + c.R_foam + c.R_wall) + c.G_strut * (c.T_hot - c.T_cold)


def passive_mass(c: TradeCase, n: int, t: float, closure: UllageClosure, E_store: float) -> float:
    Q = Q_leak(c, n)
    E_s = 0.0 if closure is UllageClosure.VENTED else E_store
    return n * c.rho_A_blanket * c.A + max(Q * t - E_s, 0.0) / c.h_fg


def zbo_mass(c: TradeCase, n: int) -> float:
    Q = Q_leak(c, n)
    phi = L4.specific_power(c.T_cold, c.T_reject, c.eta_carnot)
    return (n * c.rho_A_blanket * c.A
            + L4.cooler_mass_strobridge(Q, c.T_cold, c.T_reject) * (1.0 + c.controller_factor)
            + c.s_pow * phi * Q + c.s_rad * (1.0 + phi) * Q / c.q_rad)


def best_passive(c, t, closure, E_store):
    return min((passive_mass(c, n, t, closure, E_store), n) for n in range(1, c.n_max + 1))


def best_zbo(c):
    return min((zbo_mass(c, n), n) for n in range(1, c.n_max + 1))


def t_crossover(c: TradeCase, closure: UllageClosure, E_store: float,
                active: tuple[Design, ...], t_lo: float = 3600.0,
                t_hi: float = 3.2e9) -> float:
    """Mission duration [s] where the best PASSIVE design and the best active
    design weigh the same (PHASE2.md D2). `active` is a non-empty tuple of
    Designs from {PARTIAL, ZBO}, with no default (D5): (ZBO,) is the report-1
    definition (t* = t*_vented + t_hold) and (PARTIAL, ZBO) the fair one
    (t* = max(t*_vented, t_hold)); for a vented tank the two coincide."""
    if not active:
        raise ValueError("active must be a non-empty tuple of Designs")

    def f(t):
        passive = best_design(c, t, closure, Design.PASSIVE, E_store)[0]
        best_active = min(best_design(c, t, closure, d, E_store)[0] for d in active)
        return passive - best_active

    if f(t_lo) > 0:
        return t_lo
    if f(t_hi) < 0:
        return math.inf
    for _ in range(200):
        tm = math.sqrt(t_lo * t_hi)
        if f(tm) > 0:
            t_hi = tm
        else:
            t_lo = tm
        if t_hi / t_lo - 1.0 < 1e-9:
            break
    return math.sqrt(t_lo * t_hi)


# ------------------------------------------------------ mass breakdowns ---
def passive_breakdown(c: TradeCase, n: int, t: float, closure: UllageClosure,
                      E_store: float) -> dict:
    """Components of passive_mass [kg]. Sums to passive_mass exactly."""
    Q = Q_leak(c, n)
    E_s = 0.0 if closure is UllageClosure.VENTED else E_store
    return dict(m_insulation=n * c.rho_A_blanket * c.A, m_cooler=0.0, m_power=0.0,
                m_radiator=0.0, m_lost=max(Q * t - E_s, 0.0) / c.h_fg)


def zbo_breakdown(c: TradeCase, n: int) -> dict:
    """Components of zbo_mass [kg]. Sums to zbo_mass exactly."""
    Q = Q_leak(c, n)
    phi = L4.specific_power(c.T_cold, c.T_reject, c.eta_carnot)
    return dict(m_insulation=n * c.rho_A_blanket * c.A,
                m_cooler=L4.cooler_mass_strobridge(Q, c.T_cold, c.T_reject) * (1.0 + c.controller_factor),
                m_power=c.s_pow * phi * Q, m_radiator=c.s_rad * (1.0 + phi) * Q / c.q_rad,
                m_lost=0.0)


# ------------------------------------------------ three-design closed trade ---
def _design_lift(design: Design, Q: float, E_store: float, t: float) -> float:
    """Cryocooler lift [W] for a design: 0 (PASSIVE), the just-enough PARTIAL
    lift, or the whole leak (ZBO)."""
    if design is Design.PASSIVE:
        return 0.0
    if design is Design.ZBO:
        return Q
    if design is Design.PARTIAL:
        return L5.lift_partial(Q, E_store, t)
    raise ValueError(f"unknown design {design!r}")


def design_mass(c: TradeCase, n: int, t: float, closure: UllageClosure, design: Design,
                E_store: float) -> float:
    """Mass penalty [kg] of one design at insulation n and duration t (PHASE2.md
    D2). VENTED forces E_store = 0, where PARTIAL == ZBO and PASSIVE is the
    vented passive design."""
    Q = Q_leak(c, n)
    E = 0.0 if closure is UllageClosure.VENTED else E_store
    h_fg = c.h_fg if closure is UllageClosure.VENTED else (c.h_fg_vent or c.h_fg)
    x = _design_lift(design, Q, E, t)
    m = L5.mass_at_lift(n * c.rho_A_blanket * c.A, Q, x, E, t, h_fg, c.T_cold,
                        c.T_reject, c.eta_carnot, c.s_pow, c.s_rad, c.q_rad,
                        c.controller_factor).m_penalty
    if closure is not UllageClosure.VENTED and design in (Design.PASSIVE, Design.PARTIAL):
        m += c.wall_penalty                      # closed PASSIVE/PARTIAL reach P_vent (WP4)
    return m


def best_design(c: TradeCase, t: float, closure: UllageClosure, design: Design,
                E_store: float):
    """(mass [kg], n, Q_lift [W]) for the lightest insulation under one design."""
    E = 0.0 if closure is UllageClosure.VENTED else E_store

    def entry(n):
        return (design_mass(c, n, t, closure, design, E_store), n,
                _design_lift(design, Q_leak(c, n), E, t))

    return min((entry(n) for n in range(1, c.n_max + 1)), key=lambda e: e[0])


def partial_breakdown(c: TradeCase, n: int, t: float, closure: UllageClosure,
                      E_store: float) -> dict:
    """Components of the PARTIAL design [kg], plus its lift [W] and hold time [s]."""
    Q = Q_leak(c, n)
    E = 0.0 if closure is UllageClosure.VENTED else E_store
    h_fg = c.h_fg if closure is UllageClosure.VENTED else (c.h_fg_vent or c.h_fg)
    x = L5.lift_partial(Q, E, t)
    bd = L5.mass_at_lift(n * c.rho_A_blanket * c.A, Q, x, E, t, h_fg, c.T_cold,
                         c.T_reject, c.eta_carnot, c.s_pow, c.s_rad, c.q_rad,
                         c.controller_factor)
    net = Q - x
    return dict(m_insulation=bd.m_insulation, m_cooler=bd.m_cooler, m_power=bd.m_power,
                m_radiator=bd.m_radiator, m_lost=bd.m_lost, Q_lift=x,
                t_hold=(E / net if net > 0.0 else math.inf))
