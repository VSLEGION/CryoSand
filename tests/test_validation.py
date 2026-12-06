"""WP5 (PHASE3.md): the validation machinery. The owner's real datasets live in
data/validation/ and are not in the repo, so these tests build a synthetic
dataset from the model's own homogeneous bound and confirm it lands exactly on
the slow bound -- the bracket check's self-test (test_bracket_machinery). Also
exercises the loader and the no-data path. CoolProp-backed."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("CoolProp")

from cryosand import validation as V  # noqa: E402
from cryosand.core.types import TankGeometry, UllageClosure  # noqa: E402
from cryosand.model import ClosedTankSpec, pressure_history  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DAY = 86400.0


def _bracket_check():
    spec = importlib.util.spec_from_file_location("bracket_check", ROOT / "scripts" / "bracket_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_synthetic(directory: Path, fluid="Hydrogen", Q=40.0, P0=101325.0):
    """A pressure dataset whose points ARE the homogeneous bound, so a correct
    bracket check must place every point on the slow bound."""
    g = TankGeometry(1.0, 3.0, 0.002, "Al6061", 0.9)
    t = np.linspace(0.2 * DAY, 5.0 * DAY, 12)
    P = pressure_history(UllageClosure.HOMOGENEOUS, fluid, g, P0, Q, t, ClosedTankSpec(5.0e5))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "synthetic.yaml").write_text(
        "kind: pressure\n"
        f"fluid: {fluid}\n"
        "citation: \"synthetic: homogeneous bound (test fixture)\"\n"
        "geometry: {radius_m: 1.0, length_m: 3.0}\n"
        "fill: 0.9\n"
        f"P0_Pa: {P0}\n"
        f"heat_input_W: {Q}\n"
        "heating: \"synthetic uniform\"\n")
    with (directory / "synthetic.csv").open("w", newline="") as fh:
        fh.write("time_s,P_Pa\n")
        for ti, pi in zip(t, P):
            fh.write(f"{ti},{pi}\n")
    return g, t, P


def test_loader_roundtrip_and_no_data(tmp_path):
    """A written dataset loads back with its metadata and points; an empty
    directory lists nothing (no data, never an error)."""
    assert V.list_datasets(directory=tmp_path) == []            # no-data path
    _write_synthetic(tmp_path)
    assert V.list_datasets("pressure", directory=tmp_path) == ["synthetic"]
    ds = V.load_dataset("synthetic", directory=tmp_path)
    assert ds.kind == "pressure" and ds.fluid == "Hydrogen"
    assert len(ds.points["time_s"]) == 12
    assert ds.geometry.fill_fraction == 0.9
    assert ds.heat_input_W() == 40.0


def test_bracket_machinery(tmp_path):
    """A self-pressurisation history built from the homogeneous bound lies exactly
    on the slow bound: every point is inside, none above the fast bound, and the
    data coincides with the recomputed slow bound (PHASE3.md WP5)."""
    bc = _bracket_check()
    g, t, P = _write_synthetic(tmp_path)
    ds = V.load_dataset("synthetic", directory=tmp_path)

    # the bracket check recomputes the slow bound from the same inputs
    P_slow = pressure_history(UllageClosure.HOMOGENEOUS, ds.fluid, g, float(ds.meta["P0_Pa"]),
                              ds.heat_input_W(g.surface_area), t, ClosedTankSpec(float(P.max())))
    assert V.on_slow_bound(P, P_slow)

    r = bc.check_dataset(ds, f_min=1.0e-3, n_band=5)
    assert r["counts"][V.INSIDE] == len(P)
    assert r["counts"][V.ABOVE_FAST] == 0
    assert r["counts"][V.BELOW_SLOW] == 0
    assert r["faster_than_fast"] is False
    assert r["anchor_f"] is not None and 0.0 < r["anchor_f"] <= 1.0


def test_fast_bound_flags_overfast_data(tmp_path):
    """Data that rises faster than the thinnest-layer bound is flagged, not hidden.
    Build the measurements just above the f_min two-zone bound and confirm the
    check reports points above the fast bound (f is never tuned to hide it)."""
    bc = _bracket_check()
    g, t, _ = _write_synthetic(tmp_path)
    ds = V.load_dataset("synthetic", directory=tmp_path)
    f_min = 1.0e-3
    fast = pressure_history(UllageClosure.SURFACE, ds.fluid, g, float(ds.meta["P0_Pa"]),
                            ds.heat_input_W(g.surface_area), np.array(t), ClosedTankSpec(5.0e5, f_min))
    ds.points["P_Pa"] = [p * 1.02 for p in fast]        # just above the fast bound
    r = bc.check_dataset(ds, f_min=f_min, n_band=5)
    assert r["faster_than_fast"] is True
    assert r["first_above_fast_s"] is not None


def test_boiloff_machinery(tmp_path):
    """The boil-off loader and check: a dataset whose measured rate equals the
    model boil-off (Q / h_fg) passes the 10 % comparison. Confirms the path
    test_boiloff_published runs once the owner supplies real data."""
    from cryosand.core import properties as props
    from cryosand.layers import l3_ullage as L3
    fluid, Q, P0 = "Hydrogen", 40.0, 101325.0
    h_fg = props.h_fg(fluid, P0)
    mdot = L3.boiloff_rate_vented(Q, h_fg)              # the model value, used as the "measurement"
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "bo.yaml").write_text(
        "kind: boiloff\n"
        f"fluid: {fluid}\n"
        "citation: \"synthetic boil-off (test fixture)\"\n"
        "geometry: {radius_m: 1.0, length_m: 3.0}\n"
        "fill: 0.9\n"
        f"P0_Pa: {P0}\n"
        f"heat_input_W: {Q}\n"
        f"measured_boiloff_kg_s: {mdot}\n")
    assert V.list_datasets("boiloff", directory=tmp_path) == ["bo"]
    ds = V.load_dataset("bo", directory=tmp_path)
    model = L3.boiloff_rate_vented(ds.heat_input_W(ds.geometry.surface_area),
                                   props.h_fg(ds.fluid, float(ds.meta["P0_Pa"])))
    assert abs(model - ds.measured_boiloff_kg_s) / ds.measured_boiloff_kg_s < 0.10
