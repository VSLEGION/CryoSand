"""Crossover map and difference map from a saved sweep (PHASE3.md WP6).

For each propellant, draws t* over radius x environment for every closure, plus a
difference map (homogeneous minus surface) showing where the well-mixed
assumption changes the answer. Bands are drawn as bands: each cell is annotated
with both edges (first-last days), not a single number. Flagged cells
(liquid-full, radiator-cannot-reject, or no finite crossover) are greyed with
their status.

Reads a sweep saved by scripts/sweep.py. Point --sweep at the .csv/.json, or give
a name to pick the newest runs/*_<name>.csv (default "map").

    python scripts/sweep.py --save map
    python scripts/crossover_map.py                      # newest runs/*_map.csv
    python scripts/crossover_map.py --definition report1 --pvent-bar 2.0
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
CLOSURE_ORDER = ["vented", "surface", "homogeneous"]


def _find_sweep(arg: str) -> Path:
    path = Path(arg)
    if path.exists():
        return path
    hits = sorted(RUNS.glob(f"*_{arg}.csv"))
    if not hits:
        sys.exit(f"no sweep found: pass --sweep <path> or save one with "
                 f"scripts/sweep.py --save {arg} (looked for runs/*_{arg}.csv)")
    return hits[-1]


def _grid(df, value_col):
    """2-D array value[radius, env] plus axis labels and a per-cell annotation."""
    radii = sorted(df["radius"].unique())
    envs = list(dict.fromkeys(df["env"]))               # preserve register order
    val = np.full((len(radii), len(envs)), np.nan)
    note = [["" for _ in envs] for _ in radii]
    for i, r in enumerate(radii):
        for j, en in enumerate(envs):
            cell = df[(df["radius"] == r) & (df["env"] == en)]
            if cell.empty:
                continue
            row = cell.iloc[0]
            val[i, j] = row[value_col] if np.isfinite(row.get(value_col, np.nan)) else np.nan
            note[i][j] = _annot(row)
    return val, radii, envs, note


def _annot(row) -> str:
    st = row["status"]
    if st in ("liquid_full", "radiator_cannot_reject"):
        return st.replace("_", "\n")
    if st == "active_from_start":
        return "active\nfrom 0"
    if st in ("passive_throughout", "closed_never_pays"):
        return "passive\nalways"
    a, z = row.get("first_days"), row.get("last_days")
    if a is None or (isinstance(a, float) and not np.isfinite(a)):
        return st
    if abs(a - z) < 0.05:
        return f"{a:.0f} d"
    return f"{a:.0f}–\n{z:.0f} d"


def _heat(ax, val, radii, envs, note, title, cmap="viridis", vmax=None):
    import matplotlib.pyplot as plt  # noqa: F401
    masked = np.ma.masked_invalid(val)
    im = ax.imshow(masked, origin="lower", aspect="auto", cmap=cmap, vmin=0, vmax=vmax)
    ax.set_xticks(range(len(envs)), envs, fontsize=7, rotation=20)
    ax.set_yticks(range(len(radii)), [f"{r:g}" for r in radii], fontsize=7)
    ax.set_ylabel("radius [m]", fontsize=7)
    ax.set_title(title, fontsize=8)
    for i in range(len(radii)):
        for j in range(len(envs)):
            ax.text(j, i, note[i][j], ha="center", va="center", fontsize=6,
                    color="white" if np.ma.is_masked(masked[i, j]) is False
                    and masked[i, j] > (vmax or np.nanmax(val)) * 0.5 else "black")
    ax.set_facecolor("0.8")                              # masked (flagged) cells show grey
    return im


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", default="map", help="sweep .csv/.json path or name (default 'map')")
    ap.add_argument("--definition", choices=["fair", "report1"], default="fair")
    ap.add_argument("--pvent-bar", type=float, default=3.0,
                    help="P_vent slice in bar (default 3.0)")
    ap.add_argument("--fill", type=float, default=0.90,
                    help="fill-fraction slice; the map axes are radius x environment (default 0.90)")
    ap.add_argument("--out", help="output PNG (default runs/crossover_map_<def>_<pvent>bar.png)")
    a = ap.parse_args(argv)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        sys.exit("matplotlib is required: pip install -r requirements.txt")

    path = _find_sweep(a.sweep)
    df = pd.read_csv(path)
    df = df[(df["definition"] == a.definition)
            & (np.isclose(df["p_vent_bar"], a.pvent_bar))
            & (np.isclose(df["fill"], a.fill))]
    if df.empty:
        sys.exit(f"no rows for definition={a.definition}, p_vent={a.pvent_bar} bar, "
                 f"fill={a.fill} in {path.name}")
    props = list(dict.fromkeys(df["propellant"]))

    # colour scale from finite first-edge crossovers across the figure
    finite = df["first_days"].to_numpy(dtype=float)
    vmax = float(np.nanpercentile(finite[np.isfinite(finite)], 95)) if np.isfinite(finite).any() else None

    ncol = len(CLOSURE_ORDER) + 1                        # closures + difference map
    fig, axes = plt.subplots(len(props), ncol, figsize=(3.2 * ncol, 2.8 * len(props)),
                             squeeze=False)
    im = None
    for pi, prop in enumerate(props):
        dp = df[df["propellant"] == prop]
        grids = {}
        for ci, clo in enumerate(CLOSURE_ORDER):
            val, radii, envs, note = _grid(dp[dp["closure"] == clo], "first_days")
            grids[clo] = val
            im = _heat(axes[pi][ci], val, radii, envs, note,
                       f"{prop} — {clo}", vmax=vmax)
        # difference map: homogeneous first edge minus surface first edge
        diff = grids["homogeneous"] - grids["surface"]
        _, radii, envs, _ = _grid(dp[dp["closure"] == "homogeneous"], "first_days")
        dnote = [[("" if not np.isfinite(diff[i, j]) else f"{diff[i, j]:+.0f}")
                  for j in range(len(envs))] for i in range(len(radii))]
        dmax = float(np.nanmax(np.abs(diff))) if np.isfinite(diff).any() else 1.0
        dim = axes[pi][-1].imshow(np.ma.masked_invalid(diff), origin="lower", aspect="auto",
                                  cmap="coolwarm", vmin=-dmax, vmax=dmax)
        axes[pi][-1].set_xticks(range(len(envs)), envs, fontsize=7, rotation=20)
        axes[pi][-1].set_yticks(range(len(radii)), [f"{r:g}" for r in radii], fontsize=7)
        axes[pi][-1].set_title(f"{prop} — hom − surf [d]", fontsize=8)
        axes[pi][-1].set_facecolor("0.8")
        for i in range(len(radii)):
            for j in range(len(envs)):
                axes[pi][-1].text(j, i, dnote[i][j], ha="center", va="center", fontsize=6)
        fig.colorbar(dim, ax=axes[pi][-1], fraction=0.046, pad=0.04)

    if im is not None:
        fig.colorbar(im, ax=axes[:, :-1].ravel().tolist(), fraction=0.02, pad=0.02,
                     label="first crossover edge [days]")
    fig.suptitle(f"Crossover map — {a.definition} definition, P_vent {a.pvent_bar:g} bar, "
                 f"fill {a.fill:g} (cells show first–last; grey = flagged)", fontsize=10)
    out = (Path(a.out) if a.out else
           RUNS / f"crossover_map_{a.definition}_{a.pvent_bar:g}bar_fill{a.fill:g}.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    print(f"Saved {out}")
    _report(df)


def _report(df) -> None:
    """Where closing pays, where the closure choice flips the architecture."""
    closed = df[df["closure"].isin(["surface", "homogeneous"])]
    pays = closed[closed["status"].isin(["single", "band", "active_from_start"])]
    print(f"\nCells where a cooled design pays (finite/zero crossover): "
          f"{len(pays)} of {len(closed)} closed rows.")
    flipped = 0
    for (prop, env, r, pv), g in df.groupby(["propellant", "env", "radius", "p_vent_bar"]):
        s = g[g["closure"] == "surface"]["status"].values
        h = g[g["closure"] == "homogeneous"]["status"].values
        if len(s) and len(h) and (s[0] != h[0]):
            flipped += 1
    print(f"Cells where surface vs homogeneous give a different status: {flipped}.")


if __name__ == "__main__":
    main()
