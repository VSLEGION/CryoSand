"""L2 - Tank wall.

Lumped plane-wall resistance for now. The 2-D ThermoSand FDM solver
(harmonic-mean faces, Dirichlet/Neumann/Robin BCs) is ported here in build
step 8; this lumped form is its 1-D limit and the check it must reproduce.

Expected result: negligible. For 2 mm aluminium over ~100 m^2 the wall
resistance is ~1e-7 of the blanket resistance. We compute it rather than
assume it (PROJECT.md s.4, L2).
"""
from __future__ import annotations

import math

from cryosand.core.network import R_slab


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
