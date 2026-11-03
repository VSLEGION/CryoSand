"""Analytic limits (PROJECT.md s.7). Property-free: runs without CoolProp."""
import math

from cryosand.core.network import R_parallel, R_series, R_slab, heat_rate, k_bar, k_face
from cryosand.core.types import (Blanket, Cryocooler, Environment, InsulationStack,
                                 SaturatedState, SystemMassParams, TankGeometry, UllageClosure)
from cryosand.layers import l0_environment as L0
from cryosand.layers import l1_insulation as L1
from cryosand.layers import l2_wall as L2
from cryosand.layers import l3_ullage as L3
from cryosand.layers import l4_cooling as L4
from cryosand.layers import l5_closure as L5
from cryosand.model import run_steady

# Test fixture only: arbitrary but plausible saturated state, NOT a property source.
SAT = SaturatedState("TestFluid", 101325.0, 20.0, 4.0e5, 70.0, 1.3, source="test fixture")
GEOM = TankGeometry(2.0, 6.0, 0.002, "Al6061", 0.9)
SYSP = SystemMassParams(0.025, 5.0, 0.9, 300.0)
ENV = Environment(100.0, 4.0, 0.8)


def _stack(n, G_strut=5e-3):
    return InsulationStack(tuple(Blanket(0.025, 3e-5, 0.6) for _ in range(n)), G_strut)


def _passive():
    return Cryocooler(0.0, 20.0, 300.0, 0.075, 5.0)


# ------------------------------------------------------------- network ---
def test_harmonic_mean():
    assert k_face(2.0, 6.0) == 3.0


def test_harmonic_mean_dominated_by_poor_conductor():
    # MLI next to aluminium: face conductance ~ 2x the poor side, not ~half the good side
    assert k_face(3e-5, 150.0) < 6.001e-5


def test_series_chain():
    A, dT = 7.0, 180.0
    layers = [(0.01, 2.0), (0.002, 150.0), (0.03, 3e-5)]
    R = R_series(R_slab(t, k, A) for t, k in layers)
    R_hand = sum(t / (k * A) for t, k in layers)
    assert abs(heat_rate(dT, 0.0, R) - dT / R_hand) <= 1e-10 * dT / R_hand


def test_parallel():
    assert math.isclose(R_parallel([4.0, 4.0]), 2.0)
    assert R_parallel([math.inf, math.inf]) == math.inf
    assert math.isclose(R_parallel([3.0, math.inf]), 3.0)


def test_k_bar_linear_exact():
    a, b = 0.1, 0.002
    kb = k_bar(lambda T: a + b * T, 20.0, 300.0)
    assert math.isclose(kb, a + b * 160.0, rel_tol=1e-12)


# ------------------------------------------------------------------ L1 ---
def test_blankets_in_series_scale_as_one_over_n():
    A, Th, Tc = 100.0, 250.0, 20.0
    Q1 = L1.heat_leak(_stack(1, 0.0), A, Th, Tc, 0.0).Q_blanket
    Q4 = L1.heat_leak(_stack(4, 0.0), A, Th, Tc, 0.0).Q_blanket
    assert math.isclose(Q1 / Q4, 4.0, rel_tol=1e-12)


def test_struts_are_parallel():
    A, Th, Tc, G = 100.0, 250.0, 20.0, 5e-3
    no = L1.heat_leak(_stack(2, 0.0), A, Th, Tc, 0.0)
    yes = L1.heat_leak(_stack(2, G), A, Th, Tc, 0.0)
    assert yes.Q_blanket == no.Q_blanket            # blanket path untouched
    assert math.isclose(yes.Q_total - no.Q_total, G * (Th - Tc), rel_tol=1e-12)


# ------------------------------------------------------------------ L0 ---
def test_view_factor_limits():
    assert math.isclose(L0.view_factor_sphere_to_earth(0.0, 6.371e6), 0.5)
    assert L0.view_factor_sphere_to_earth(1e12, 6.371e6) < 1e-10


