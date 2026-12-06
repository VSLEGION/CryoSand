"""WP2 (PHASE3.md D2): trade.crossover_band reports the closed-tank crossover as a
band with a status, never a floor value. CoolProp-backed baseline cases; the
property-free status coverage lives in tests/test_limits.py."""
import numpy as np
import pytest

pytest.importorskip("CoolProp")

from cryosand import scenario as S, trade as T  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402
from cryosand.model import ClosedTankSpec, stored_energy  # noqa: E402

P0 = 101325.0
PV = 3.0e5
DAY = 86400.0
ACTIVE = (Design.PARTIAL, Design.ZBO)


def _lh2():
    p = S.load_params()
    g = S.tank(p)
    c = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"])
    grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, 1500)
    return p, g, c, grid


def test_band_homogeneous_is_a_staircase():
    """The LH2 homogeneous closed trade is a genuine band: the lighter design
    alternates over a range of durations (the sub-blanket staircase)."""
    p, g, c, grid = _lh2()
    E = stored_energy(UllageClosure.HOMOGENEOUS, "Hydrogen", g, P0, ClosedTankSpec(PV))
    b = T.crossover_band(c, UllageClosure.HOMOGENEOUS, ACTIVE, E, grid)
    assert b.status == T.BAND_BAND
    assert b.switches > 1


def test_band_report2_fixture_layers_per_step_10():
    """At the default 10-layer sub-blanket (layers_per_step = 10), the homogeneous
    LH2 band reproduces the Report 2 edges (unchanged by WP1): 93.6-229.5 d at
    zero tolerance, 94.3-230.4 d ignoring < 1 kg, 11 switches."""
    p, g, c, grid = _lh2()
    E = stored_energy(UllageClosure.HOMOGENEOUS, "Hydrogen", g, P0, ClosedTankSpec(PV))
    b = T.crossover_band(c, UllageClosure.HOMOGENEOUS, ACTIVE, E, grid, tol_kg=1.0)
    assert b.status == T.BAND_BAND
    assert b.first_s / DAY == pytest.approx(93.6, abs=0.3)
    assert b.last_s / DAY == pytest.approx(229.5, abs=0.3)
    assert b.first_tol_s / DAY == pytest.approx(94.3, abs=0.3)
    assert b.last_tol_s / DAY == pytest.approx(230.4, abs=0.3)
    assert b.switches == 11


def test_band_wall_penalty_no_floor():
    """With the (provisional) wall pressure penalty the cooled design is already
    lighter at the shortest duration: status active_from_start and NO floor value
    (the old one-hour floor is gone).

    NOTE: PHASE3.md WP2 expected `closed_never_pays`, but the penalty falls only on
    the pressurising passive and partial designs -- an unpenalised ZBO cooler is
    lighter from the start, the opposite conclusion. Recorded for the owner."""
    p = S.load_params()
    g = S.tank(p)
    c = S.trade_case(p, "Hydrogen", S.environment(p, "leo")["T_s"], wall_penalty=True)
    grid = np.geomspace(1.0 * DAY, 3000.0 * DAY, 1500)
    E = stored_energy(UllageClosure.HOMOGENEOUS, "Hydrogen", g, P0, ClosedTankSpec(PV))
    b = T.crossover_band(c, UllageClosure.HOMOGENEOUS, ACTIVE, E, grid)
    assert c.wall_penalty > 0.0
    assert b.status == T.BAND_ACTIVE_FROM_START
    assert b.first_s is None and b.last_s is None
