"""WP1 (PHASE3.md D1): the conduction anchor is solved for EACH design, at that
design's own leak (passive) or grown for the mission duration (partial), capped
at the homogeneous bound. These tests are written before the wiring (PHASE3 s.0).

The passive anchor is the same calculation as before (model.conduction_anchor_fraction);
what changes is that the trade now asks for E_store per design/leak instead of
reusing one scalar built from the passive optimum's leak.
"""
import math

import pytest

pytest.importorskip("CoolProp")

from cryosand import scenario as S, trade as T  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.layers import l5_closure as L5  # noqa: E402
from cryosand.model import (ClosedTankSpec, anchor_provider,  # noqa: E402
                            conduction_anchor_fraction,
                            conduction_layer_fraction_at_time, stored_energy)

P0 = 101325.0
PV = 3.0e5
SURF = UllageClosure.SURFACE
HOM = UllageClosure.HOMOGENEOUS


def _baseline(fluid, days):
    """Baseline case (LEO, r=2 m, 90% fill) and its vented passive optimum leak."""
    p = S.load_params()
    g = S.tank(p)
    c = S.trade_case(p, fluid, S.environment(p, "leo")["T_s"])
    t = days * 86400.0
    _, n_pas = T.best_passive(c, t, UllageClosure.VENTED, 0.0)
    return p, g, c, t, T.Q_leak(c, n_pas), n_pas


BASELINES = [("Hydrogen", 57.27, 0.0997, 2.636e7),
             ("Oxygen", 30.0, 0.3617, 5.435e8),
             ("Methane", 30.0, 0.4417, 6.409e8)]


@pytest.mark.parametrize("fluid,days,f_ref,E_ref", BASELINES)
def test_anchor_regression(fluid, days, f_ref, E_ref):
    """With the passive optimum's own leak, the per-design provider reproduces
    the Report 2 f and E_store (it is the same calculation, PHASE3.md s.4)."""
    _, g, c, t, Q, _ = _baseline(fluid, days)
    f = conduction_anchor_fraction(fluid, g, P0, PV, Q)
    E = stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f))
    prov = anchor_provider(fluid, g, P0, PV)
    # the new per-design path at the passive leak == the old direct calculation
    assert prov(Q, t, Design.PASSIVE) == pytest.approx(E, rel=1e-6)
    # and it matches the recorded Report 2 numbers
    assert f == pytest.approx(f_ref, abs=5e-4)
    assert E == pytest.approx(E_ref, rel=1e-3)


@pytest.mark.parametrize("fluid,days", [(f, d) for f, d, _, _ in BASELINES])
def test_anchor_self_consistent(fluid, days):
    """For any design's leak, the solved layer is exactly the conduction layer
    grown for that design's own hold time: E_store(f(t_hold)) = Q_leak * t_hold."""
    _, g, c, t, Q_pas, n_pas = _baseline(fluid, days)
    for n in (n_pas, n_pas + 4, n_pas + 10):      # smaller leaks: always well-posed
        Q = T.Q_leak(c, n)
        f = conduction_anchor_fraction(fluid, g, P0, PV, Q)
        E = stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f))
        t_hold = E / Q
        assert conduction_layer_fraction_at_time(fluid, g, P0, t_hold) == pytest.approx(f, rel=1e-6)
        assert E == pytest.approx(Q * t_hold, rel=1e-6)


@pytest.mark.parametrize("fluid,days", [(f, d) for f, d, _, _ in BASELINES])
def test_anchor_monotone_in_leak(fluid, days):
    """A larger leak reaches P_vent sooner with a thinner layer: smaller f and
    smaller E_store."""
    _, g, c, t, Q_pas, n_pas = _baseline(fluid, days)
    Q_big = T.Q_leak(c, n_pas)          # passive optimum
    Q_small = T.Q_leak(c, n_pas + 6)    # more insulation -> smaller leak
    assert Q_small < Q_big
    f_big = conduction_anchor_fraction(fluid, g, P0, PV, Q_big)
    f_small = conduction_anchor_fraction(fluid, g, P0, PV, Q_small)
    E_big = stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f_big))
    E_small = stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f_small))
    assert f_big < f_small
    assert E_big < E_small


@pytest.mark.parametrize("fluid,days", [(f, d) for f, d, _, _ in BASELINES])
def test_anchor_partial_at_mission_end(fluid, days):
    """The partial design grows its layer for the mission duration and sizes a
    just-enough lift x >= 0 so (Q_leak - x) * t = E_store(f(t)) at mission end."""
    _, g, c, t, Q, n_pas = _baseline(fluid, days)
    f_pas = conduction_anchor_fraction(fluid, g, P0, PV, Q)
    t_hold = stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f_pas)) / Q
    tm = 2.0 * t_hold                       # beyond the hold time -> a lift is needed
    prov = anchor_provider(fluid, g, P0, PV)
    E = prov(Q, tm, Design.PARTIAL)
    x = L5.lift_partial(Q, E, tm)
    assert x > 0.0
    assert (Q - x) * tm == pytest.approx(E, rel=1e-6)
    # that E is exactly the surface energy of the layer grown for the mission
    f_tm = conduction_layer_fraction_at_time(fluid, g, P0, tm)
    assert E == pytest.approx(stored_energy(SURF, fluid, g, P0, ClosedTankSpec(PV, f_tm)), rel=1e-12)


@pytest.mark.parametrize("fluid,days", [(f, d) for f, d, _, _ in BASELINES])
def test_anchor_caps_at_homogeneous(fluid, days):
    """When the conduction layer would exceed the liquid, f = 1 and E_store
    equals the homogeneous bound exactly (two-zone collapse)."""
    _, g, c, t, Q, _ = _baseline(fluid, days)
    huge = 1.0e12                            # grow the layer for ~30,000 years
    assert conduction_layer_fraction_at_time(fluid, g, P0, huge) == 1.0
    prov = anchor_provider(fluid, g, P0, PV)
    E_hom = stored_energy(HOM, fluid, g, P0, ClosedTankSpec(PV))
    assert prov(Q, huge, Design.PARTIAL) == pytest.approx(E_hom, rel=1e-12)


def test_homogeneous_untouched():
    """The homogeneous closure takes no anchor: its E_store and crossovers are
    unchanged (float E_store path, bit-identical to Report 2)."""
    p = S.load_params()
    g = S.tank(p)
    c = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    E_hom = stored_energy(HOM, "Hydrogen", g, P0, ClosedTankSpec(PV))
    assert E_hom == pytest.approx(2.108e8, rel=1e-3)
    rep1 = T.t_crossover(c, HOM, E_hom, (Design.ZBO,)) / 86400.0
    assert rep1 == pytest.approx(376.8, abs=0.5)