def test_surface_temperature_zero_flux_is_sink():
    assert math.isclose(L0.surface_temperature(0.0, 0.8, 4.0), 4.0)


# ------------------------------------------------------------------ L2 ---
def test_wall_cylinder_tends_to_plane():
    r, t, L, k = 2.0, 1e-5, 6.0, 150.0
    plane = L2.R_wall_plane(t, k, 2 * math.pi * r * L)
    assert math.isclose(L2.R_wall_cylinder(r, t, L, k), plane, rel_tol=1e-5)


def test_wall_is_negligible_but_computed():
    A = GEOM.surface_area
    R_w = L2.R_wall_plane(GEOM.wall_thickness, 10.0, A)  # k=10 is pessimistic for Al at 20 K
    R_b = L1.R_blankets(_stack(1), A)
    assert R_w / R_b < 1e-6


# ------------------------------------------------------------------ L3 ---
def test_zero_leak():
    assert L3.boiloff_rate_vented(0.0, 4.46e5) == 0.0


def test_m_surf_conduction_consistent_with_semi_infinite_solution():
    rho, cp, k, A, q, t = 70.0, 9700.0, 0.1, 10.0, 0.3, 86400.0
    alpha = k / (rho * cp)
    dTs = 2 * q / k * math.sqrt(alpha * t / math.pi)       # Carslaw & Jaeger
    m = L3.m_surf_conduction(rho, alpha, A, t)
    assert math.isclose(m * cp * dTs, q * A * t, rel_tol=1e-12)


def test_hold_time():
    assert L3.hold_time(1e6, 10.0) == 1e5
    assert L3.hold_time(1e6, 0.0) == math.inf


# ------------------------------------------------------------------ L4 ---
def test_carnot_limits():
    assert math.isclose(L4.specific_power(20.0, 300.0, 1.0), 14.0)
    assert math.isclose(L4.specific_power(90.0, 300.0, 1.0), 210.0 / 90.0)


def test_radiator_rejects_lift_plus_work():
    W = L4.work_input(10.0, 20.0, 300.0, 0.1)
    assert math.isclose(L4.heat_rejected(10.0, W), 10.0 + 140.0 * 10.0)


# --------------------------------------------------------- end to end ---
def test_zbo_balance():
    base = run_steady(SAT, GEOM, _stack(2), ENV, _passive(), SYSP, 150.0, 1e7,
                      UllageClosure.VENTED)
    cooler = Cryocooler(base.Q_leak, 20.0, 300.0, 0.075, 5.0)
    zbo = run_steady(SAT, GEOM, _stack(2), ENV, cooler, SYSP, 150.0, 1e7, UllageClosure.VENTED)
    assert abs(zbo.mdot_boil) <= 1e-6
    assert zbo.mass.m_lost == 0.0


def _mu_active_const():
    """Per-watt active cost in the constant-kg/W limit, from the fixture masses."""
    phi = L4.specific_power(20.0, 300.0, 0.075)
    q_rad = L4.radiator_flux(SYSP.eps_radiator, SYSP.T_radiator, ENV.T_sink)
    return L5.mu_active(_passive().s_cool_const, phi, SYSP.specific_mass_power,
                        SYSP.areal_density_radiator, q_rad)


def _best(t, mode, n_max=12):
    """Best mass over insulation. 'passive' via run_steady; 'active' in the
    constant-kg/W analytic limit (m_ins + Q * mu_active). run_steady prices the
    cooler with Strobridge now (D1), so the closed form t* = h_fg * mu_active is
    checked against the constant model it is derived from, not against Strobridge."""
    mu_act = _mu_active_const()
    best = math.inf
    for n in range(1, n_max + 1):
        r0 = run_steady(SAT, GEOM, _stack(n), ENV, _passive(), SYSP, 150.0, t,
                        UllageClosure.VENTED)
        m = r0.mass.m_insulation + r0.Q_leak * mu_act if mode == "active" else r0.mass.m_penalty
        best = min(best, m)
    return best


