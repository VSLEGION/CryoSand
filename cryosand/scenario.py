"""Scenario builder: turns data/parameters.yaml into model inputs.

The parameter register is the ONLY place parameter values live. Both
scripts/run_case.py and scripts/make_figures.py build their cases here, so a
change to the register reaches every result.

Not a physics module: it reads configuration and calls CoolProp via
cryosand.core.properties, like model.py and trade.py.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import yaml

from cryosand.core import constants as C
from cryosand.core import properties as props
from cryosand.core.types import TankGeometry
from cryosand.layers import l0_environment as L0
from cryosand.layers import l1_insulation as L1
from cryosand.layers import l2_wall as L2
from cryosand.layers import l4_cooling as L4
from cryosand.trade import TradeCase

REGISTER = Path(__file__).resolve().parents[1] / "data" / "parameters.yaml"
FLUIDS = ("Hydrogen", "Methane", "Oxygen")


def _v(entry) -> float:
    """Register entries are either bare numbers or {value: ..., ...}. Coerced
    to float: PyYAML reads e.g. 3.0e5 as a string, and a non-numeric typo
    should fail here rather than deep inside the physics."""
    return float(entry["value"] if isinstance(entry, dict) else entry)


@dataclass(frozen=True)
class Params:
    """Flat, typed view of the register. SI units."""
    eta_carnot: dict          # fluid -> fraction of Carnot
    T_reject: float           # K
    controller_factor: float  # cooler controller mass / cooler mass (WP5)
    cooler_floor: float       # kg, minimum cooler mass (WP3); 0 = Strobridge only
    eta_points: tuple         # ((Q_W, eta), ...) capacity-dependent eta (WP3); () = constant
    s_pow: float              # kg/W
    s_rad: float              # kg/m^2
    eps_rad: float
    T_rad: float              # K
    T_sink_rad: float         # K, radiator sink (WP3); deep space by default
    rad_alpha: float          # radiator solar absorptance (WP3); 0 = no environmental load
    rad_F_sun: float          # radiator projected-solar view factor (WP3)
    rad_F_planet: float       # radiator-to-planet view factor (WP3)
    mli_layer_areal_density: float   # kg/m^2 per layer
    mli_blanket_layers: int
    mli_blanket_thickness: float     # m
    k_eff: float              # W/(m K)
    alpha_out: float
    eps_out: float
    G_strut: float            # W/K
    strut_r_ref: float        # m (WP5 strut scaling reference radius)
    strut_exponent: float     # G ~ (r/r_ref)^exponent; 0 = constant
    foam_thickness: float     # m (WP5 optional foam layer; 0 = none)
    foam_k: float             # W/(m K)
    wall_thickness: float     # m
    k_wall: float             # W/(m K)
    sigma_allow: float        # Pa, allowable wall stress (WP4 pressure penalty)
    wall_density: float       # kg/m^3
    safety_factor: float
    min_gauge: float          # m
    P_base: float             # Pa, pressure the tank is built for anyway
    P_storage: float          # Pa
    fill: float
    P_vent: float             # Pa
    radius: float             # m
    length_over_radius: float
    unit_layers: int
    environments: dict        # key -> {label, distance_AU, altitude, planet}
    pk2003: dict              # Plachta & Kittel (2003) benchmark preset (WP4); {} if absent
    source: str               # path of the register used

    @property
    def unit_thickness(self) -> float:
        """Thickness of one design-unit sub-blanket [m]."""
        return self.mli_blanket_thickness * self.unit_layers / self.mli_blanket_layers

    @property
    def unit_areal_density(self) -> float:
        """Areal density of one design-unit sub-blanket [kg/m^2]."""
        return self.unit_layers * self.mli_layer_areal_density


def load_params(path: str | Path | None = None) -> Params:
    path = Path(path) if path else REGISTER
    d = yaml.safe_load(path.read_text())
    cc, mli, b = d["cryocooler"], d["mli"], d["baseline"]
    return Params(
        eta_carnot={f: _v(v) for f, v in cc["eta_carnot"].items()},
        T_reject=_v(cc["T_reject"]),
        controller_factor=_v(cc["controller_factor"]),
        cooler_floor=_v(cc["floor_mass"]),
        eta_points=tuple((float(q), float(e)) for q, e in cc["eta_vs_Q"].get("points", []) or []),
        s_pow=_v(d["power_system"]["specific_mass"]),
        s_rad=_v(d["radiator"]["areal_density"]),
        eps_rad=_v(d["radiator"]["emissivity"]),
        T_rad=_v(d["radiator"]["T_radiator"]),
        T_sink_rad=_v(d["radiator"]["T_sink"]),
        rad_alpha=_v(d["radiator"]["alpha"]),
        rad_F_sun=_v(d["radiator"]["view_factor_sun"]),
        rad_F_planet=_v(d["radiator"]["view_factor_planet"]),
        mli_layer_areal_density=_v(mli["per_layer_areal_density"]),
        mli_blanket_layers=int(mli["blanket"]["layers"]),
        mli_blanket_thickness=_v(mli["blanket"]["thickness"]),
        k_eff=_v(mli["blanket"]["k_eff"]),
        alpha_out=_v(mli["outer_cover"]["alpha"]),
        eps_out=_v(mli["outer_cover"]["eps"]),
        G_strut=_v(d["struts"]["conductance"]),
        strut_r_ref=_v(d["struts"]["r_ref"]),
        strut_exponent=_v(d["struts"]["scaling_exponent"]),
        foam_thickness=_v(d["foam"]["thickness"]),
        foam_k=_v(d["foam"]["k_eff"]),
        wall_thickness=_v(d["wall"]["thickness"]),
        k_wall=_v(d["wall"]["k"]),
        sigma_allow=_v(d["tank_structure"]["sigma_allow"]),
        wall_density=_v(d["tank_structure"]["density"]),
        safety_factor=_v(d["tank_structure"]["safety_factor"]),
        min_gauge=_v(d["tank_structure"]["min_gauge"]),
        P_base=_v(d["tank_structure"]["P_base"]),
        P_storage=_v(b["P_storage"]),
        fill=_v(b["fill_fraction"]),
        P_vent=_v(b["P_vent"]),
        radius=_v(b["radius"]),
        length_over_radius=_v(b["length_over_radius"]),
        unit_layers=int(_v(b["design_unit_layers"])),
        environments=d["environments"],
        pk2003=d.get("pk2003", {}),
        source=str(path),
    )


# ------------------------------------------------------------ environment ---
def environment(p: Params, key: str) -> dict:
    """Absorbed flux [W/m^2] and outer-surface temperature [K] for a preset."""
    if key not in p.environments:
        raise KeyError(f"unknown environment {key!r}; choose from {sorted(p.environments)}")
    e = p.environments[key]
    G_sun = L0.solar_flux(float(e["distance_AU"]), C.G_SUN_1AU)
    if e.get("planet") == "earth":
        F = L0.view_factor_sphere_to_earth(float(e["altitude"]), C.R_EARTH)
        q = L0.absorbed_flux(p.alpha_out, p.eps_out, G_sun, C.ALBEDO_EARTH, C.G_IR_EARTH, F)
    elif e.get("planet") is None:
        F = 0.0
        q = L0.absorbed_flux(p.alpha_out, p.eps_out, G_sun, 0.0, 0.0, 0.0)
    else:
        raise ValueError(f"planet {e['planet']!r} not modelled")
    return dict(label=e["label"], q_abs=q, F_planet=F,
                T_s=L0.surface_temperature(q, p.eps_out, C.T_DEEP_SPACE))


# ------------------------------------------------------------------ tank ---
def tank(p: Params, radius: float | None = None, fill: float | None = None,
         length: float | None = None) -> TankGeometry:
    r = p.radius if radius is None else radius
    return TankGeometry(radius=r,
                        length=(p.length_over_radius * r if length is None else length),
                        wall_thickness=p.wall_thickness, wall_material="Al6061",
                        fill_fraction=p.fill if fill is None else fill)


def radiator_environment_flux(p: Params, key: str) -> float:
    """Environmental flux [W/m^2] the radiator re-absorbs in environment `key`
    (PHASE3.md WP3, D4), from the L0 functions using the radiator's alpha, eps and
    view factors. Zero by default (alpha and view factors are 0 in the register):
    the radiator sees deep space only, the Report 2 baseline."""
    e = p.environments[key]
    G_sun = L0.solar_flux(float(e["distance_AU"]), C.G_SUN_1AU)
    if e.get("planet") == "earth":
        albedo, G_ir = C.ALBEDO_EARTH, C.G_IR_EARTH
    else:
        albedo, G_ir = 0.0, 0.0
    return L0.absorbed_flux(p.rad_alpha, p.eps_rad, G_sun, albedo, G_ir,
                            F_planet=p.rad_F_planet, F_sun=p.rad_F_sun)


def saturated(fluid: str, p: Params) -> dict:
    """Saturated properties at storage pressure, from CoolProp."""
    P = p.P_storage
    return dict(T_sat=props.T_sat(fluid, P), rho_l=props.rho_l_sat(fluid, P),
                h_fg=props.h_fg(fluid, P))


def trade_case(p: Params, fluid: str, T_s: float, radius: float | None = None,
               p_vent: float | None = None, wall_penalty: bool = False,
               controller_factor: float | None = None,
               layers_per_step: int | None = None,
               q_rad_env: float = 0.0, length: float | None = None) -> TradeCase:
    P_vent = p.P_vent if p_vent is None else p_vent
    cf = p.controller_factor if controller_factor is None else controller_factor
    g = tank(p, radius, length=length)
    A = g.surface_area
    s = saturated(fluid, p)
    R_foam = p.foam_thickness / (p.foam_k * A) if p.foam_thickness > 0.0 else 0.0
    pen = 0.0
    if wall_penalty:  # provisional register entries; off unless asked (PHASE2.md WP4)
        pen = L2.wall_pressure_penalty(P_vent, p.P_base, g.radius, g.length, p.sigma_allow,
                                       p.safety_factor, p.min_gauge, p.wall_density)
    # Insulation design-unit granularity (PHASE3.md WP2). Default: the register's
    # design_unit_layers (10). layers_per_step overrides it for a finer sweep; n_max
    # is scaled so the maximum physical blanket is unchanged.
    L = p.unit_layers if layers_per_step is None else int(layers_per_step)
    t_blanket = p.mli_blanket_thickness * L / p.mli_blanket_layers
    rho_A_blanket = L * p.mli_layer_areal_density
    n_max = max(1, round(180 * p.unit_layers / L))
    return TradeCase(h_fg=s["h_fg"], T_cold=s["T_sat"], T_hot=T_s, A=A,
                     G_strut=L1.strut_conductance(p.G_strut, g.radius, p.strut_r_ref,
                                                  p.strut_exponent),
                     t_blanket=t_blanket, k_eff=p.k_eff, R_foam=R_foam,
                     rho_A_blanket=rho_A_blanket, n_max=n_max,
                     R_wall=L2.R_wall_plane(p.wall_thickness, p.k_wall, A),
                     eta_carnot=p.eta_carnot[fluid], T_reject=p.T_reject,
                     s_pow=p.s_pow, s_rad=p.s_rad,
                     q_rad=L4.radiator_net_flux(p.eps_rad, p.T_rad, p.T_sink_rad, q_rad_env),
                     P_vent=P_vent, h_fg_vent=props.h_fg(fluid, P_vent), wall_penalty=pen,
                     controller_factor=cf, cooler_floor=p.cooler_floor,
                     eta_points=p.eta_points)


def pk2003_case(p: Params, fluid: str) -> TradeCase:
    """TradeCase under the Plachta & Kittel (2003) benchmark assumptions
    (PHASE3.md WP4), so our vented crossover can sit beside their reported hold
    times. Changes from the register, all from the pk2003 block:

      * a fixed MLI warm boundary T_env (243 K), used directly as T_hot in place
        of an orbit-derived surface temperature;
      * their reject temperature T_reject (273 K);
      * their controller factor (1.4);
      * their MLI flux degradation factor applied to k_eff, i.e. to the flux
        (not to sourced Lockheed coefficients).

    eta_carnot, specific masses and radiator temperature stay at the register
    value. The tank body is the one the benchmark crossover was read at
    (pk2003.geometry: a sphere, length = 0, by diameter) so the comparison is
    like-for-like; absent a geometry entry it falls back to the baseline tank.
    Raises KeyError if the register has no pk2003 block."""
    if not p.pk2003:
        raise KeyError("register has no pk2003 block (PHASE3.md WP4 benchmark)")
    pk = p.pk2003
    radius = length = None
    geom = pk.get("geometry", {}).get(fluid)
    if geom:
        radius = _v(geom["diameter_m"]) / 2.0
        length = 0.0 if geom.get("shape") == "sphere" else None
    c = trade_case(p, fluid, _v(pk["T_env"]), radius=radius, length=length,
                   controller_factor=_v(pk["controller_factor"]))
    return dataclasses.replace(c, k_eff=c.k_eff * _v(pk["mli_degradation"]),
                               T_reject=_v(pk["T_reject"]))

