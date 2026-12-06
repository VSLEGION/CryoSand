"""Typed, validated view of the parameter register (PHASE3.md WP4).

data/parameters.yaml is the single place parameter values live. This module
reads it into a canonical, uniform schema so a test can enforce that every
numeric parameter is complete and, when it is not yet sourced, carries a range
that brackets its value. It makes no physics decisions and never calls CoolProp.

An *entry* is any mapping inside a physics section that carries a numeric
``value``. The scenario sections (``baseline``, ``environments``) are
configuration, not tunable parameters, and non-numeric records such as the
cooler-mass ``form`` or the empty ``eta_vs_Q`` table are not entries. Every
entry is normalised to seven fields::

    name  value  low  high  unit  source  status  note

``low``/``high`` come from the entry's ``range: [lo, hi]``; a fixed value with
no range has ``low == high == value``. ``status`` is one of
``sourced | provisional | assumption``.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

REGISTER = Path(__file__).resolve().parents[1] / "data" / "parameters.yaml"

#: Scenario sections that configure a run rather than hold tunable parameters.
NON_PARAMETER_SECTIONS = frozenset({"baseline", "environments"})

#: Allowed provenance states. ``assumption`` is a deliberate modelling choice
#: (e.g. a baseline of zero); ``provisional`` is a placeholder awaiting a source.
STATUS = frozenset({"sourced", "provisional", "assumption"})


@dataclass(frozen=True)
class Entry:
    """One numeric register parameter, every field present. SI units."""
    name: str
    value: float
    low: float
    high: float
    unit: str
    source: str
    status: str
    note: str

    @property
    def has_range(self) -> bool:
        """True when the entry spans a real interval (low < high)."""
        return self.high > self.low


def _looks_numeric(v) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):                       # PyYAML may read e.g. 3.0e5 as a string
        try:
            float(v)
            return True
        except ValueError:
            return False
    return False


def _is_entry(node) -> bool:
    return isinstance(node, dict) and _looks_numeric(node.get("value"))


def _entry(name: str, node: dict) -> Entry:
    value = float(node["value"])
    rng = node.get("range")
    if rng is not None:
        low, high = float(rng[0]), float(rng[1])
    else:
        low = high = value                       # a fixed value brackets itself
    return Entry(name=name, value=value, low=low, high=high,
                 unit=str(node.get("unit", "")), source=str(node.get("source", "")),
                 status=str(node.get("status", "")), note=str(node.get("note", "")))


def _walk(prefix: str, node: dict, out: dict[str, Entry]) -> None:
    for key, child in node.items():
        name = f"{prefix}.{key}" if prefix else key
        if _is_entry(child):
            out[name] = _entry(name, child)
        elif isinstance(child, dict):
            _walk(name, child, out)


def load_register(path: str | Path | None = None) -> dict[str, Entry]:
    """Every numeric parameter entry in the register, keyed by dotted name
    (e.g. ``cryocooler.eta_carnot.Hydrogen``). Order follows the file."""
    path = Path(path) if path else REGISTER
    data = yaml.safe_load(Path(path).read_text())
    out: dict[str, Entry] = {}
    for section, node in data.items():
        if section in NON_PARAMETER_SECTIONS or not isinstance(node, dict):
            continue
        _walk(section, node, out)
    return out


def schema_problems(entries: dict[str, Entry]) -> list[str]:
    """Schema violations, one string each (empty list == valid). Enforces: a
    recognised status; low <= high; and, for anything not yet sourced,
    low <= value <= high so the sweep range actually brackets the value."""
    problems: list[str] = []
    for name, e in entries.items():
        if e.status not in STATUS:
            problems.append(f"{name}: status {e.status!r} not in {sorted(STATUS)}")
        if e.low > e.high:
            problems.append(f"{name}: low {e.low} > high {e.high}")
        if e.status != "sourced" and not (e.low <= e.value <= e.high):
            problems.append(f"{name}: value {e.value} outside range [{e.low}, {e.high}]")
    return problems