def test_crossover_matches_linearity_result():
    """Brute-force optimisation over insulation reproduces t* = h_fg * mu_active
    in the constant-kg/W analytic limit (PHASE2.md D1)."""
    t_star = L5.t_crossover_vented(SAT.h_fg, _mu_active_const())
    assert _best(0.98 * t_star, "passive") < _best(0.98 * t_star, "active")
    assert _best(1.02 * t_star, "passive") > _best(1.02 * t_star, "active")


def test_lift_partial_limits():
    """PARTIAL 'just-enough' lift (PHASE2.md D2): the full leak when vented,
    zero within the hold time, and the hinge value in between."""
    Q, E = 12.0, 2.0e7
    assert L5.lift_partial(Q, 0.0, 3.0e6) == Q               # vented -> ZBO
    t_hold = E / Q
    assert L5.lift_partial(Q, E, 0.5 * t_hold) == 0.0        # within hold -> PASSIVE
    t = 2.0 * t_hold
    assert math.isclose(L5.lift_partial(Q, E, t), Q - E / t)  # hinge value
    assert 0.0 < L5.lift_partial(Q, E, t) < Q


def _trade_case():
    """Hand-built TradeCase (property-free), close to the report baseline."""
    from cryosand.trade import TradeCase
    return TradeCase(h_fg=4.46e5, T_cold=20.3, T_hot=259.0, A=88.0, G_strut=5e-3,
                     t_blanket=0.025 / 3, k_eff=3e-5, rho_A_blanket=0.2, R_wall=2e-6,
                     eta_carnot=0.075, T_reject=300.0, s_pow=0.025, s_rad=5.0, q_rad=410.0)


def test_partial_equals_zbo_when_vented():
    """VENTED (E_store = 0): PARTIAL lifts the whole leak, so it equals ZBO."""
    from cryosand.trade import design_mass
    from cryosand.core.types import Design
    c = _trade_case()
    for n in (1, 6, 40):
        mp = design_mass(c, n, 3e6, UllageClosure.VENTED, Design.PARTIAL, 0.0)
        mz = design_mass(c, n, 3e6, UllageClosure.VENTED, Design.ZBO, 0.0)
        assert math.isclose(mp, mz, rel_tol=1e-12)


def test_partial_equals_passive_within_hold():
    """Within the hold time (t <= E_store/Q_leak): PARTIAL lifts nothing, equals PASSIVE."""
    from cryosand.trade import Q_leak, design_mass
    from cryosand.core.types import Design
    c = _trade_case()
    n, E = 6, 2.0e8
    t = 0.5 * E / Q_leak(c, n)                       # inside the hold time
    assert L5.lift_partial(Q_leak(c, n), E, t) == 0.0
    mp = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PARTIAL, E)
    mpass = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE, E)
    assert math.isclose(mp, mpass, rel_tol=1e-12)


def test_partial_never_heavier_than_zbo():
    """PARTIAL is never heavier than ZBO, for any duration or stored energy."""
    from cryosand.trade import design_mass
    from cryosand.core.types import Design
    c = _trade_case()
    n = 6
    for t in (1e5, 1e6, 1e7, 1e8):
        for E in (0.0, 1e7, 1e8, 1e9):
            mp = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PARTIAL, E)
            mz = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.ZBO, E)
            assert mp <= mz * (1.0 + 1e-12)


