"""Parameter sweeps and the passive/active crossover.

Design variables: number of MLI blankets n (integer) and cryocooler lift.
Because m_penalty is concave in Q_lift (linear boil-off/power/radiator terms
plus a concave Q^0.7 cooler mass), its minimum over 0 <= Q_lift <= Q_leak is
at an end point: fully passive or full zero-boil-off (ZBO). So the trade
compares min_n(passive) against min_n(ZBO).

Every function that depends on ullage physics takes an explicit closure and
the stored energy E_store (0 for VENTED). E_store is either a fixed float
(HOMOGENEOUS, or a pinned surface fraction) or a per-design provider callable
(Q_leak, t, design) -> float from model.anchor_provider, so the SURFACE anchor
can be solved per design at its own leak (PHASE3.md D1). A float is used as-is,
leaving the homogeneous path unchanged.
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
    cooler_floor: float = 0.0   # kg, minimum cooler mass; 0 = Strobridge only (WP3, D4)
    eta_points: tuple = ()      # ((Q_W, eta), ...) for capacity-dependent eta; () = constant (WP3, D4)


def Q_leak(c: TradeCase, n: int) -> float:
    R_b = n * c.t_blanket / (c.k_eff * c.A)
    return (c.T_hot - c.T_cold) / (R_b + c.R_foam + c.R_wall) + c.G_strut * (c.T_hot - c.T_cold)


def _E_at(E_store, Q: float, t: float, design: Design) -> float:
    """Resolve E_store for one design at leak Q over duration t. A float is
    returned unchanged (HOMOGENEOUS or a pinned surface fraction); a provider
    callable from model.anchor_provider is queried per design (PHASE3.md D1)."""
    return E_store(Q, t, design) if callable(E_store) else E_store


def passive_mass(c: TradeCase, n: int, t: float, closure: UllageClosure, E_store) -> float:
    Q = Q_leak(c, n)
    E_s = 0.0 if closure is UllageClosure.VENTED else _E_at(E_store, Q, t, Design.PASSIVE)
    return n * c.rho_A_blanket * c.A + max(Q * t - E_s, 0.0) / c.h_fg


def zbo_mass(c: TradeCase, n: int) -> float:
    Q = Q_leak(c, n)
    phi = L4.specific_power(c.T_cold, c.T_reject,
                           L4.carnot_fraction(Q, c.eta_carnot, c.eta_points))
    return (n * c.rho_A_blanket * c.A
            + L4.cooler_mass(Q, c.T_cold, c.T_reject, c.cooler_floor) * (1.0 + c.controller_factor)
            + c.s_pow * phi * Q + c.s_rad * (1.0 + phi) * Q / c.q_rad)


def best_passive(c, t, closure, E_store):
    return min((passive_mass(c, n, t, closure, E_store), n) for n in range(1, c.n_max + 1))


def best_zbo(c):
    return min((zbo_mass(c, n), n) for n in range(1, c.n_max + 1))


def t_crossover(c: TradeCase, closure: UllageClosure, E_store,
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
                      E_store) -> dict:
    """Components of passive_mass [kg]. Sums to passive_mass exactly."""
    Q = Q_leak(c, n)
    E_s = 0.0 if closure is UllageClosure.VENTED else _E_at(E_store, Q, t, Design.PASSIVE)
    return dict(m_insulation=n * c.rho_A_blanket * c.A, m_cooler=0.0, m_power=0.0,
                m_radiator=0.0, m_lost=max(Q * t - E_s, 0.0) / c.h_fg)


def zbo_breakdown(c: TradeCase, n: int) -> dict:
    """Components of zbo_mass [kg]. Sums to zbo_mass exactly."""
    Q = Q_leak(c, n)
    phi = L4.specific_power(c.T_cold, c.T_reject,
                           L4.carnot_fraction(Q, c.eta_carnot, c.eta_points))
    return dict(m_insulation=n * c.rho_A_blanket * c.A,
                m_cooler=L4.cooler_mass(Q, c.T_cold, c.T_reject, c.cooler_floor) * (1.0 + c.controller_factor),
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
                E_store) -> float:
    """Mass penalty [kg] of one design at insulation n and duration t (PHASE2.md
    D2). VENTED forces E_store = 0, where PARTIAL == ZBO and PASSIVE is the
    vented passive design. E_store may be a float or a per-design provider
    (PHASE3.md D1), resolved here at this design's own leak."""
    Q = Q_leak(c, n)
    E = 0.0 if closure is UllageClosure.VENTED else _E_at(E_store, Q, t, design)
    h_fg = c.h_fg if closure is UllageClosure.VENTED else (c.h_fg_vent or c.h_fg)
    x = _design_lift(design, Q, E, t)
    m = L5.mass_at_lift(n * c.rho_A_blanket * c.A, Q, x, E, t, h_fg, c.T_cold,
                        c.T_reject, c.eta_carnot, c.s_pow, c.s_rad, c.q_rad,
                        c.controller_factor, c.cooler_floor, c.eta_points).m_penalty
    if closure is not UllageClosure.VENTED and design in (Design.PASSIVE, Design.PARTIAL):
        m += c.wall_penalty                      # closed PASSIVE/PARTIAL reach P_vent (WP4)
    return m


