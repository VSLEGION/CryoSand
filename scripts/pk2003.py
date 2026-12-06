"""Plachta & Kittel (2003) benchmark (PHASE3.md WP4).

Report 2 left a 4-5x gap open between our crossover times for LO2/LCH4 and the
hold times Plachta & Kittel report. This runs our model under their assumptions
(a fixed 243 K MLI warm boundary, 273 K reject, controller factor 1.4, and their
MLI flux degradation applied to k_eff) and prints our vented crossover beside
their reported values, so the gap can be explained rather than left open.

The preset lives in the pk2003 block of data/parameters.yaml; every figure there
is provisional and must be checked against the paper before Report 3 cites it.

    python scripts/pk2003.py
    python scripts/pk2003.py --save pk2003_benchmark
"""
from __future__ import annotations

import argparse
import importlib.util
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import scenario as S  # noqa: E402
from cryosand import trade as T  # noqa: E402
from cryosand.core import constants as C  # noqa: E402
from cryosand.core import properties as props  # noqa: E402
from cryosand.core.types import Design, UllageClosure  # noqa: E402

DAY = C.SECONDS_PER_DAY
FLUIDS = ("Hydrogen", "Oxygen", "Methane")


def _run_case_module():
    spec = importlib.util.spec_from_file_location("run_case", ROOT / "scripts" / "run_case.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    return rc


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", help="parameter register YAML (default data/parameters.yaml)")
    ap.add_argument("--save", metavar="NAME", help="save to runs/<timestamp>_NAME.json/.csv")
    a = ap.parse_args(argv)

    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    p = S.load_params(a.register)
    if not p.pk2003:
        sys.exit("register has no pk2003 block (PHASE3.md WP4 benchmark)")
    pk = p.pk2003
    ref = pk.get("reference_days", {})

    print("\nPlachta & Kittel (2003) benchmark -- our vented crossover under their assumptions")
    print("  T_env {:.0f} K   T_reject {:.0f} K   controller x{:.1f}   MLI degradation x{:.1f}".format(
        S._v(pk["T_env"]), S._v(pk["T_reject"]), S._v(pk["controller_factor"]),
        S._v(pk["mli_degradation"])))
    print("  (reference hold times are approximate and must be verified against the paper)\n")
    print(f"  {'fluid':10s}{'our vented t* [d]':>20s}{'P&K reported [d]':>20s}{'ratio':>10s}")

    rows = []
    for fluid in FLUIDS:
        c = S.pk2003_case(p, fluid)
        t_star = T.t_crossover(c, UllageClosure.VENTED, 0.0, (Design.ZBO,))
        t_days = t_star / DAY if math.isfinite(t_star) else math.inf
        r = float(ref.get(fluid)) if ref.get(fluid) is not None else None
        ratio = (t_days / r) if (r and math.isfinite(t_days)) else math.nan
        t_show = f"{t_days:.1f}" if math.isfinite(t_days) else "never"
        r_show = f"{r:.0f}" if r is not None else "n/a"
        ratio_show = f"{ratio:.2f}x" if math.isfinite(ratio) else "n/a"
        print(f"  {fluid:10s}{t_show:>20s}{r_show:>20s}{ratio_show:>10s}")
        rows.append(dict(fluid=fluid, our_vented_t_star_days=t_days,
                         pk_reference_days=r, ratio=ratio,
                         Q_leak_passive_W=T.Q_leak(c, T.best_passive(c, t_star if math.isfinite(t_star)
                                                                     else 30 * DAY,
                                                                     UllageClosure.VENTED, 0.0)[1]),
                         T_cold=c.T_cold, T_hot=c.T_hot, T_reject=c.T_reject, k_eff=c.k_eff))

    print("\nReported either way (PHASE3.md WP4): the table above is the explanation of the gap,")
    print("whatever it shows. Record the reading in runs/LOG.md.")

    if a.save:
        rc = _run_case_module()
        meta = dict(rc.provenance(p), tool="pk2003.py",
                    pk2003=dict(T_env=S._v(pk["T_env"]), T_reject=S._v(pk["T_reject"]),
                                controller_factor=S._v(pk["controller_factor"]),
                                mli_degradation=S._v(pk["mli_degradation"])))
        stem = rc.save(a.save, meta, rows)
        print(f"\nSaved {stem.name}.json and .csv in runs/.")


if __name__ == "__main__":
    main()
