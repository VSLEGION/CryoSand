"""Tests that need CoolProp. Skipped automatically where it is not installed.

test_bounds_ordered protects the entire research claim (PROJECT.md s.7).
"""
import math

import numpy as np
import pytest

pytest.importorskip("CoolProp")

from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import TankGeometry, UllageClosure  # noqa: E402
from cryosand.layers import l3_ullage as L3  # noqa: E402
from cryosand.model import (ClosedTankSpec, LiquidFullError, homogeneous_initial,  # noqa: E402
                            pressure_history, stored_energy, warm_zone_initial)

P0 = 101325.0
P_MAX = 3.0e5
FLUIDS = ["Hydrogen", "Oxygen", "Methane"]
FILLS = [0.1, 0.3, 0.6, 0.9]
FRACTIONS = [1e-4, 1e-3, 1e-2, 1e-1, 0.5, 0.9, 1.0]   # m_surf / m_liquid, ascending


def _geom(fill):
    return TankGeometry(2.0, 6.0, 0.002, "Al6061", fill)


def test_hfg_LH2_sane():
    # Reference (PROJECT.md s.9): ~446 kJ/kg at 1 atm
    assert 440e3 < props.h_fg("Hydrogen", P0) < 455e3


@pytest.mark.parametrize("fluid", FLUIDS)
@pytest.mark.parametrize("fill", FILLS)
def test_bounds_ordered(fluid, fill):
    """Surface bound stores no more energy than homogeneous (reaches P_max no
    later) at every m_surf, stores more as m_surf grows, and pressurises at
    least as fast."""
    g = _geom(fill)
    E_h = stored_energy(UllageClosure.HOMOGENEOUS, fluid, g, P0, ClosedTankSpec(P_MAX))
    E_s = [stored_energy(UllageClosure.SURFACE, fluid, g, P0, ClosedTankSpec(P_MAX, f))
           for f in FRACTIONS]
    for f, E in zip(FRACTIONS, E_s):
        assert E <= E_h * (1.0 + 1e-12), f"{fluid} fill={fill} f={f}: E_s/E_h={E / E_h:.6f}"
    assert all(a < b for a, b in zip(E_s, E_s[1:])), "E_surf must increase with m_surf"
    t = np.array([0.0, 3600.0])
    Q = 50.0
    Ph = pressure_history(UllageClosure.HOMOGENEOUS, fluid, g, P0, Q, t, ClosedTankSpec(P_MAX))
    for f in (1e-2, 0.5):
        Ps = pressure_history(UllageClosure.SURFACE, fluid, g, P0, Q, t, ClosedTankSpec(P_MAX, f))
        assert Ps[1] - Ps[0] >= Ph[1] - Ph[0]


@pytest.mark.parametrize("fluid", FLUIDS)
@pytest.mark.parametrize("fill", FILLS)
def test_bounds_collapse(fluid, fill):
    """m_surf -> m_liquid recovers the homogeneous bound exactly (two-zone form)."""
    g = _geom(fill)
    spec = ClosedTankSpec(P_MAX, 1.0)
    assert warm_zone_initial(UllageClosure.SURFACE, fluid, g, P0, spec) == \
        pytest.approx(homogeneous_initial(fluid, g, P0), rel=1e-12)
    E_h = stored_energy(UllageClosure.HOMOGENEOUS, fluid, g, P0, spec)
    E_s = stored_energy(UllageClosure.SURFACE, fluid, g, P0, spec)
    assert math.isclose(E_s, E_h, rel_tol=1e-10)


@pytest.mark.parametrize("fluid", FLUIDS)
def test_cp_form_violates_ordering_at_high_fill(fluid):
    """Regression record: the textbook c_p surface closure over-stores energy
    at 90 % fill, which is why the two-zone form replaced it (report s.5)."""
    g = _geom(0.9)
    m, _, _ = homogeneous_initial(fluid, g, P0)
    E_h = stored_energy(UllageClosure.HOMOGENEOUS, fluid, g, P0, ClosedTankSpec(P_MAX))
    E_cp = L3.stored_energy_surface(m, lambda T: props.cp_l_sat(fluid, T),
                                    props.T_sat(fluid, P0), props.T_sat(fluid, P_MAX))
    assert E_cp > E_h


@pytest.mark.parametrize("fluid", FLUIDS)
def test_liquid_full_guard(fluid):
    """95 % full: the liquid swells to fill the tank before 3 bar."""
    with pytest.raises(LiquidFullError):
        stored_energy(UllageClosure.HOMOGENEOUS, fluid, _geom(0.95), P0, ClosedTankSpec(P_MAX))


@pytest.mark.parametrize("closure,f", [(UllageClosure.HOMOGENEOUS, 1.0),
                                       (UllageClosure.SURFACE, 0.05)])
def test_energy_balance(closure, f):
    """Transient energy closes to better than 0.5 % (PROJECT.md s.7)."""
    g, spec = _geom(0.9), ClosedTankSpec(P_MAX, f)
    m, rho, u0 = warm_zone_initial(closure, "Hydrogen", g, P0, spec)
    Q, t = 40.0, 2 * 86400.0
    P_end = pressure_history(closure, "Hydrogen", g, P0, Q, np.array([t]), spec)[0]
    u_end = props.u_from_rho_P("Hydrogen", rho, P_end)
    assert abs(m * (u_end - u0) - Q * t) / (Q * t) < 5e-3