def best_design(c: TradeCase, t: float, closure: UllageClosure, design: Design,
                E_store, n_min: int = 1):
    """(mass [kg], n, Q_lift [W]) for the lightest insulation under one design.
    E_store is resolved per n (per leak) for the SURFACE anchor (PHASE3.md D1).
    n_min is the smallest blanket count to consider (PHASE3.md WP2; 0 = allow a
    bare tank, though with negligible wall resistance that design never wins)."""
    def entry(n):
        Q = Q_leak(c, n)
        E = 0.0 if closure is UllageClosure.VENTED else _E_at(E_store, Q, t, design)
        return (design_mass(c, n, t, closure, design, E_store), n,
                _design_lift(design, Q, E, t))

    return min((entry(n) for n in range(n_min, c.n_max + 1)), key=lambda e: e[0])


def partial_breakdown(c: TradeCase, n: int, t: float, closure: UllageClosure,
                      E_store) -> dict:
    """Components of the PARTIAL design [kg], plus its lift [W] and hold time [s]."""
    Q = Q_leak(c, n)
    E = 0.0 if closure is UllageClosure.VENTED else _E_at(E_store, Q, t, Design.PARTIAL)
    h_fg = c.h_fg if closure is UllageClosure.VENTED else (c.h_fg_vent or c.h_fg)
    x = L5.lift_partial(Q, E, t)
    bd = L5.mass_at_lift(n * c.rho_A_blanket * c.A, Q, x, E, t, h_fg, c.T_cold,
                         c.T_reject, c.eta_carnot, c.s_pow, c.s_rad, c.q_rad,
                         c.controller_factor, c.cooler_floor, c.eta_points)
    net = Q - x
    return dict(m_insulation=bd.m_insulation, m_cooler=bd.m_cooler, m_power=bd.m_power,
                m_radiator=bd.m_radiator, m_lost=bd.m_lost, Q_lift=x,
                t_hold=(E / net if net > 0.0 else math.inf))


# ----------------------------------------------- crossover band (D2) ---
# The insulation comes in whole sub-blankets, so for a closed tank the lighter of
# (best passive) and (best cooled) can switch back and forth over a range of
# durations. t_crossover bisects and returns ONE such switch; crossover_band scans
# the range and reports the band, its status, and the largest lead of each side,
# so no floor value is ever mistaken for a crossover (PHASE3.md D2).
BAND_SINGLE = "single"
BAND_BAND = "band"
BAND_ACTIVE_FROM_START = "active_from_start"
BAND_PASSIVE_THROUGHOUT = "passive_throughout"
BAND_CLOSED_NEVER_PAYS = "closed_never_pays"


@dataclass(frozen=True)
class CrossoverBand:
    """A passive/active crossover reported as a band (PHASE3.md D2). Durations in
    seconds; edges are None where undefined. status is one of:
      single             one clean passive->active crossover (cooled lighter beyond it)
      band               the lighter design alternates over a range (sub-blanket staircase)
      active_from_start  a cooled design is already lighter at the shortest duration scanned
      passive_throughout (VENTED) passive is lighter at every duration scanned
      closed_never_pays  (closed) no cooled design is ever lighter in the scanned range
    first_s/last_s are the first and last sign-change durations at zero tolerance;
    first_tol_s/last_tol_s ignore mass differences below tol_kg. The leads are the
    largest mass advantage [kg] of each side inside [first_s, last_s].
    optimizer_at_edge is True if the passive or cooled optimum sat at n_min or
    n_max anywhere on the grid (its true optimum may lie outside the range)."""
    status: str
    first_s: float | None
    last_s: float | None
    first_tol_s: float | None
    last_tol_s: float | None
    switches: int
    max_active_lead_kg: float
    max_passive_lead_kg: float
    tol_kg: float
    optimizer_at_edge: bool


