"""WP4 (PHASE3.md): the Plachta & Kittel (2003) benchmark preset applies their
assumptions correctly and yields a finite vented crossover for each propellant.
CoolProp-backed."""
import dataclasses
import math

import pytest

pytest.importorskip("CoolProp")

from cryosand import scenario as S  # noqa: E402
from cryosand import trade as T  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402

DAY = 86400.0


def test_pk2003_case_applies_the_preset():
    """pk2003_case uses the fixed warm boundary, reject temperature and controller
    factor, and scales k_eff by the degradation factor -- nothing else."""
    p = S.load_params()
    pk = p.pk2003
    base = S.trade_case(p, "Oxygen", S.environment(p, "leo")["T_s"])
    c = S.pk2003_case(p, "Oxygen")
    assert c.T_hot == S._v(pk["T_env"])
    assert c.T_reject == S._v(pk["T_reject"])
    assert c.controller_factor == S._v(pk["controller_factor"])
    assert c.k_eff == pytest.approx(base.k_eff * S._v(pk["mli_degradation"]))
    # geometry is now the P&K tank body (a sphere, length 0) so the comparison is
    # like-for-like; A = 4 pi r^2 = pi d^2. The economics are untouched.
    d = S._v(pk["geometry"]["Oxygen"]["diameter_m"])
    assert c.A == pytest.approx(math.pi * d * d)
    assert c.s_pow == base.s_pow and c.eta_carnot == base.eta_carnot


def test_pk2003_vented_crossover_is_finite_for_all_fluids():
    """Under the benchmark assumptions every propellant has a finite, positive
    vented crossover (the number reported beside P&K's)."""
    p = S.load_params()
    for fluid in ("Hydrogen", "Oxygen", "Methane"):
        c = S.pk2003_case(p, fluid)
        t_star = T.t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,))
        assert 0.0 < t_star < float("inf")


def test_pk2003_case_requires_the_block():
    """A register without a pk2003 block raises, rather than silently inventing one."""
    p = S.load_params()
    p_no_pk = dataclasses.replace(p, pk2003={})
    with pytest.raises(KeyError):
        S.pk2003_case(p_no_pk, "Hydrogen")
