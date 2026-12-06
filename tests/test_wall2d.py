"""2-D axisymmetric wall conduction solver (PHASE3.md WP9).

Analytic limits, written before the solver:
  * the radiative film coefficient h_r = eps*sigma*(T^2+Tinf^2)(T+Tinf) reproduces
    the grey-body flux eps*sigma*(T^4 - Tinf^4) exactly (Robin linearisation);
  * a Robin boundary tends to Dirichlet as h->inf and to insulated as h->0;
  * the 2-D slab reproduces the 1-D plane resistance t/(kA) exactly (uniform k);
  * the axisymmetric annulus converges to ln(r_o/r_i)/(2 pi k L);
  * a two-layer wall reproduces the series resistance (harmonic-mean faces);
  * energy balances across the boundary (no interior source).
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from cryosand.core.constants import SIGMA
from cryosand.layers import l2_wall as W


# ------------------------------------------------------- radiative film h_r ---
@pytest.mark.parametrize("T_s,T_inf,eps", [(300.0, 100.0, 0.86), (250.0, 90.0, 0.5),
                                           (120.0, 300.0, 0.32), (91.0, 90.0, 1.0)])
def test_radiative_h_matches_sigma_T4(T_s, T_inf, eps):
    """h_r*(T - Tinf) is exactly the grey-body flux eps*sigma*(T^4 - Tinf^4)."""
    h = W.radiative_h(eps, T_s, T_inf)
    assert h == pytest.approx(eps * SIGMA * (T_s**2 + T_inf**2) * (T_s + T_inf))
    assert h * (T_s - T_inf) == pytest.approx(eps * SIGMA * (T_s**4 - T_inf**4), rel=1e-12)


# ------------------------------------------------------------- slab 2-D=1-D ---
def test_2d_matches_1d_slab():
    """Dirichlet hot/cold across the thickness, insulated sides: the solved heat
    gives R = t/(kA) to machine precision for uniform k (PROJECT.md s.7, s.8)."""
    t, k, A = 0.002, 10.0, 100.0
    R2d = W.wall_resistance_slab(t, k, A, n_through=24, n_span=6)
    assert R2d == pytest.approx(W.R_wall_plane(t, k, A), rel=1e-10)


def test_two_layer_slab_matches_series():
    """A wall of two equal-thickness layers (k1, k2) reproduces the series
    resistance; harmonic-mean faces make the interface exact."""
    t, A, k1, k2 = 0.01, 50.0, 200.0, 0.5
    n = 20
    kcol = np.array([k1 if i < n // 2 else k2 for i in range(n)])[:, None] * np.ones((n, 4))
    sol = W.solve_conduction_2d(n, 4, t, A, kcol,
                                {"outer": W.BC("dirichlet", 300.0),
                                 "inner": W.BC("dirichlet", 100.0),
                                 "lo": W.BC("neumann"), "hi": W.BC("neumann")})
    R = 200.0 / abs(sol.edge_heat["inner"])
    R_series = (t / 2) / (k1 * A) + (t / 2) / (k2 * A)
    assert R == pytest.approx(R_series, rel=1e-9)


def test_energy_balances():
    """With no interior source the boundary heats sum to zero."""
    sol = W.solve_conduction_2d(16, 8, 0.002, 100.0, 10.0,
                                {"outer": W.BC("dirichlet", 300.0),
                                 "inner": W.BC("dirichlet", 90.0),
                                 "lo": W.BC("neumann"), "hi": W.BC("neumann")})
    assert abs(sum(sol.edge_heat.values())) < 1e-9 * sol.Q_through


# ------------------------------------------------------------- axisymmetric ---
def test_axisym_converges_to_cylinder():
    """The annulus solver approaches the exact shell resistance as the radial
    grid refines."""
    r_i, t, L, k = 2.0, 0.05, 3.0, 10.0
    exact = W.R_wall_cylinder(r_i, t, L, k)
    coarse = W.wall_resistance_cylinder(r_i, t, L, k, n_through=20, n_span=3)
    fine = W.wall_resistance_cylinder(r_i, t, L, k, n_through=400, n_span=3)
    assert abs(fine - exact) < abs(coarse - exact)      # refinement helps
    assert fine == pytest.approx(exact, rel=2e-3)


# ------------------------------------------------------------- Robin limits ---
def _slab_Q(outer_bc, T_cold=100.0):
    sol = W.solve_conduction_2d(20, 4, 0.002, 100.0, 10.0,
                                {"outer": outer_bc, "inner": W.BC("dirichlet", T_cold),
                                 "lo": W.BC("neumann"), "hi": W.BC("neumann")})
    return abs(sol.edge_heat["inner"])


def test_robin_limits():
    """h -> inf gives a Dirichlet face at T_inf; h -> 0 gives an insulated face
    (PROJECT.md s.7). The insulated residual is only the large inner-Dirichlet
    conductance times solver round-off."""
    q_open = _slab_Q(W.BC("robin", 300.0, h=1e9))
    q_dir = _slab_Q(W.BC("dirichlet", 300.0))
    assert q_open == pytest.approx(q_dir, rel=1e-4)                  # h -> inf == Dirichlet
    assert _slab_Q(W.BC("robin", 300.0, h=1e-12)) < 1e-9 * q_open    # h -> 0 == insulated


def test_radiative_bc_iterates_and_balances():
    """A radiative outer boundary: the solver iterates h_r to convergence and the
    through-heat equals the grey-body flux at the solved surface temperature."""
    eps, T_inf, T_cold = 0.86, 300.0, 90.0
    sol = W.solve_conduction_2d(20, 4, 0.002, 100.0, 10.0,
                                {"outer": W.BC("radiative", T_inf, eps=eps),
                                 "inner": W.BC("dirichlet", T_cold),
                                 "lo": W.BC("neumann"), "hi": W.BC("neumann")})
    assert sol.iterations > 1                            # genuinely nonlinear
    T_s = sol.surface_T["outer"]
    q_rad = eps * SIGMA * (T_inf**4 - T_s**4) * 100.0    # into the wall
    assert abs(sol.edge_heat["inner"]) == pytest.approx(q_rad, rel=1e-4)


# ------------------------------------------- the WP9 deliverable: negligible ---
def test_wall_resistance_is_negligible_vs_blanket():
    """For 2 mm aluminium over the baseline area the wall resistance is a tiny
    fraction of one MLI sub-blanket -- the number PHASE3.md asks us to report."""
    A = 100.0
    R_wall = W.wall_resistance_slab(0.002, 10.0, A, n_through=16, n_span=4)
    R_blanket = 0.025 / (3.0e-5 * A)                     # one 30-layer blanket, k_eff 3e-5
    assert R_wall / R_blanket < 1e-5