def _band_scan(c: TradeCase, t: float, closure: UllageClosure,
               active: tuple[Design, ...], E_store, n_min: int):
    """(margin [kg], passive n, cooled n) at duration t. margin > 0 means a cooled
    design (min over `active`) is lighter than the best passive design."""
    pas = best_design(c, t, closure, Design.PASSIVE, E_store, n_min)
    act = min((best_design(c, t, closure, d, E_store, n_min) for d in active),
              key=lambda e: e[0])
    return pas[0] - act[0], pas[1], act[1]


def _band_edge(c, closure, active, E_store, n_min, t_lo, t_hi, tol):
    """Refine a sign-change interval (margin <= tol at t_lo, > tol at t_hi) by
    bisection on log duration [s]."""
    for _ in range(60):
        mid = math.sqrt(t_lo * t_hi)
        if _band_scan(c, mid, closure, active, E_store, n_min)[0] > tol:
            t_hi = mid
        else:
            t_lo = mid
        if t_hi / t_lo - 1.0 < 1e-9:
            break
    return math.sqrt(t_lo * t_hi)


def crossover_band(c: TradeCase, closure: UllageClosure, active: tuple[Design, ...],
                   E_store, t_grid, tol_kg: float = 1.0, n_min: int = 1) -> CrossoverBand:
    """Scan a (geometric) grid of mission durations [s] and report the passive/active
    crossover as a band (PHASE3.md D2). `active` is a non-empty tuple from
    {PARTIAL, ZBO}; E_store is a float or a per-design provider (D1)."""
    if not active:
        raise ValueError("active must be a non-empty tuple of Designs")
    ts = [float(t) for t in t_grid]
    if len(ts) < 2:
        raise ValueError("t_grid needs at least two durations")
    scan = [_band_scan(c, t, closure, active, E_store, n_min) for t in ts]
    margins = [s[0] for s in scan]

    def edges(tol):
        ahead = [m > tol for m in margins]
        sw = [i for i in range(1, len(ts)) if ahead[i] != ahead[i - 1]]
        if ahead[0] or not any(ahead):
            return None, None, len(sw)
        first = _band_edge(c, closure, active, E_store, n_min, ts[sw[0] - 1], ts[sw[0]], tol)
        last = _band_edge(c, closure, active, E_store, n_min, ts[sw[-1] - 1], ts[sw[-1]], tol)
        return first, last, len(sw)

    first0, last0, sw0 = edges(0.0)
    first_t, last_t, _ = edges(tol_kg)

    # optimizer_at_edge: True only when, AT A REPORTED BAND EDGE, the passive or
    # cooled optimum n sits at the grid boundary (n_min or n_max) -- then the true
    # optimum may lie outside the range and that edge is not trustworthy. Flagging
    # every scanned duration (short missions optimise to n_min regardless) made the
    # flag meaningless (PHASE3.md review item 3).
    def _edge_pinned(t):
        if t is None:
            return False
        _, pn, an = _band_scan(c, t, closure, active, E_store, n_min)
        return pn in (n_min, c.n_max) or an in (n_min, c.n_max)

    at_edge = _edge_pinned(first0) or _edge_pinned(last0)

    ahead0 = [m > 0.0 for m in margins]
    if ahead0[0]:
        status = BAND_ACTIVE_FROM_START
    elif not any(ahead0):
        status = (BAND_PASSIVE_THROUGHOUT if closure is UllageClosure.VENTED
                  else BAND_CLOSED_NEVER_PAYS)
    else:
        status = BAND_SINGLE if sw0 == 1 else BAND_BAND

    if first0 is not None:
        inside = [m for t, m in zip(ts, margins) if first0 <= t <= last0]
        max_active = max((m for m in inside), default=0.0)
        max_passive = max((-m for m in inside), default=0.0)
    else:
        max_active = max_passive = 0.0
    return CrossoverBand(status, first0, last0, first_t, last_t, sw0,
                         max(0.0, max_active), max(0.0, max_passive), tol_kg, at_edge)