def test_closed_optimum_is_zero_or_hinge():
    """Brute-force the cooler lift in [0, Q_leak] with the Strobridge mass: the
    lightest design sits at an end point -- no lift (PASSIVE) or the just-enough
    hinge x_k (PARTIAL) -- never strictly interior (PHASE2.md D2)."""
    from cryosand.trade import Q_leak
    c = _trade_case()
    n = 6
    Q = Q_leak(c, n)
    m_ins = n * c.rho_A_blanket * c.A
    step = Q / 10000.0
    for t, E in ((3e6, 5e7), (1e7, 5e7), (3e7, 5e7)):
        masses = [L5.mass_at_lift(m_ins, Q, i * step, E, t, c.h_fg, c.T_cold, c.T_reject,
                                  c.eta_carnot, c.s_pow, c.s_rad, c.q_rad).m_penalty
                  for i in range(10001)]
        x_min = min(range(10001), key=lambda i: masses[i]) * step
        x_k = L5.lift_partial(Q, E, t)
        assert x_min <= step or abs(x_min - x_k) <= step


def test_closed_crossover_linear_limit():
    """Constant-kg/W limit at fixed insulation (PHASE2.md D2): the fair closed
    crossover is max(t*_vented, t_hold); the report-1 one is t*_vented + t_hold.
    Verified by bisecting the constant-model masses (no Strobridge)."""
    from cryosand.trade import Q_leak
    from cryosand.core.types import Design
    c = _trade_case()
    n, s_cool = 6, 5.0
    Q = Q_leak(c, n)
    phi = L4.specific_power(c.T_cold, c.T_reject, c.eta_carnot)
    mu_act = L5.mu_active(s_cool, phi, c.s_pow, c.s_rad, c.q_rad)
    t_vent = L5.t_crossover_vented(c.h_fg, mu_act)

    def excess(design, t, E):                       # mass above insulation [kg]
        x = Q if design is Design.ZBO else L5.lift_partial(Q, E, t)
        return x * mu_act + max((Q - x) * t - E, 0.0) / c.h_fg

    def crossover(active, E):
        lo, hi = 1.0, 1e12
        for _ in range(300):
            tm = math.sqrt(lo * hi)
            passive = max(Q * tm - E, 0.0) / c.h_fg
            if passive - min(excess(d, tm, E) for d in active) > 0.0:
                hi = tm
            else:
                lo = tm
        return math.sqrt(lo * hi)

    for E in (2.0e7, 5.0e8):                         # t_hold below, then above t_vent
        t_hold = E / Q
        assert math.isclose(crossover((Design.PARTIAL, Design.ZBO), E),
                            max(t_vent, t_hold), rel_tol=1e-6)
        assert math.isclose(crossover((Design.ZBO,), E), t_vent + t_hold, rel_tol=1e-6)


def test_crossover_sign_changes_once():
    """best_passive - best_active changes sign at most once across a log grid of
    durations: the closed-tank crossover is unique."""
    from cryosand.trade import best_design
    from cryosand.core.types import Design
    c = _trade_case()
    E = 2.0e8
    signs = []
    for i in range(200):
        t = 10.0 ** (4.0 + 6.0 * i / 199.0)          # 1e4 .. 1e10 s
        passive = best_design(c, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE, E)[0]
        active = min(best_design(c, t, UllageClosure.HOMOGENEOUS, d, E)[0]
                     for d in (Design.PARTIAL, Design.ZBO))
        d = passive - active
        if abs(d) > 1.0:
            signs.append(d > 0.0)
    changes = sum(1 for a, b in zip(signs, signs[1:]) if a != b)
    assert changes <= 1


def test_storage_margin_limits():
    """Storage margin (PHASE2.md WP4): margin 0 keeps all stored energy (= WP2);
    margin -> 1 leaves none, so a closed tank reduces to the vented result."""
    from cryosand.trade import design_mass
    from cryosand.core.types import Design
    c = _trade_case()
    n, E, t = 6, 2.0e8, 3.0e6
    assert L5.usable_energy(E, 0.0) == E
    full = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE, E)
    margin0 = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE,
                          L5.usable_energy(E, 0.0))
    assert math.isclose(full, margin0, rel_tol=1e-12)
    vented = design_mass(c, n, t, UllageClosure.VENTED, Design.PASSIVE, 0.0)
    nearly = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE,
                         L5.usable_energy(E, 1.0 - 1e-9))
    assert math.isclose(nearly, vented, rel_tol=1e-6)
    try:
        L5.usable_energy(E, 1.0)
        assert False, "margin = 1 must raise"
    except ValueError:
        pass


