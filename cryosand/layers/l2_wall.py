"""L2 - Tank wall.

Lumped plane- and cylinder-wall resistances, plus the 2-D axisymmetric
finite-volume conduction solver (harmonic-mean faces; Dirichlet, Neumann and
Robin boundaries, with a radiative Robin that linearises grey-body exchange as
h_r = eps*sigma*(T^2 + Tinf^2)(T + Tinf) and iterates on the surface
temperature). The lumped plane form is the solver's 1-D limit and the check it
reproduces (``test_2d_slab_matches_1d_plane``).

Expected result: negligible. For 2 mm aluminium over ~100 m^2 the wall
resistance is ~1e-7 of one MLI sub-blanket. We compute it rather than assume it
(PROJECT.md s.4, L2).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from cryosand.core.constants import SIGMA
from cryosand.core.network import R_slab, k_face


def R_wall_plane(thickness: float, k_wall: float, A: float) -> float:
    """Thin-wall plane approximation R = t/(k A) [K/W]."""
    return R_slab(thickness, k_wall, A)


def R_wall_cylinder(r_inner: float, thickness: float, length: float, k_wall: float) -> float:
    """Exact cylindrical-shell resistance R = ln(r_o/r_i) / (2 pi k L) [K/W].
    Tends to the plane form as thickness/r_inner -> 0 (tested)."""
    r_o = r_inner + thickness
    return math.log(r_o / r_inner) / (2.0 * math.pi * k_wall * length)


# ---------------------------------------------- pressure-vessel wall (WP4) ---
def pressure_wall_gauge(P: float, radius: float, sigma_allow: float, safety_factor: float,
                        min_gauge: float) -> tuple[float, float]:
    """Thin-wall thicknesses (cylinder, head) [m] for internal pressure P [Pa].

    Hoop stress sigma = P r / t gives the cylinder gauge t = SF * P r / sigma_allow;
    the hemispherical heads carry half that (sphere membrane stress). A minimum
    manufacturable gauge floors both. Thin-wall: valid while t << r.
    """
    t_cyl = max(safety_factor * P * radius / sigma_allow, min_gauge)
    t_head = max(0.5 * safety_factor * P * radius / sigma_allow, min_gauge)
    return t_cyl, t_head


def pressure_wall_mass(P: float, radius: float, length: float, sigma_allow: float,
                       safety_factor: float, min_gauge: float, rho_wall: float) -> float:
    """Pressure-vessel wall mass [kg] at internal pressure P: the cylinder lateral
    area 2 pi r L plus two hemispherical caps (a full sphere, 4 pi r^2), each at
    its own gauge."""
    t_cyl, t_head = pressure_wall_gauge(P, radius, sigma_allow, safety_factor, min_gauge)
    A_cyl = 2.0 * math.pi * radius * length
    A_head = 4.0 * math.pi * radius ** 2
    return rho_wall * (A_cyl * t_cyl + A_head * t_head)


def wall_pressure_penalty(P_design: float, P_base: float, radius: float, length: float,
                          sigma_allow: float, safety_factor: float, min_gauge: float,
                          rho_wall: float) -> float:
    """Extra wall mass [kg] for a closed tank that rises to P_design, above the
    pressure P_base it is built for anyway: m_wall(P_design) - m_wall(P_base),
    floored at 0 (PHASE2.md WP4). Zero when P_design <= P_base. In orbit the wall
    carries the absolute internal pressure, so P is absolute, not gauge."""
    m_design = pressure_wall_mass(P_design, radius, length, sigma_allow, safety_factor,
                                  min_gauge, rho_wall)
    m_base = pressure_wall_mass(P_base, radius, length, sigma_allow, safety_factor,
                               min_gauge, rho_wall)
    return max(m_design - m_base, 0.0)


# ============================================================================
# 2-D axisymmetric conduction solver (PHASE3.md WP9)
# ============================================================================
# Cell-centred finite volume on a uniform (through x span) grid. "Through" is the
# conduction direction we extract resistance across (radial, for a cylinder);
# "span" is lateral (axial, for a cylinder). Face conductances use the harmonic
# mean of the two half-cells (network.k_face), so a layered wall is exact. Four
# edges -- inner, outer (the through faces) and lo, hi (the span faces) -- each
# take a boundary condition.


def radiative_h(eps: float, T_s: float, T_inf: float) -> float:
    """Linearised grey-body film coefficient [W/(m^2 K)] for a surface at T_s
    radiating to surroundings at T_inf: h_r = eps*sigma*(T_s^2+T_inf^2)(T_s+T_inf).
    By construction h_r*(T_s - T_inf) == eps*sigma*(T_s^4 - T_inf^4) exactly, so a
    Robin boundary with this h reproduces the full grey-body flux once iterated to
    the surface temperature."""
    return eps * SIGMA * (T_s**2 + T_inf**2) * (T_s + T_inf)


@dataclass(frozen=True)
class BC:
    """One edge boundary condition. kind is:
      dirichlet   fixed temperature     value = T_b [K]
      neumann     fixed flux into domain value = q'' [W/m^2] (0 = insulated)
      robin       convection/film       value = T_inf [K], h [W/(m^2 K)]
      radiative   grey-body exchange    value = T_inf [K], eps; h_r solved by iteration
    """
    kind: str
    value: float = 0.0
    h: float = 0.0
    eps: float = 0.0


@dataclass(frozen=True)
class Conduction2D:
    """Solved field and boundary bookkeeping. T is (n_through, n_span) cell
    temperatures [K]; edge_heat[edge] is the heat LEAVING the domain across that
    edge [W] (so a steady source-free solution has sum(edge_heat) == 0);
    surface_T[edge] is the mean surface temperature of a robin/radiative edge."""
    T: object
    edge_heat: dict
    surface_T: dict
    iterations: int

    @property
    def Q_through(self) -> float:
        """Heat crossing the wall [W]: the mean magnitude of the two through-edge
        heats (equal at steady state)."""
        return 0.5 * (abs(self.edge_heat["inner"]) + abs(self.edge_heat["outer"]))


def _areas(axisym, r_inner, thickness, span, n_through, n_span, depth):
    """Face areas [m^2]. through_face[i] is the area of the x-face at the OUTER
    side of through-cell i (i = -1 gives the inner boundary face); span_area[i] is
    the area of a span-face of through-cell i."""
    dr = thickness / n_through
    ds = span / n_span
    if axisym:
        through = [2.0 * math.pi * (r_inner + (i + 1) * dr) * ds for i in range(-1, n_through)]
        span_a = [2.0 * math.pi * (r_inner + (i + 0.5) * dr) * dr for i in range(n_through)]
    else:
        through = [ds * depth] * (n_through + 1)
        span_a = [dr * depth] * n_through
    return dr, ds, through, span_a


def solve_conduction_2d(n_through: int, n_span: int, thickness: float, span: float, k,
                        edges: dict, *, axisym: bool = False, r_inner: float = 0.0,
                        depth: float = 1.0, tol: float = 1e-10,
                        max_iter: int = 100) -> Conduction2D:
    """Steady 2-D conduction on an (n_through x n_span) grid. `k` is a scalar or an
    (n_through, n_span) array [W/(m K)]; `edges` maps 'inner'/'outer'/'lo'/'hi' to a
    BC. Radiative edges iterate h_r until the surface temperature settles (< tol K).
    Returns a Conduction2D. SI units throughout."""
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.linalg import spsolve

    kk = np.asarray(k, dtype=float)
    if kk.ndim == 0:
        kk = np.full((n_through, n_span), float(k))
    dr, ds, through, span_a = _areas(axisym, r_inner, thickness, span, n_through, n_span, depth)
    N = n_through * n_span

    def idx(i, j):
        return i * n_span + j

    # boundary cell lists: (i, j, A_face, half_distance, k_cell)
    bcell = {
        "inner": [(0, j, through[0], dr / 2, kk[0, j]) for j in range(n_span)],
        "outer": [(n_through - 1, j, through[n_through], dr / 2, kk[n_through - 1, j])
                  for j in range(n_span)],
        "lo": [(i, 0, span_a[i], ds / 2, kk[i, 0]) for i in range(n_through)],
        "hi": [(i, n_span - 1, span_a[i], ds / 2, kk[i, n_span - 1]) for i in range(n_through)],
    }

    # interior conductances are fixed; only radiative boundary h changes per iterate
    def build(h_rad: dict):
        rows, cols, data = [], [], []
        b = np.zeros(N)

        def add(r, c, v):
            rows.append(r); cols.append(c); data.append(v)

        for i in range(n_through):
            for j in range(n_span):
                c = idx(i, j)
                if i + 1 < n_through:
                    G = k_face(kk[i, j], kk[i + 1, j]) * through[i + 1] / dr
                    add(c, c, G); add(c, idx(i + 1, j), -G)
                    add(idx(i + 1, j), idx(i + 1, j), G); add(idx(i + 1, j), c, -G)
                if j + 1 < n_span:
                    G = k_face(kk[i, j], kk[i, j + 1]) * span_a[i] / ds
                    add(c, c, G); add(c, idx(i, j + 1), -G)
                    add(idx(i, j + 1), idx(i, j + 1), G); add(idx(i, j + 1), c, -G)
        for edge, cells in bcell.items():
            bc = edges[edge]
            for n, (i, j, A_f, half, k_cell) in enumerate(cells):
                c = idx(i, j)
                if bc.kind == "dirichlet":
                    G = k_cell * A_f / half
                    add(c, c, G); b[c] += G * bc.value
                elif bc.kind == "neumann":
                    b[c] += bc.value * A_f
                elif bc.kind in ("robin", "radiative"):
                    h = bc.h if bc.kind == "robin" else h_rad[(edge, n)]
                    if h <= 0.0:
                        continue                          # h -> 0 is insulated
                    G = A_f / (1.0 / h + half / k_cell)   # film + half-cell, in series
                    add(c, c, G); b[c] += G * bc.value
        A = csr_matrix((data, (rows, cols)), shape=(N, N))
        return A, b

    # initialise radiative film coefficients from T_inf, then Picard-iterate
    h_rad = {(edge, n): radiative_h(edges[edge].eps, edges[edge].value, edges[edge].value)
             for edge in edges if edges[edge].kind == "radiative"
             for n in range(len(bcell[edge]))}
    iters = 0
    T = None
    while True:
        iters += 1
        A, b = build(h_rad)
        T = spsolve(A, b).reshape(n_through, n_span)
        if not h_rad or iters >= max_iter:
            break
        moved = 0.0
        new = {}
        for (edge, n), h in h_rad.items():
            i, j, A_f, half, k_cell = bcell[edge][n]
            T_inf = edges[edge].value
            G = A_f / (1.0 / h + half / k_cell)
            q_in = G * (T_inf - T[i, j])                  # heat into the boundary cell
            T_s = T_inf - q_in / (h * A_f)                # surface temp behind the film
            new[(edge, n)] = radiative_h(edges[edge].eps, T_s, T_inf)
            moved = max(moved, abs(radiative_h(edges[edge].eps, T_s, T_inf) - h))
        h_rad = new
        if moved < tol:
            break

    # boundary heats and surface temperatures from the converged field
    edge_heat, surface_T = {}, {}
    for edge, cells in bcell.items():
        bc = edges[edge]
        q = 0.0
        Ts_sum = Ts_w = 0.0
        for n, (i, j, A_f, half, k_cell) in enumerate(cells):
            if bc.kind == "dirichlet":
                G = k_cell * A_f / half
                q += G * (T[i, j] - bc.value)
            elif bc.kind == "neumann":
                q += -bc.value * A_f
            else:
                h = bc.h if bc.kind == "robin" else h_rad[(edge, n)]
                if h <= 0.0:
                    continue
                G = A_f / (1.0 / h + half / k_cell)
                q += G * (T[i, j] - bc.value)
                T_s = bc.value - G * (bc.value - T[i, j]) / (h * A_f)
                Ts_sum += T_s * A_f; Ts_w += A_f
        edge_heat[edge] = q
        if Ts_w:
            surface_T[edge] = Ts_sum / Ts_w
    return Conduction2D(T=T, edge_heat=edge_heat, surface_T=surface_T, iterations=iters)


def wall_resistance_slab(thickness: float, k: float, area: float, *,
                         n_through: int = 24, n_span: int = 6,
                         T_hot: float = 300.0, T_cold: float = 100.0) -> float:
    """Effective conduction resistance [K/W] of a plane wall from the 2-D solver
    (Dirichlet hot/cold across the thickness, insulated sides). Equals t/(kA) for
    uniform k; the check that the solver reproduces the 1-D limit."""
    sol = solve_conduction_2d(n_through, n_span, thickness, area, k,
                              {"outer": BC("dirichlet", T_hot), "inner": BC("dirichlet", T_cold),
                               "lo": BC("neumann"), "hi": BC("neumann")}, depth=1.0)
    return (T_hot - T_cold) / abs(sol.edge_heat["inner"])


def wall_resistance_cylinder(r_inner: float, thickness: float, length: float, k: float, *,
                             n_through: int = 200, n_span: int = 3,
                             T_hot: float = 300.0, T_cold: float = 100.0) -> float:
    """Effective resistance [K/W] of a cylindrical shell from the axisymmetric
    solver (Dirichlet on the inner and outer radii, insulated ends). Converges to
    ln(r_o/r_i)/(2 pi k L) as the radial grid refines."""
    sol = solve_conduction_2d(n_through, n_span, thickness, length, k,
                              {"outer": BC("dirichlet", T_hot), "inner": BC("dirichlet", T_cold),
                               "lo": BC("neumann"), "hi": BC("neumann")},
                              axisym=True, r_inner=r_inner)
    return (T_hot - T_cold) / abs(sol.edge_heat["inner"])
