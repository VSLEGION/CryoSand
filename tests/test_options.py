"""WP3 (PHASE3.md D3, D4): the new model options are off by default (they reproduce
the Report 2 baseline) and only turn on through an explicit argument or register
switch. CoolProp-backed; property-free unit tests live in tests/test_limits.py."""
import dataclasses

import pytest

pytest.importorskip("CoolProp")

from cryosand import scenario as S, trade as T  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402

DAY = 86400.0
HOM = UllageClosure.HOMOGENEOUS


def test_vent_at_pbase_zero_wall_penalty():
    """D3: a closed tank vented at P_base pays no wall penalty, so the penalised and
    un-penalised trade cases are identical."""
    p = S.load_params()
    Ts = S.environment(p, "leo")["T_s"]
    c_pen = S.trade_case(p, "Hydrogen", Ts, p_vent=p.P_base, wall_penalty=True)
    c_no = S.trade_case(p, "Hydrogen", Ts, p_vent=p.P_base, wall_penalty=False)
    assert c_pen.wall_penalty == 0.0
    assert c_pen == c_no


def test_radiator_env_flux_zero_by_default():
    """D4: the radiator environmental load is off by default (alpha and the view
    factors are 0), so the net radiator flux is the gross 413.4 W/m^2 baseline."""
    p = S.load_params()
    assert S.radiator_environment_flux(p, "leo") == 0.0
    assert S.radiator_environment_flux(p, "mars") == 0.0
    c = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    assert pytest.approx(413.4, abs=0.5) == c.q_rad


def test_radiator_env_flux_turns_on_with_register():
    """Giving the radiator a solar absorptance and a sun view factor (a register
    switch) makes it absorb environmental flux, cutting the net rejection."""
    p = S.load_params()
    p2 = dataclasses.replace(p, rad_alpha=0.3, rad_F_sun=0.25)
    q_env = S.radiator_environment_flux(p2, "leo")
    assert q_env > 0.0
    Ts = S.environment(p, "leo")["T_s"]
    c0 = S.trade_case(p, "Hydrogen", Ts)
    c1 = S.trade_case(p2, "Hydrogen", Ts, q_rad_env=q_env)
    assert c1.q_rad < c0.q_rad


def test_eta_points_default_matches_constant():
    """D4: no eta table -> the constant Carnot fraction; a table changes the ZBO mass."""
    p = S.load_params()
    c0 = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    assert c0.eta_points == ()
    cP = dataclasses.replace(c0, eta_points=((1.0, 0.03), (100.0, 0.15)))
    assert T.zbo_mass(cP, 6) != T.zbo_mass(c0, 6)


def test_cooler_floor_never_lowers_and_raises_partial():
    """WP3: the cooler floor never lowers any design's mass and strictly raises the
    small-lift LCH4 partial design (the Appendix A hand-check design). Default 0 is
    the baseline."""
    p = S.load_params()
    Ts = S.environment(p, "leo")["T_s"]
    c0 = S.trade_case(p, "Methane", Ts)
    assert c0.cooler_floor == 0.0
    cF = dataclasses.replace(c0, cooler_floor=20.0)
    t, E = 60.0 * DAY, 1.0e8                      # closed tank, small partial lift at n=1
    for n in (1, 3, 6):
        for d in (Design.PASSIVE, Design.PARTIAL, Design.ZBO):
            m0 = T.design_mass(c0, n, t, HOM, d, E)
            mF = T.design_mass(cF, n, t, HOM, d, E)
            assert mF >= m0 - 1e-9
    # the one-sub-blanket partial carries a tiny Strobridge cooler (< 20 kg), so the
    # floor strictly raises it
    assert (T.design_mass(cF, 1, t, HOM, Design.PARTIAL, E)
            > T.design_mass(c0, 1, t, HOM, Design.PARTIAL, E))
