"""App tests (PHASE2.md WP3). CoolProp for the numbers; streamlit AppTest for
the page. Skipped automatically where a dependency is missing."""
import math
from pathlib import Path

import pytest

pytest.importorskip("CoolProp")
pytest.importorskip("plotly")
pytest.importorskip("streamlit")

from cryosand.app.components import compute, figures  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "cryosand" / "app" / "streamlit_app.py"


def _baseline():
    return compute.AppCase(fluid="Hydrogen", env="leo", radius=2.0, fill=0.9, days=57.0,
                           p_vent=3.0e5, surf_fraction=None,
                           closures=("vented", "homogeneous", "surface"),
                           definition="report-1", units="SI")


def test_figures_build():
    """The builders return figures with the expected traces for the baseline."""
    r = compute.evaluate(_baseline())
    assert math.isclose(r["t_star_vented_days"], 57.3, abs_tol=0.1)
    assert math.isclose(r["closures"]["homogeneous"]["t_star_days"], 376.8, abs_tol=1.0)
    f1 = figures.mass_vs_duration(r)
    f2 = figures.mass_breakdown(r)
    assert len(f1.data) >= 2            # passive + ZBO
    assert len(f2.data) == 5            # five stacked mass terms


def test_app_baseline_numbers():
    """The home page runs at startup and shows the vented crossover 57.3 d."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP)).run(timeout=60)
    assert not at.exception
    values = [str(m.value) for m in at.metric]
    assert any("57.3" in v for v in values)


def test_pressure_and_estore_build():
    """Inside-the-Tank data builders return sane baseline curves."""
    r = compute.pressure_curves(_baseline())
    assert not r["curves"]["homogeneous"]["liquid_full"]
    assert abs(r["curves"]["homogeneous"]["hold_days"] - 203.5) < 2.0
    e = compute.estore_vs_f(_baseline())
    assert e["E_hom"] > 0.0 and len(e["f"]) == 60


def test_evaluate_flags_liquid_full():
    """95% fill: the closed closures are flagged liquid-full, not crashed or
    dropped (PHASE2.md WP4 item 5)."""
    case = compute.AppCase(fluid="Hydrogen", env="leo", radius=2.0, fill=0.95, days=57.0,
                           p_vent=3.0e5, surf_fraction=None, closures=("homogeneous", "surface"),
                           definition="fair", units="SI")
    r = compute.evaluate(case)
    assert r["closures"]["homogeneous"]["liquid_full"] is True


def test_wall_penalty_shifts_closed_crossover():
    """Enabling the wall penalty makes closed designs heavier, so the closed
    crossover moves earlier; vented is unaffected (PHASE2.md WP4)."""
    base = dict(fluid="Hydrogen", env="leo", radius=2.0, fill=0.9, days=57.0, p_vent=3.0e5,
                surf_fraction=None, closures=("homogeneous",), definition="report-1", units="SI")
    off = compute.evaluate(compute.AppCase(**base, wall_penalty=False))
    on = compute.evaluate(compute.AppCase(**base, wall_penalty=True))
    assert on["closures"]["homogeneous"]["t_star_days"] < off["closures"]["homogeneous"]["t_star_days"]
    assert off["t_star_vented_days"] == on["t_star_vented_days"]


def test_app_pages_run():
    """Every page runs at startup inputs without raising (PHASE2.md WP3)."""
    from streamlit.testing.v1 import AppTest
    pages = [APP, APP.parent / "pages" / "1_Inside_the_Tank.py",
             APP.parent / "pages" / "2_Insulation_and_Cooler.py"]
    for page in pages:
        at = AppTest.from_file(str(page)).run(timeout=60)
        assert not at.exception, f"{page.name}: {at.exception}"
