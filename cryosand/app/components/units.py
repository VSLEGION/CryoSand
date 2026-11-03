"""SI <-> display unit conversions for the app.

Physics stays SI everywhere (PROJECT.md s.3); this is the only place display
units (days, bar, kg/day, US customary) appear.
"""
from __future__ import annotations

DAY = 86400.0
BAR = 1.0e5
KG_PER_LB = 0.45359237
M_PER_FT = 0.3048


def days(seconds: float) -> float:
    return seconds / DAY


def bar(pascal: float) -> float:
    return pascal / BAR


def kg_per_day(kg_per_s: float) -> float:
    return kg_per_s * DAY


def mass(kg: float, system: str) -> float:
    return kg / KG_PER_LB if system == "US" else kg


def mass_unit(system: str) -> str:
    return "lb" if system == "US" else "kg"


def length(m: float, system: str) -> float:
    return m / M_PER_FT if system == "US" else m


def length_unit(system: str) -> str:
    return "ft" if system == "US" else "m"


def area(m2: float, system: str) -> float:
    return m2 / (M_PER_FT ** 2) if system == "US" else m2


def area_unit(system: str) -> str:
    return "ft^2" if system == "US" else "m^2"
