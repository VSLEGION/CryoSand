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


# ------------------------------------------- crossover band status (D2) ---
def _band_grid(lo_days, hi_days, n):
    """Geometric duration grid [s], property-free (no numpy)."""
    r = (hi_days / lo_days) ** (1.0 / (n - 1))
    return [lo_days * 86400.0 * r ** i for i in range(n)]


def test_band_single_analytic():
    """One insulation option -> a single clean crossover at the closed-form vented
    t* (PHASE3.md WP2). first_s == last_s, and no floor is returned."""
    import dataclasses
    from cryosand.trade import crossover_band, t_crossover, zbo_mass, Q_leak, BAND_SINGLE
    from cryosand.core.types import Design
    c = dataclasses.replace(_trade_case(), n_max=1)
    b = crossover_band(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, _band_grid(1, 20000, 2000))
    assert b.status == BAND_SINGLE and b.switches == 1
    assert b.first_s == b.last_s
    t_cf = (zbo_mass(c, 1) - c.rho_A_blanket * c.A) * c.h_fg / Q_leak(c, 1)
    assert math.isclose(b.first_s, t_cf, rel_tol=1e-3)
    assert math.isclose(b.first_s, t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,)),
                        rel_tol=1e-3)


def test_band_active_from_start():
    """Ruinous boil-off (tiny h_fg): a cooler is lighter from the shortest duration
    -> active_from_start, no floor edge."""
    import dataclasses
    from cryosand.trade import crossover_band, BAND_ACTIVE_FROM_START
    from cryosand.core.types import Design
    c = dataclasses.replace(_trade_case(), n_max=1, h_fg=1.0e3)
    b = crossover_band(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, _band_grid(1, 5000, 400))
    assert b.status == BAND_ACTIVE_FROM_START
    assert b.first_s is None and b.last_s is None


def test_band_passive_throughout():
    """A cooler that never pays (absurd power mass): vented passive wins at every
    duration -> passive_throughout (the vented label)."""
    import dataclasses
    from cryosand.trade import crossover_band, BAND_PASSIVE_THROUGHOUT
    from cryosand.core.types import Design
    c = dataclasses.replace(_trade_case(), n_max=1, s_pow=1.0e6)
    b = crossover_band(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, _band_grid(1, 5000, 400))
    assert b.status == BAND_PASSIVE_THROUGHOUT
    assert b.first_s is None and b.max_active_lead_kg == 0.0


def test_band_closed_never_pays():
    """Closed tank with a cooler that never pays: no cooled design is ever lighter
    -> closed_never_pays (the closed-closure label, distinct from vented)."""
    import dataclasses
    from cryosand.trade import crossover_band, BAND_CLOSED_NEVER_PAYS
    from cryosand.core.types import Design
    c = dataclasses.replace(_trade_case(), n_max=1, s_pow=1.0e6)
    b = crossover_band(c, UllageClosure.HOMOGENEOUS, (Design.PARTIAL, Design.ZBO),
                       1.0e8, _band_grid(1, 5000, 400))
    assert b.status == BAND_CLOSED_NEVER_PAYS
    assert b.first_s is None


def test_optimizer_at_edge_reflects_the_band_edge_only():
    """optimizer_at_edge must describe the optimum AT the reported crossover, not at
    every scanned duration (PHASE3.md review item 3). The full-range baseline crosses
    with an interior optimum -> False, even though short missions optimise to n_min;
    pinning n_max = 1 forces the optimum to the grid edge -> True."""
    import dataclasses
    from cryosand.trade import crossover_band
    from cryosand.core.types import Design
    grid = _band_grid(1, 20000, 1500)
    b_full = crossover_band(_trade_case(), UllageClosure.VENTED, (Design.ZBO,), 0.0, grid)
    assert b_full.status != "active_from_start" and b_full.optimizer_at_edge is False
    b_pinned = crossover_band(dataclasses.replace(_trade_case(), n_max=1),
                              UllageClosure.VENTED, (Design.ZBO,), 0.0, grid)
    assert b_pinned.optimizer_at_edge is True


# ------------------------------------------------- WP3 model options (D4) ---
def test_radiator_net_flux_default_is_gross():
    """q_env_rad = 0 (default) recovers the gross radiator flux ~413.4 W/m^2."""
    assert L4.radiator_net_flux(0.9, 300.0, 4.0, 0.0) == L4.radiator_flux(0.9, 300.0, 4.0)
    assert math.isclose(L4.radiator_net_flux(0.9, 300.0, 4.0), 413.4, abs_tol=0.5)


