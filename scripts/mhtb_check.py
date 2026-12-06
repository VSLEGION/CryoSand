"""MHTB validation checks (PHASE3.md WP5). Findings, not pass/fail tests.

(a) Boundary heat flux: the constant-k_eff prediction vs the measured MLI flux at
    each warm boundary. Constant k_eff makes flux rise in proportion to ΔT, so the
    gap at the warmer boundary records the temperature trend it misses.
(b) Boil-off: the model boil-off from the measured heat input vs the measured
    boil-off (the quantity behind test_boiloff_published).

Reads only data/validation/ (see its README). No datasets of a kind -> that
check prints "no data" and the session moves on. The code invents nothing.

    python scripts/mhtb_check.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import validation as V  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.layers import l3_ullage as L3  # noqa: E402

DAY = 86400.0


def flux_report() -> None:
    names = V.list_datasets("flux")
    if not names:
        print("\n(a) Boundary heat flux: no flux datasets -- no data.")
        return
    for name in names:
        ds = V.load_dataset(name)
        g = V.mli_flux_gap(ds)
        print(f"\n(a) Boundary heat flux -- {name} ({ds.fluid}); cite: {ds.citation}")
        print(f"    constant k_eff fit to the coldest point = {g['k_eff_fit']:.3e} W/(m K), "
              f"cold boundary {g['cold_K']:.1f} K, blanket {g['thickness_m'] * 1e3:.1f} mm")
        print(f"    {'T_warm [K]':>12s}{'measured':>14s}{'const k_eff':>14s}{'gap':>10s}")
        for r in g["points"]:
            print(f"    {r['T_warm_K']:>12.1f}{r['flux_measured']:>14.3f}"
                  f"{r['flux_const_keff']:>14.3f}{r['gap_frac'] * 100:>9.1f}%")
        print(f"    flux ratio {g['flux_ratio']:.2f} vs ΔT ratio {g['dT_ratio']:.2f} "
              f"-> constant k_eff misses the trend by {(g['trend_miss'] - 1) * 100:+.0f}% "
              f"(k_eff rises with temperature; known trap, PROJECT.md s.9).")


def boiloff_report() -> None:
    names = V.list_datasets("boiloff")
    if not names:
        print("\n(b) Boil-off: no boiloff datasets -- no data.")
        return
    for name in names:
        ds = V.load_dataset(name)
        Q = ds.heat_input_W(ds.geometry.surface_area)
        h_fg = props.h_fg(ds.fluid, float(ds.meta.get("P0_Pa", 101325.0)))
        mdot_model = L3.boiloff_rate_vented(Q, h_fg)
        meas = ds.measured_boiloff_kg_s
        err = (mdot_model - meas) / meas
        print(f"\n(b) Boil-off -- {name} ({ds.fluid}); cite: {ds.citation}")
        print(f"    Q {Q:.2f} W, h_fg {h_fg / 1e3:.1f} kJ/kg")
        print(f"    model {mdot_model * DAY:.3f} kg/day vs measured {meas * DAY:.3f} kg/day "
              f"({err * 100:+.1f}%)")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.parse_args(argv)
    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    flux_report()
    boiloff_report()
    print("\nRecord the reading in runs/LOG.md.")


if __name__ == "__main__":
    main()
