"""Gate C publication check (PHASE3.md WP8). Pure: no CoolProp, no git."""
from __future__ import annotations

from cryosand import gate
from cryosand.register import Entry, load_register


def _entry(name, value, low, high, status):
    return Entry(name=name, value=value, low=low, high=high, unit="", source="",
                 status=status, note="")


def _clean_drivers():
    """Every t*-driver present and either sourced or ranged (Gate B closed)."""
    return {name: _entry(name, 1.0, 0.5, 2.0, "provisional") for name in gate.T_STAR_DRIVERS}


def test_drivers_exist_in_register():
    """Guard against a typo or a renamed register key drifting from the gate set."""
    entries = load_register()
    missing = sorted(n for n in gate.T_STAR_DRIVERS if n not in entries)
    assert not missing, f"T_STAR_DRIVERS not in register: {missing}"


def test_clean_committed_tree_with_ranged_drivers_publishes():
    assert gate.gate_c_problems(False, _clean_drivers()) == []


def test_dirty_tree_is_refused():
    problems = gate.gate_c_problems(True, _clean_drivers())
    assert len(problems) == 1 and "dirty" in problems[0]


def test_sourced_driver_without_range_is_fine():
    """A fixed, sourced value brackets itself (low == high); only *provisional*
    drivers need a range."""
    entries = _clean_drivers()
    entries["mli.blanket.k_eff"] = _entry("mli.blanket.k_eff", 3e-5, 3e-5, 3e-5, "sourced")
    assert gate.gate_c_problems(False, entries) == []


def test_provisional_driver_without_range_blocks():
    entries = _clean_drivers()
    entries["mli.blanket.k_eff"] = _entry("mli.blanket.k_eff", 3e-5, 3e-5, 3e-5, "provisional")
    problems = gate.gate_c_problems(False, entries)
    assert any("mli.blanket.k_eff" in p for p in problems)
    assert gate.provisional_without_range(entries) == ["mli.blanket.k_eff"]


def test_non_driver_provisional_without_range_is_ignored():
    """A provisional, unranged parameter that is *not* a baseline t*-driver (e.g.
    an off-by-default wall option) does not gate the baseline report."""
    entries = _clean_drivers()
    entries["tank_structure.P_base"] = _entry("tank_structure.P_base", 2e5, 2e5, 2e5, "provisional")
    assert gate.gate_c_problems(False, entries) == []


def test_real_register_drivers_are_ranged_or_sourced():
    """Gate B closed: every baseline t*-driver in the real register is now either
    sourced or provisional-with-range, so the driver side of Gate C is clean. The
    only remaining Gate C blocker is a dirty tree, which --draft (in make_figures)
    does not touch."""
    entries = load_register()
    assert gate.provisional_without_range(entries) == []
    assert gate.gate_c_problems(False, entries) == []
    assert gate.gate_c_problems(True, entries) == [
        p for p in gate.gate_c_problems(True, entries) if "dirty" in p]