def test_radiator_net_flux_raises_when_overwhelmed():
    """q_net <= 0 (environment as warm as the radiator) is a clear error, not a
    negative area."""
    import pytest
    with pytest.raises(ValueError):
        L4.radiator_net_flux(0.9, 300.0, 4.0, 1.0e4)


def test_carnot_fraction_constant_without_table():
    """No table -> the constant eta_carnot (Report 2 baseline)."""
    assert L4.carnot_fraction(5.0, 0.075, ()) == 0.075
    assert L4.carnot_fraction(1.0e9, 0.2) == 0.2


def test_carnot_fraction_interpolates_and_clamps():
    """A supplied table is log-Q interpolated and clamped at the ends."""
    pts = ((1.0, 0.05), (10.0, 0.10), (100.0, 0.20))
    assert L4.carnot_fraction(0.5, 0.0, pts) == 0.05          # clamp low
    assert L4.carnot_fraction(1000.0, 0.0, pts) == 0.20       # clamp high
    assert L4.carnot_fraction(10.0, 0.0, pts) == 0.10         # exact node
    assert math.isclose(L4.carnot_fraction(math.sqrt(10.0), 0.0, pts), 0.075, rel_tol=1e-9)


def test_cooler_mass_floor():
    """The floor sets a minimum cooler mass but only when a cooler exists, and never
    lowers the Strobridge mass."""
    strob = L4.cooler_mass_strobridge(1.0, 100.0, 300.0)
    assert L4.cooler_mass(1.0, 100.0, 300.0, 0.0) == strob        # default: Strobridge
    assert L4.cooler_mass(1.0, 100.0, 300.0, 1.0e3) == 1.0e3      # floor dominates
    assert L4.cooler_mass(0.0, 100.0, 300.0, 1.0e3) == 0.0        # no cooler -> no floor mass
    big = L4.cooler_mass(1.0e6, 100.0, 300.0)
    assert L4.cooler_mass(1.0e6, 100.0, 300.0, 5.0) == big        # floor below Strobridge: no effect


# ------------------------------------------- WP4 sensitivity engine (D) ---
def _sens_knobs():
    """A pair of hand-built swept knobs (property-free): the active fluid's Carnot
    fraction and the controller factor, mapped straight onto TradeCase fields."""
    from cryosand import sensitivity as SENS
    import dataclasses
    eta = SENS.Knob("cryocooler.eta_carnot.Hydrogen", 0.05, 0.10, 0.075,
                    lambda c, v: dataclasses.replace(c, eta_carnot=v))
    ctrl = SENS.Knob("cryocooler.controller_factor", 0.0, 1.4, 0.0,
                     lambda c, v: dataclasses.replace(c, controller_factor=v))
    return eta, ctrl


def test_build_knobs_skips_unranged_and_wires_foam():
    """build_knobs takes only ranged entries and turns a foam thickness into the
    series resistance R_foam (t / (k A))."""
    from cryosand import sensitivity as SENS
    from cryosand.register import Entry
    c = _trade_case()
    foam_k = 3.0e-4
    entries = {
        "cryocooler.eta_carnot.Hydrogen": Entry("cryocooler.eta_carnot.Hydrogen",
                                                 0.075, 0.05, 0.10, "", "", "provisional", ""),
        "cryocooler.T_reject": Entry("cryocooler.T_reject", 300.0, 300.0, 300.0,
                                     "K", "", "provisional", ""),          # no range -> skipped
        "foam.thickness": Entry("foam.thickness", 0.0, 0.0, 0.05, "m", "", "provisional", ""),
    }
    knobs = {k.name: k for k in SENS.build_knobs(entries, c, "Hydrogen", foam_k)}
    assert "cryocooler.eta_carnot.Hydrogen" in knobs
    assert "cryocooler.T_reject" not in knobs                              # low == high
    foam = knobs["foam.thickness"]
    assert foam.apply(c, 0.0).R_foam == 0.0                                # no foam -> no resistance
    assert math.isclose(foam.apply(c, 0.05).R_foam, 0.05 / (foam_k * c.A), rel_tol=1e-12)


def test_sensitivity_direction_eta_and_controller():
    """A cheaper cooler (higher Carnot fraction) brings the crossover earlier; a
    heavier cooler (higher controller factor) pushes it later. Vented, so the
    crossover is a single clean number."""
    from cryosand.trade import t_crossover
    from cryosand.core.types import Design
    eta, ctrl = _sens_knobs()
    c = _trade_case()
    base = t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,))
    assert math.isfinite(base)
    t_eta_hi = t_crossover(eta.apply(c, eta.high), UllageClosure.VENTED, 0.0, (Design.ZBO,))
    t_ctrl_hi = t_crossover(ctrl.apply(c, ctrl.high), UllageClosure.VENTED, 0.0, (Design.ZBO,))
    assert t_eta_hi < base                       # cheaper cooler -> earlier crossover
    assert t_ctrl_hi > base                       # heavier cooler -> later crossover


