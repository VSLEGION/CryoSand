"""WP6 (PHASE3.md): trade.sweep emits one tidy row per (cell x closure x
definition) with band edges, a reference-duration snapshot, and the flags a map
greys out. Property-free (the cells are hand-built TradeCases); needs only
pandas, not CoolProp."""
import pytest

pytest.importorskip("pandas")

from cryosand import trade as T  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402

DAY = 86400.0
ACTIVE = {"fair": (Design.PARTIAL, Design.ZBO), "report1": (Design.ZBO,)}
CLOSURES = (UllageClosure.VENTED, UllageClosure.HOMOGENEOUS)


def _case():
    return T.TradeCase(h_fg=4.46e5, T_cold=20.3, T_hot=259.0, A=88.0, G_strut=5e-3,
                       t_blanket=0.025 / 3, k_eff=3e-5, rho_A_blanket=0.2, R_wall=2e-6,
                       eta_carnot=0.075, T_reject=300.0, s_pow=0.025, s_rad=5.0, q_rad=410.0)


def _grid(lo_d, hi_d, n):
    r = (hi_d / lo_d) ** (1.0 / (n - 1))
    return [lo_d * DAY * r ** i for i in range(n)]


def _cell(liquid_full=None, radiator=False):
    c = _case()
    E = {UllageClosure.VENTED: 0.0, UllageClosure.HOMOGENEOUS: 2.0e8}
    lf = {UllageClosure.VENTED: False, UllageClosure.HOMOGENEOUS: False}
    if liquid_full:
        lf.update(liquid_full)
    return T.SweepCell(labels=dict(propellant="LH2", env="leo", radius=2.0, fill=0.9,
                                   p_vent=3.0e5, p_vent_bar=3.0),
                       case=None if radiator else c, E=E, liquid_full=lf,
                       radiator_cannot_reject=radiator)


def test_sweep_shape_and_columns():
    """One cell x 2 closures x 2 definitions = 4 rows, each carrying the labels,
    status, band edges and the snapshot columns."""
    df = T.sweep([_cell()], CLOSURES, ACTIVE, _grid(1, 5000, 120))
    assert len(df) == 4
    for col in ("propellant", "env", "radius", "closure", "definition", "status",
                "first_days", "last_days", "switches", "n_passive", "n_active",
                "Q_leak_passive_W", "Q_lift_active_W", "liquid_full",
                "optimizer_at_edge", "radiator_cannot_reject"):
        assert col in df.columns, col
    assert set(df["closure"]) == {"vented", "homogeneous"}
    assert set(df["definition"]) == {"fair", "report1"}


def test_sweep_vented_matches_crossover_band():
    """A vented row reproduces crossover_band called directly."""
    grid = _grid(1, 20000, 300)
    df = T.sweep([_cell()], (UllageClosure.VENTED,), {"report1": (Design.ZBO,)}, grid)
    band = T.crossover_band(_case(), UllageClosure.VENTED, (Design.ZBO,), 0.0, grid)
    row = df.iloc[0]
    assert row["status"] == band.status
    if band.first_s is not None:
        assert abs(row["first_days"] - band.first_s / DAY) < 1e-6
    assert row["t_hold_days"] is None               # vented: no hold time


def test_sweep_flags_liquid_full_closure_only():
    """A liquid-full homogeneous cell flags only its homogeneous rows; vented is
    unaffected and still produces a real crossover."""
    df = T.sweep([_cell(liquid_full={UllageClosure.HOMOGENEOUS: True})], CLOSURES, ACTIVE,
                 _grid(1, 5000, 80))
    hom = df[df["closure"] == "homogeneous"]
    assert (hom["status"] == "liquid_full").all()
    assert hom["liquid_full"].all()
    vented = df[df["closure"] == "vented"]
    assert not vented["liquid_full"].any()
    assert (vented["status"] != "liquid_full").all()


def test_sweep_surface_does_not_inherit_homogeneous_liquid_full():
    """A liquid-full HOMOGENEOUS closure must not drag the SURFACE bound down with
    it: each closure carries its own flag (PHASE3.md review item 3). Here the tank
    is liquid-full for the well-mixed bound but the thin-layer surface bound still
    stores energy, so the surface rows compute a real crossover."""
    c = _case()
    E = {UllageClosure.VENTED: 0.0, UllageClosure.HOMOGENEOUS: 2.0e8,
         UllageClosure.SURFACE: 1.0e7}
    lf = {UllageClosure.VENTED: False, UllageClosure.HOMOGENEOUS: True,
          UllageClosure.SURFACE: False}
    cell = T.SweepCell(labels=dict(propellant="LH2", env="leo", radius=2.0, fill=0.95,
                                   p_vent=3.0e5, p_vent_bar=3.0),
                       case=c, E=E, liquid_full=lf)
    df = T.sweep([cell], (UllageClosure.HOMOGENEOUS, UllageClosure.SURFACE), ACTIVE,
                 _grid(1, 5000, 120))
    hom = df[df["closure"] == "homogeneous"]
    surf = df[df["closure"] == "surface"]
    assert (hom["status"] == "liquid_full").all() and hom["liquid_full"].all()
    assert not surf["liquid_full"].any()
    assert (surf["status"] != "liquid_full").all()


def test_sweep_flags_radiator_cannot_reject():
    """A cell whose radiator cannot reject the heat produces only flagged rows."""
    df = T.sweep([_cell(radiator=True)], CLOSURES, ACTIVE, _grid(1, 5000, 40))
    assert (df["status"] == "radiator_cannot_reject").all()
    assert df["radiator_cannot_reject"].all()
