"""Gate C: the publication check for Report 3 outputs (PHASE3.md WP8).

Report numbers may only be written from a *clean, committed* tree whose
crossover-driving parameters are either sourced or provisional with a range (so
the sweep brackets them). This module holds that rule as a pure, importable
function so both ``scripts/make_figures.py`` and the tests use the same logic.

``make_figures.py`` calls :func:`gate_c_problems`; a non-empty list means refuse
to write, unless the user passes ``--draft`` (which stamps a watermark instead).

t*-driving parameters
---------------------
:data:`T_STAR_DRIVERS` is the set of register entries that move the crossover at
the Report 2 baseline configuration (wall penalty, foam, capacity-dependent eta
and radiator environmental load all off). It is exactly the baseline trade
inputs: the heat-leak terms (MLI conductivity and thickness, strut conductance),
the insulation areal density, and the cooler/power/radiator terms. The
off-by-default option parameters are *not* drivers at baseline -- they match
``sensitivity.INERT_AT_BASELINE`` -- so they do not gate the baseline report.
"""
from __future__ import annotations

from cryosand.register import Entry

#: Register entries (dotted names, as ``register.load_register`` keys them) that
#: drive the crossover t* at the Report 2 baseline. Sourcing or ranging every one
#: is Gate B; Gate C refuses to publish while any is provisional without a range.
T_STAR_DRIVERS = frozenset({
    # heat leak into the tank
    "mli.blanket.k_eff",
    "mli.blanket.thickness",
    "mli.per_layer_areal_density",
    "struts.conductance",
    # cryocooler / power / radiator (set the active-design mass)
    "cryocooler.eta_carnot.Hydrogen",
    "cryocooler.eta_carnot.Methane",
    "cryocooler.eta_carnot.Oxygen",
    "cryocooler.T_reject",
    "cryocooler.controller_factor",
    "cryocooler.floor_mass",
    "power_system.specific_mass",
    "radiator.areal_density",
    "radiator.emissivity",
    "radiator.T_radiator",
})


def provisional_without_range(entries: dict[str, Entry]) -> list[str]:
    """The t*-driving entries that are provisional and carry no range, i.e. the
    ones Gate B has not yet closed. One dotted name per entry, sorted."""
    bad = [name for name in T_STAR_DRIVERS
           if (e := entries.get(name)) is not None
           and e.status == "provisional" and not e.has_range]
    return sorted(bad)


def gate_c_problems(git_dirty: bool, entries: dict[str, Entry]) -> list[str]:
    """Reasons Report 3 outputs may not be written (empty == clear to publish).

    Refuse when the tree is dirty, or when any t*-driving parameter is still
    provisional without a range (PHASE3.md Gate C). The caller overrides this
    only with ``--draft``, which watermarks the outputs instead of blocking."""
    problems: list[str] = []
    if git_dirty:
        problems.append("git tree is dirty: commit before writing report outputs "
                        "(PHASE3.md Gate C needs git_dirty = false)")
    for name in provisional_without_range(entries):
        problems.append(f"{name} drives t* but is provisional without a range "
                        "(source it, or add range: [lo, hi] for the sensitivity band)")
    return problems