def test_monte_carlo_is_seeded_and_ordered():
    """Same seed -> identical summary; percentiles are ordered and inside the
    extremes; a different seed moves it."""
    from cryosand import sensitivity as SENS
    from cryosand.core.types import Design
    c, knobs = _trade_case(), list(_sens_knobs())
    grid = _band_grid(1, 20000, 200)
    a = SENS.monte_carlo(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, knobs, n=200, seed=0)
    b = SENS.monte_carlo(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, knobs, n=200, seed=0)
    assert a == b
    assert a["n_finite"] > 0
    assert a["min"] <= a["p05"] <= a["p50"] <= a["p95"] <= a["max"]
    d = SENS.monte_carlo(c, UllageClosure.VENTED, (Design.ZBO,), 0.0, knobs, n=200, seed=1)
    assert d["p50"] != a["p50"] or d["n_finite"] != a["n_finite"]


def test_sensitivity_one_at_a_time_brackets_the_base():
    """For a monotone knob (controller factor) the base crossover lies between the
    low-end and high-end single crossovers."""
    from cryosand import sensitivity as SENS
    from cryosand.trade import t_crossover
    from cryosand.core.types import Design
    _, ctrl = _sens_knobs()
    c = _trade_case()
    base = t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,))
    lo = t_crossover(ctrl.apply(c, ctrl.low), UllageClosure.VENTED, 0.0, (Design.ZBO,))
    hi = t_crossover(ctrl.apply(c, ctrl.high), UllageClosure.VENTED, 0.0, (Design.ZBO,))
    assert lo <= base <= hi


# ------------------------------------------------- WP5 validation (bounds) ---
def test_classify_regions():
    """classify labels each point against the slow (homogeneous) and fast
    (thinnest two-zone) bounds; points on a bound count as inside."""
    from cryosand import validation as V
    slow = [1.0, 1.0, 1.0]
    fast = [2.0, 2.0, 2.0]
    labels = V.classify([0.5, 1.5, 2.5], slow, fast)
    assert labels == [V.BELOW_SLOW, V.INSIDE, V.ABOVE_FAST]
    assert V.classify([1.0, 2.0], [1.0, 2.0], [1.0, 2.0]) == [V.INSIDE, V.INSIDE]
    assert V.on_slow_bound([1.0, 2.0], [1.0, 2.0])


def _flux_dataset(temps, fluxes, cold=20.0, thick=0.0254):
    from cryosand import validation as V
    return V.Dataset(name="synthetic_flux", kind="flux", fluid="Hydrogen",
                     citation="test fixture",
                     meta=dict(cold_boundary_K=cold, blanket_thickness_m=thick),
                     points=dict(T_warm_K=list(temps), flux_W_m2=list(fluxes)))


def test_mli_flux_gap_constant_keff_matches_linear_data():
    """When the measured flux rises exactly in proportion to ΔT, a constant k_eff
    reproduces it: zero gap and trend_miss == 1."""
    from cryosand import validation as V
    cold, thick, k = 20.0, 0.0254, 3.0e-5
    temps = [164.0, 305.0]
    fluxes = [k * (T - cold) / thick for T in temps]      # constant-k_eff data
    g = V.mli_flux_gap(_flux_dataset(temps, fluxes, cold, thick))
    assert all(abs(r["gap_frac"]) < 1e-12 for r in g["points"])
    assert math.isclose(g["trend_miss"], 1.0, rel_tol=1e-12)


def test_mli_flux_gap_flags_temperature_trend():
    """When the measured flux rises faster than ΔT (k_eff grows with temperature),
    the warm-boundary gap is positive and trend_miss > 1."""
    from cryosand import validation as V
    cold, thick = 20.0, 0.0254
    temps = [164.0, 305.0]
    dT = [(T - cold) for T in temps]
    fluxes = [0.085, 0.085 * (dT[1] / dT[0]) * 1.3]       # 30% faster than linear at the warm end
    g = V.mli_flux_gap(_flux_dataset(temps, fluxes, cold, thick))
    assert abs(g["points"][0]["gap_frac"]) < 1e-12        # calibration point: exact by construction
    assert g["points"][-1]["gap_frac"] > 0.0
    assert g["trend_miss"] > 1.0