# --------------------------------------------------- sweep / crossover map ---
# One tidy row per (cell x closure x definition) for the crossover map (PHASE3.md
# WP6). The caller builds the cells (CoolProp lives there); the sweep stays pure
# physics and only imports pandas to shape the output.
_DAY = 86400.0


@dataclass(frozen=True)
class SweepCell:
    """One grid point for trade.sweep. `labels` is free-form metadata (propellant,
    environment, radius, fill, p_vent, ...). `case` is the built TradeCase; `E`
    maps each closure to its E_store (float or per-design provider, PHASE3.md D1);
    `liquid_full` flags the closed closures whose stored energy is undefined. A
    cell whose radiator cannot reject the active heat is marked and produces only
    flagged rows."""
    labels: dict
    case: TradeCase | None
    E: dict                       # UllageClosure -> float | provider callable
    liquid_full: dict             # UllageClosure -> bool
    radiator_cannot_reject: bool = False


def _sweep_snapshot(c, t_ref, closure, active, E):
    """Reference-duration descriptors for one row: optimum n and lift per side."""
    pas = best_design(c, t_ref, closure, Design.PASSIVE, E)
    act_each = [(d, best_design(c, t_ref, closure, d, E)) for d in active]
    win_d, win = min(act_each, key=lambda e: e[1][0])
    Q_pas = Q_leak(c, pas[1])
    E_pas = 0.0 if closure is UllageClosure.VENTED else _E_at(E, Q_pas, t_ref, Design.PASSIVE)
    return dict(n_passive=pas[1], n_active=win[1], active_design=win_d.name.lower(),
                Q_leak_passive_W=Q_pas, Q_lift_active_W=win[2],
                t_hold_days=(None if closure is UllageClosure.VENTED else E_pas / Q_pas / _DAY))


def _sweep_row(cell: SweepCell, closure: UllageClosure, defn: str,
               active: tuple[Design, ...], t_grid, tol_kg: float, n_min: int,
               t_ref: float | None) -> dict:
    d = lambda x: None if x is None else x / _DAY  # noqa: E731
    row = dict(cell.labels, closure=closure.name.lower(), definition=defn)
    if cell.radiator_cannot_reject:
        row.update(status="radiator_cannot_reject", liquid_full=False,
                   radiator_cannot_reject=True, optimizer_at_edge=False)
        return row
    if closure is not UllageClosure.VENTED and cell.liquid_full.get(closure):
        row.update(status="liquid_full", liquid_full=True,
                   radiator_cannot_reject=False, optimizer_at_edge=False)
        return row
    E = cell.E[closure]
    band = crossover_band(cell.case, closure, active, E, t_grid, tol_kg=tol_kg, n_min=n_min)
    t_ref_cell = t_ref if t_ref is not None else (
        band.last_s if band.last_s is not None else float(t_grid[-1]))
    row.update(status=band.status, first_days=d(band.first_s), last_days=d(band.last_s),
               first_tol_days=d(band.first_tol_s), last_tol_days=d(band.last_tol_s),
               switches=band.switches, max_active_lead_kg=band.max_active_lead_kg,
               max_passive_lead_kg=band.max_passive_lead_kg,
               liquid_full=False, radiator_cannot_reject=False,
               optimizer_at_edge=band.optimizer_at_edge,
               **_sweep_snapshot(cell.case, t_ref_cell, closure, active, E))
    return row


def sweep(grid, closures: tuple[UllageClosure, ...], active_sets: dict, t_grid,
          *, tol_kg: float = 1.0, n_min: int = 1, t_ref: float | None = None):
    """A tidy pandas DataFrame, one row per (cell x closure x definition), for the
    crossover map (PHASE3.md WP6). `grid` is an iterable of SweepCell; `closures`
    the closures to evaluate; `active_sets` maps a definition name to its active
    Designs (e.g. {"fair": (PARTIAL, ZBO), "report1": (ZBO,)}). Band edges are in
    days; flags (`liquid_full`, `optimizer_at_edge`, `radiator_cannot_reject`)
    mark cells a map should grey out. Pandas is imported here only, so importing
    trade.py stays dependency-light."""
    rows = [_sweep_row(cell, closure, defn, active, t_grid, tol_kg, n_min, t_ref)
            for cell in grid for closure in closures
            for defn, active in active_sets.items()]
    import pandas as pd
    return pd.DataFrame(rows)
