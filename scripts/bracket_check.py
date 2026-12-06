"""Bracket each measured self-pressurisation history with the model's bounds
(PHASE3.md WP5). A finding, not a pass/fail test.

For every `pressure` dataset in data/validation/ this plots the digitized P(t)
over the homogeneous (slow) and two-zone (fast) bounds -- the fast bound at a
range of surface fractions f, from the conduction anchor down to a small f -- and
tabulates how many points fall inside the bounds, above the thinnest-layer fast
bound, or below the slow bound, with the first time each happens.

If the data rises faster than the two-zone bound at its smallest f, that is
reported. f is never tuned to make the data fit.

No datasets -> "no data", exit 0. The owner supplies the files (see
data/validation/README.md); the code invents nothing.

    python scripts/bracket_check.py
    python scripts/bracket_check.py --f-min 1e-3 --save bracket
"""
from __future__ import annotations

import argparse
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryosand import bracket as B  # noqa: E402
from cryosand import scenario as S  # noqa: E402
from cryosand import validation as V  # noqa: E402
from cryosand.core import properties as props  # noqa: E402

DAY = 86400.0


def _run_case_module():
    spec = importlib.util.spec_from_file_location("run_case", ROOT / "scripts" / "run_case.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    return rc


def check_dataset(ds: V.Dataset, f_min: float, n_band: int) -> dict:
    """Classify one pressure dataset against the bounds (cryosand.bracket)."""
    return B.check_dataset(ds, f_min, n_band)


def plot_dataset(ds: V.Dataset, f_min: float, n_band: int, out: Path) -> Path | None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    t = np.array(ds.points["time_s"])
    P = np.array(ds.points["P_Pa"])
    P_max = float(P.max())
    tg = np.linspace(float(t.min()), float(t.max()), 200)
    f_band = B.f_band(ds, f_min, n_band, P_max)
    slow, two_zone, _ = B.bounds(ds, tg, f_band, P_max)

    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    ax.fill_between(tg / DAY, slow / 1e5,
                    (two_zone[f_band[0]] if two_zone[f_band[0]] is not None else slow) / 1e5,
                    color="0.85", label="between bounds")
    ax.plot(tg / DAY, slow / 1e5, "C0-", lw=1.5, label="homogeneous (slow)")
    for f in f_band:
        if two_zone[f] is not None:
            style = "C3-" if f == f_band[0] else "C3:"
            lbl = f"two-zone f={f:.1e} (fast)" if f == f_band[0] else None
            ax.plot(tg / DAY, two_zone[f] / 1e5, style, lw=1.0, alpha=0.8, label=lbl)
    ax.plot(t / DAY, P / 1e5, "k.", ms=6, label=f"data ({ds.citation})")
    ax.set_xlabel("time [days]")
    ax.set_ylabel("pressure [bar]")
    ax.set_title(f"{ds.name}: {ds.fluid} self-pressurisation vs bounds")
    ax.legend(fontsize=7)
    fig.tight_layout()
    path = out / f"bracket_{ds.name}.png"
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--f-min", type=float, default=1.0e-3,
                    help="smallest surface fraction for the fast bound (default 1e-3)")
    ap.add_argument("--n-band", type=int, default=5, help="f values from f-min to the anchor (default 5)")
    ap.add_argument("--no-plot", action="store_true", help="skip the PNG plots")
    ap.add_argument("--save", metavar="NAME", help="save the table to runs/<timestamp>_NAME.json/.csv")
    a = ap.parse_args(argv)

    if not props.coolprop_available():
        sys.exit("CoolProp is required: pip install -r requirements.txt")
    names = V.list_datasets("pressure")
    if not names:
        print("No pressure datasets in data/validation/ -- no data, nothing to bracket.")
        print("See data/validation/README.md for the file format (§8: owner digitizes the data).")
        return

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    rows = []
    for name in names:
        ds = V.load_dataset(name)
        r = check_dataset(ds, a.f_min, a.n_band)
        c = r["counts"]
        print(f"\n{name}  ({ds.fluid}, {r['n_points']} pts, Q={r['Q_W']:.2f} W, "
              f"P {r['P0_Pa'] / 1e5:.2f}->{r['P_max_Pa'] / 1e5:.2f} bar, "
              f"anchor f={r['anchor_f'] if r['anchor_f'] else 'n/a'})")
        print(f"  cite: {ds.citation}")
        print(f"  inside {c[V.INSIDE]}   above fast bound {c[V.ABOVE_FAST]}   "
              f"below slow bound {c[V.BELOW_SLOW]}")
        if r["first_above_fast_s"] is not None:
            print(f"  FASTER than the thinnest-layer (f={r['f_min']:.1e}) two-zone bound "
                  f"from t = {r['first_above_fast_s'] / DAY:.2f} d -- reported, f not tuned.")
        if r["first_below_slow_s"] is not None:
            print(f"  below the homogeneous bound from t = {r['first_below_slow_s'] / DAY:.2f} d "
                  f"(slower than well-mixed: heat loss or a leak in the test).")
        if not a.no_plot:
            png = plot_dataset(ds, a.f_min, a.n_band, runs)
            if png:
                print(f"  plot: runs/{png.name}")
        rows.append({k: (v if not isinstance(v, dict) else None) for k, v in r.items()}
                    | {f"n_{k}": v for k, v in c.items()})

    if a.save:
        rc = _run_case_module()
        meta = dict(rc.provenance(S.load_params()), tool="bracket_check.py",
                    datasets=names, f_min=a.f_min, n_band=a.n_band)
        keys = list(dict.fromkeys(k for r in rows for k in r))
        rows = [{k: r.get(k) for k in keys} for r in rows]
        stem = rc.save(a.save, meta, rows)
        print(f"\nSaved {stem.name}.json and .csv in runs/.")


if __name__ == "__main__":
    main()