def test_boiloff_published():
    """L3 vented boil-off from the measured heat input vs the measured boil-off,
    within 10 % (PHASE3.md WP5, MHTB check b). Skips with a clear message until
    the owner supplies a `boiloff` dataset in data/validation/; un-skips
    automatically once one is present."""
    from cryosand import validation as V
    from cryosand.layers import l3_ullage as L3
    names = V.list_datasets("boiloff")
    if not names:
        pytest.skip("no MHTB boil-off dataset in data/validation/ (owner supplies; see its README)")
    for name in names:
        ds = V.load_dataset(name)
        Q = ds.heat_input_W(ds.geometry.surface_area)
        h_fg = props.h_fg(ds.fluid, float(ds.meta.get("P0_Pa", 101325.0)))
        mdot_model = L3.boiloff_rate_vented(Q, h_fg)
        meas = ds.measured_boiloff_kg_s
        assert abs(mdot_model - meas) / meas < 0.10, (
            f"{name}: model {mdot_model:.3e} vs measured {meas:.3e} kg/s "
            f"({(mdot_model - meas) / meas * 100:+.1f}%)")


def test_run_steady_matches_trade():
    """D1 (PHASE2.md): model.run_steady and trade.zbo_breakdown price the
    baseline ZBO design with ONE cooler-mass model. Cooler, power, radiator and
    total masses agree to 1e-9 relative -- the cooler term is the Strobridge
    correlation in both paths."""
    from cryosand import scenario as S, trade as T
    from cryosand.core import constants as C
    from cryosand.core.types import (Blanket, Cryocooler, Environment, InsulationStack,
                                     SystemMassParams)
    from cryosand.model import run_steady, saturated_state

    p = S.load_params()
    fluid = "Hydrogen"
    e = S.environment(p, "leo")
    c = S.trade_case(p, fluid, e["T_s"])            # baseline radius/fill
    m_zbo, n = T.best_zbo(c)
    bd = T.zbo_breakdown(c, n)

    geom = S.tank(p)
    sat = saturated_state(fluid, p.P_storage)
    stack = InsulationStack(
        tuple(Blanket(p.unit_thickness, p.k_eff, p.unit_areal_density) for _ in range(n)),
        p.G_strut)
    env = Environment(q_absorbed=e["q_abs"], T_sink=C.T_DEEP_SPACE, eps_surface=p.eps_out)
    # 5th field (s_cool_const) is the constant-kg/W analytic limit; run_steady
    # no longer uses it for the cooler mass, so its value is irrelevant here.
    cooler = Cryocooler(T.Q_leak(c, n), c.T_cold, c.T_reject, c.eta_carnot, 5.0)
    sysp = SystemMassParams(p.s_pow, p.s_rad, p.eps_rad, p.T_rad)
    r = run_steady(sat, geom, stack, env, cooler, sysp, p.k_wall, 1e7, UllageClosure.VENTED)

    assert math.isclose(r.mass.m_cooler, bd["m_cooler"], rel_tol=1e-9)
    assert math.isclose(r.mass.m_power, bd["m_power"], rel_tol=1e-9)
    assert math.isclose(r.mass.m_radiator, bd["m_radiator"], rel_tol=1e-9)
    assert math.isclose(r.mass.m_penalty, m_zbo, rel_tol=1e-9)


def test_vented_definitions_agree():
    """VENTED: the fair and report-1 crossover definitions coincide (baseline
    LH2 = 57.3 d). PHASE2.md D2."""
    from cryosand import scenario as S, trade as T
    from cryosand.core.types import Design
    p = S.load_params()
    c = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    fair = T.t_crossover(c, UllageClosure.VENTED, 0.0, (Design.PARTIAL, Design.ZBO)) / 86400.0
    rep1 = T.t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,)) / 86400.0
    assert math.isclose(fair, rep1, rel_tol=1e-9)
    assert math.isclose(fair, 57.3, abs_tol=0.1)


def test_controller_mass():
    """Cooler controller allowance (PHASE2.md WP5). Factor 0 leaves the ZBO mass
    unchanged; factor 1.4 at fixed insulation (n=7 passive, n=6 ZBO) reproduces
    the report-1 crossover of 91.2 d (App. A.5). Controller adds factor * m_cool."""
    import dataclasses
    from cryosand import scenario as S, trade as T
    p = S.load_params()
    c0 = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    assert math.isclose(T.zbo_mass(dataclasses.replace(c0, controller_factor=0.0), 6),
                        T.zbo_mass(c0, 6), rel_tol=1e-12)
    c = dataclasses.replace(c0, controller_factor=1.4)
    m_ins7 = 7 * c.rho_A_blanket * c.A
    t_star = (T.zbo_mass(c, 6) - m_ins7) * c.h_fg / T.Q_leak(c, 7) / 86400.0
    assert math.isclose(t_star, 91.2, abs_tol=1.0)


def test_run_case_reproduces_report_baseline():
    """scripts/run_case.py agrees with the report (LH2, LEO, r = 2 m)."""
    import importlib.util
    from pathlib import Path
    from cryosand import scenario as S
    path = Path(__file__).resolve().parents[1] / "scripts" / "run_case.py"
    spec = importlib.util.spec_from_file_location("run_case", path)
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    p = S.load_params()
    r = rc.run(p, "Hydrogen", "leo", 2.0, 0.9, 57.27, 3.0e5, 1.0)
    assert r["t_star_vented_days"] == pytest.approx(57.27, abs=0.05)
    assert r["t_star_hom_days"] == pytest.approx(376.8, abs=0.5)  # WP4 h_fg(P_vent); was 377.3
    assert r["t_star_surf_days"] == pytest.approx(r["t_star_hom_days"], rel=1e-9)  # collapse
