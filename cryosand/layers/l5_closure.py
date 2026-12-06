"""L5 - System mass closure.

m_penalty = m_insulation + m_cooler + m_power + m_radiator + m_lost

End-point optimality (Fall report s.4; PHASE2.md D1): the power, radiator and
boil-off terms are linear in Q_lift and the Strobridge cooler mass is concave
(~Q^0.7), so m_penalty is concave in Q_lift and its minimum over
0 <= Q_lift <= Q_leak sits at an end point: fully passive or full zero-boil-off.
Comparing per-watt costs,

    mu_passive = t_mission / h_fg                                   [kg/W]
    mu_active  = s_cool + s_pow*phi + s_rad*(1 + phi)/q_rad         [kg/W]

and because both multiply the same Q_leak(n), the passive design wins at
every insulation thickness iff mu_passive < mu_active, i.e. for

    t_mission < t* = h_fg * mu_active .

This closed form is the ANALYTIC LIMIT: it is exact only when the cooler mass is
a constant s_cool [kg/W], so that mu_active is a constant per-watt price. With
the Strobridge mass the crossover still exists but t* drifts weakly with leak
(cooler cost ~ Q^-0.3); trade.py and the figures use Strobridge, and this closed
form survives only as a check (test_crossover_matches_linearity_result).

For a vented tank t* is independent of insulation, tank size and environment.
A closed tank that can store energy E_store before first vent shifts it to
t* + E_store/Q_leak = t* + t_hold (report-1 definition; PHASE2.md D2 adds the
fair definition in WP2).
"""
from __future__ import annotations

from dataclasses import dataclass

from cryosand.layers import l4_cooling as L4


@dataclass(frozen=True)
class MassBreakdown:
    m_insulation: float
    m_cooler: float
    m_power: float
    m_radiator: float
    m_lost: float

    @property
    def m_penalty(self) -> float:
        return (self.m_insulation + self.m_cooler + self.m_power
                + self.m_radiator + self.m_lost)


def mass_breakdown(m_insulation: float, m_cooler: float, W_in: float,
                   s_pow: float, A_rad: float, s_rad: float, mdot_boil: float,
                   t_mission: float) -> MassBreakdown:
    """Assemble the five mass terms [kg]. m_cooler is passed in already priced
    (Strobridge, PHASE2.md D1); power and radiator are linear in their drivers."""
    return MassBreakdown(
        m_insulation=m_insulation,
        m_cooler=m_cooler,
        m_power=W_in * s_pow,
        m_radiator=A_rad * s_rad,
        m_lost=mdot_boil * t_mission,
    )


def mu_passive(t_mission: float, h_fg: float) -> float:
    """Mass cost of one watt of leak left to boil for t_mission [kg/W]."""
    return t_mission / h_fg


def mu_active(s_cool: float, phi: float, s_pow: float, s_rad: float, q_rad: float) -> float:
    """Mass cost of removing one watt of leak with a cryocooler [kg/W], in the
    constant-kg/W analytic limit (PHASE2.md D1): s_cool is the constant cooler
    specific mass. phi = W_in/Q_lift, q_rad = radiator net flux [W/m^2]."""
    return s_cool + s_pow * phi + s_rad * (1.0 + phi) / q_rad


def t_crossover_vented(h_fg: float, mu_act: float) -> float:
    """Passive/active crossover duration for a vented tank [s]. Exact in the
    constant-kg/W limit (PHASE2.md D1); use trade.t_crossover for Strobridge."""
    return h_fg * mu_act


def lift_partial(Q_leak: float, E_store: float, t_mission: float) -> float:
    """'Just-enough' cryocooler lift [W] for the PARTIAL design (PHASE2.md D2):
    the smallest lift that makes a closed tank reach P_vent exactly at mission
    end. The net leak Q_leak - x drains the stored energy E_store in time t,

        E_store / (Q_leak - x) = t   =>   x = Q_leak - E_store / t,

    clipped to [0, Q_leak]. Within the hold time (t <= E_store/Q_leak) no lift
    is needed, so x = 0 and PARTIAL = PASSIVE; a vented tank (E_store = 0) needs
    the full leak, so x = Q_leak and PARTIAL = ZBO."""
    if t_mission <= 0.0:
        return 0.0
    return min(max(Q_leak - E_store / t_mission, 0.0), Q_leak)


def mass_at_lift(m_insulation: float, Q_leak: float, x_lift: float, E_store: float,
                 t_mission: float, h_fg: float, T_cold: float, T_reject: float,
                 eta_carnot: float, s_pow: float, s_rad: float, q_rad: float,
                 controller_factor: float = 0.0, cooler_floor: float = 0.0,
                 eta_points: tuple = ()) -> MassBreakdown:
    """Mass breakdown [kg] of a closed tank at cryocooler lift x in [0, Q_leak]
    (PHASE2.md D2). Cooler mass is the Strobridge correlation (floored at
    cooler_floor, WP3), scaled by (1 + controller_factor) for the controller
    allowance (WP5); the Carnot fraction may vary with the lift (eta_points, WP3);
    power and radiator scale with the lift; the boil-off left after the lift is
    charged against the stored energy,

        m_lost = max((Q_leak - x)*t - E_store, 0) / h_fg .

    Pure: fluid properties arrive as arguments. Defaults (cooler_floor = 0,
    eta_points = ()) reproduce the Report 2 baseline. Used to brute-force the
    closed-tank optimum over x, and by design_mass / partial_breakdown."""
    phi = (L4.specific_power(T_cold, T_reject, L4.carnot_fraction(x_lift, eta_carnot, eta_points))
           if x_lift > 0.0 else 0.0)
    W_in = x_lift * phi
    A_rad = (x_lift + W_in) / q_rad
    m_lost = max((Q_leak - x_lift) * t_mission - E_store, 0.0) / h_fg
    return MassBreakdown(m_insulation=m_insulation,
                         m_cooler=(L4.cooler_mass(x_lift, T_cold, T_reject, cooler_floor)
                                   * (1.0 + controller_factor)),
                         m_power=s_pow * W_in, m_radiator=s_rad * A_rad, m_lost=m_lost)


def usable_energy(E_store: float, storage_margin: float) -> float:
    """Energy a closed tank may absorb before venting [J] (PHASE2.md WP4). A
    storage margin in [0, 1) holds back part of E_store: margin = 0 uses all of
    it (the WP2 trade), margin -> 1 leaves none, recovering the vented tank. The
    held-back energy stands in for pressure control that vents early, or for a
    design that is not run all the way to its structural limit."""
    if not 0.0 <= storage_margin < 1.0:
        raise ValueError("storage_margin must be in [0, 1)")
    return (1.0 - storage_margin) * E_store