def test_vent_hfg_reduces_to_vented():
    """P_vent = P_storage (so h_fg_vent = h_fg) and E_store = 0: a closed design
    equals the vented one (PHASE2.md WP4)."""
    import dataclasses
    from cryosand.trade import design_mass
    from cryosand.core.types import Design
    base = _trade_case()
    c = dataclasses.replace(base, h_fg_vent=base.h_fg)
    n, t = 6, 3.0e6
    for design in (Design.PASSIVE, Design.PARTIAL, Design.ZBO):
        closed = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, design, 0.0)
        vented = design_mass(c, n, t, UllageClosure.VENTED, design, 0.0)
        assert math.isclose(closed, vented, rel_tol=1e-12)


def test_closed_boiloff_uses_vent_hfg():
    """A closed tank that vents boils propellant at the vent pressure, so its
    post-vent boil-off uses h_fg(P_vent), not the storage h_fg (PHASE2.md WP4)."""
    import dataclasses
    from cryosand.trade import Q_leak, design_mass
    from cryosand.core.types import Design
    base = _trade_case()
    c = dataclasses.replace(base, h_fg_vent=0.8 * base.h_fg)
    n, t, E = 6, 1.0e7, 1.0e7
    Q = Q_leak(c, n)
    expected = n * c.rho_A_blanket * c.A + max(Q * t - E, 0.0) / (0.8 * base.h_fg)
    got = design_mass(c, n, t, UllageClosure.HOMOGENEOUS, Design.PASSIVE, E)
    assert math.isclose(got, expected, rel_tol=1e-12)


def test_wall_gauge_matches_hand_calc():
    """Thin-wall gauge (PHASE2.md WP4): cylinder t = SF P r / sigma, heads half."""
    P, r, sigma, SF = 3.0e5, 2.0, 1.7e8, 2.0
    t_cyl, t_head = L2.pressure_wall_gauge(P, r, sigma, SF, 0.0)
    assert math.isclose(t_cyl, SF * P * r / sigma, rel_tol=1e-12)
    assert math.isclose(t_head, 0.5 * SF * P * r / sigma, rel_tol=1e-12)
    # minimum gauge floors both
    t_cyl2, t_head2 = L2.pressure_wall_gauge(P, r, sigma, SF, 1.0)
    assert t_cyl2 == 1.0 and t_head2 == 1.0


def test_wall_penalty_zero_below_base():
    """No penalty unless the design pressure exceeds P_base (PHASE2.md WP4)."""
    args = (2.0, 3.0, 1.7e8, 2.0, 0.001, 2800.0)   # r, L, sigma, SF, min_gauge, rho
    assert L2.wall_pressure_penalty(2.0e5, 3.0e5, *args) == 0.0     # below base
    assert L2.wall_pressure_penalty(3.0e5, 3.0e5, *args) == 0.0     # equal to base
    assert L2.wall_pressure_penalty(4.0e5, 2.0e5, *args) > 0.0      # above base


def test_strut_scaling():
    """Strut conductance scales as (r/r_ref)^k; r = r_ref gives G_ref, and
    exponent 0 is constant (PHASE2.md WP5)."""
    from cryosand.layers.l1_insulation import strut_conductance
    assert math.isclose(strut_conductance(5e-3, 2.0, 2.0, 1.5), 5e-3)      # r = r_ref
    assert math.isclose(strut_conductance(5e-3, 4.0, 2.0, 0.0), 5e-3)      # exponent 0
    assert math.isclose(strut_conductance(5e-3, 4.0, 2.0, 1.0), 1e-2)      # 2x radius, k=1


def test_foam_layer():
    """A foam layer in series with the blankets cuts the leak; zero thickness
    (R_foam = 0) reproduces the baseline (PHASE2.md WP5)."""
    import dataclasses
    from cryosand.trade import Q_leak
    c = _trade_case()
    base = Q_leak(c, 7)
    assert Q_leak(dataclasses.replace(c, R_foam=0.0), 7) == base
    assert Q_leak(dataclasses.replace(c, R_foam=1.0), 7) < base


def test_two_zone_collapses_to_homogeneous():
    """surf_fraction = 1: the warm zone is the whole tank (property-free)."""
    args = (0.9, 70.0, 70.8, 1.3, -3.0e3, 4.5e5)   # fill, V, rho_l, rho_v, u_l, u_v
    V_, fill = args[1], args[0]
    hom = L3.two_phase_mixture(fill, V_, *args[2:])
    two = L3.two_zone_warm_state(fill, V_, 1.0, *args[2:])
    assert all(math.isclose(a, b, rel_tol=1e-12) for a, b in zip(hom, two))


def test_two_zone_warm_zone_shrinks_with_layer():
    small = L3.two_zone_warm_state(0.9, 70.0, 1e-3, 70.8, 1.3, -3.0e3, 4.5e5)
    big = L3.two_zone_warm_state(0.9, 70.0, 0.5, 70.8, 1.3, -3.0e3, 4.5e5)
    assert small[0] < big[0]


def test_trade_leak_matches_layer_physics():
    """trade.Q_leak re-states L1 for speed; it must agree with L1.heat_leak."""
    from cryosand.trade import Q_leak, TradeCase
    A, Th, Tc, n, R_w = GEOM.surface_area, 259.0, 20.3, 7, 2e-6
    c = TradeCase(h_fg=4.46e5, T_cold=Tc, T_hot=Th, A=A, G_strut=5e-3, t_blanket=0.025,
                  k_eff=3e-5, rho_A_blanket=0.6, R_wall=R_w, eta_carnot=0.075,
                  T_reject=300.0, s_pow=0.025, s_rad=5.0, q_rad=400.0)
    ref = L1.heat_leak(_stack(n), A, Th, Tc, R_w).Q_total
    assert math.isclose(Q_leak(c, n), ref, rel_tol=1e-12)


# ------------------------------------------------------ register / trade ---
def test_register_loads_report_baseline():
    """The register reproduces the report's baseline inputs (property-free)."""
    from cryosand import scenario as S
    p = S.load_params()
    assert math.isclose(p.unit_thickness, 0.025 / 3, rel_tol=1e-12)
    assert math.isclose(p.unit_areal_density, 0.2, rel_tol=1e-12)
    assert isinstance(p.P_vent, float) and p.P_vent == 3.0e5
    assert math.isclose(S.environment(p, "leo")["T_s"], 259.0, abs_tol=0.05)
    assert S.tank(p).length == 1.5 * p.radius


def test_mass_breakdowns_sum_to_totals():
    from cryosand.trade import (TradeCase, passive_breakdown, passive_mass, zbo_breakdown,
                                zbo_mass)
    c = TradeCase(h_fg=4.46e5, T_cold=20.3, T_hot=259.0, A=88.0, G_strut=5e-3,
                  t_blanket=0.025 / 3, k_eff=3e-5, rho_A_blanket=0.2, R_wall=2e-6,
                  eta_carnot=0.075, T_reject=300.0, s_pow=0.025, s_rad=5.0, q_rad=410.0)
    for n in (1, 6, 40):
        assert math.isclose(sum(zbo_breakdown(c, n).values()), zbo_mass(c, n), rel_tol=1e-12)
        for cl, E in ((UllageClosure.VENTED, 0.0), (UllageClosure.HOMOGENEOUS, 1e8)):
            assert math.isclose(sum(passive_breakdown(c, n, 3e6, cl, E).values()),
                                passive_mass(c, n, 3e6, cl, E), rel_tol=1e-12)
