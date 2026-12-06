"""Load and classify experimental validation data (PHASE3.md WP5).

The code never invents data points. Every dataset is a file the owner digitizes
into ``data/validation/`` with a figure/table citation; this module only reads
those files and classifies measurements against the model's own bounds. When no
file is present the caller reports "no data" and moves on -- a validation step is
a finding, never a silent pass.

File format
-----------
``data/validation/<name>.yaml`` carries the metadata and names its ``kind``:

  kind: pressure | flux | boiloff
  fluid: Hydrogen
  citation: "Author (year), Fig. N"        # required; the provenance of the data

  # pressure (closed-tank self-pressurisation history); points in <name>.csv
  geometry: {radius_m: 1.0, length_m: 3.0}
  fill: 0.9
  P0_Pa: 101325.0
  heat_input_W: 40.0                        # OR heat_flux_W_m2: 2.5
  heating: "uniform wall"                   # configuration note
  # <name>.csv columns: time_s, P_Pa

  # flux (steady MLI boundary-flux points); points in <name>.csv
  cold_boundary_K: 20.3
  blanket_thickness_m: 0.0254
  # <name>.csv columns: T_warm_K, flux_W_m2

  # boiloff (steady vented boil-off at a measured heat input)
  geometry: {radius_m: 1.0, length_m: 3.0}
  fill: 0.9
  heat_input_W: 40.0
  measured_boiloff_kg_s: 1.0e-4             # OR measured_boiloff_kg_day: 8.64
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from cryosand.core.types import TankGeometry

VALIDATION_DIR = Path(__file__).resolve().parents[1] / "data" / "validation"
KINDS = ("pressure", "flux", "boiloff")
_WALL_THICKNESS = 0.002          # m, nominal; irrelevant to the ullage bounds


@dataclass(frozen=True)
class Dataset:
    """One validation dataset. `points` holds the CSV columns by name (empty for
    boiloff). Numeric metadata is coerced to float on load so a typo fails here,
    not deep in the physics."""
    name: str
    kind: str
    fluid: str
    citation: str
    meta: dict
    points: dict[str, list[float]] = field(default_factory=dict)

    # -- pressure / boiloff geometry -----------------------------------------
    @property
    def geometry(self) -> TankGeometry:
        g = self.meta["geometry"]
        return TankGeometry(float(g["radius_m"]), float(g["length_m"]),
                            _WALL_THICKNESS, "Al6061", float(self.meta["fill"]))

    def heat_input_W(self, area: float | None = None) -> float:
        """Net heat into the fluid [W]: an explicit heat_input_W, or a flux times
        the tank surface area (area required then)."""
        if "heat_input_W" in self.meta:
            return float(self.meta["heat_input_W"])
        if "heat_flux_W_m2" in self.meta:
            if area is None:
                raise ValueError(f"{self.name}: heat given as a flux; pass the surface area")
            return float(self.meta["heat_flux_W_m2"]) * area
        raise KeyError(f"{self.name}: no heat_input_W or heat_flux_W_m2")

    @property
    def measured_boiloff_kg_s(self) -> float:
        if "measured_boiloff_kg_s" in self.meta:
            return float(self.meta["measured_boiloff_kg_s"])
        if "measured_boiloff_kg_day" in self.meta:
            return float(self.meta["measured_boiloff_kg_day"]) / 86400.0
        raise KeyError(f"{self.name}: no measured_boiloff_kg_s or _kg_day")


def _read_csv(path: Path) -> dict[str, list[float]]:
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        cols: dict[str, list[float]] = {name: [] for name in (reader.fieldnames or [])}
        for row in reader:
            for name, val in row.items():
                cols[name].append(float(val))
    return cols


def load_dataset(name: str, directory: Path | None = None) -> Dataset:
    """Load one dataset by base name. Raises FileNotFoundError if its YAML is
    absent and KeyError if a required field is missing."""
    directory = directory or VALIDATION_DIR
    yml = directory / f"{name}.yaml"
    if not yml.exists():
        raise FileNotFoundError(yml)
    meta = yaml.safe_load(yml.read_text())
    kind = meta.get("kind")
    if kind not in KINDS:
        raise KeyError(f"{name}: kind must be one of {KINDS}, got {kind!r}")
    for required in ("fluid", "citation"):
        if not meta.get(required):
            raise KeyError(f"{name}: missing required field {required!r}")
    points: dict[str, list[float]] = {}
    csv_path = directory / f"{name}.csv"
    if csv_path.exists():
        points = _read_csv(csv_path)
    elif kind in ("pressure", "flux"):
        raise FileNotFoundError(f"{csv_path} (a {kind} dataset needs its data points)")
    return Dataset(name=name, kind=kind, fluid=meta["fluid"],
                   citation=meta["citation"], meta=meta, points=points)


def list_datasets(kind: str | None = None, directory: Path | None = None) -> list[str]:
    """Base names of the datasets present, optionally filtered by kind. Empty
    (never an error) when the directory is absent -- the owner has supplied none."""
    directory = directory or VALIDATION_DIR
    if not directory.is_dir():
        return []
    names = []
    for yml in sorted(directory.glob("*.yaml")):
        try:
            meta = yaml.safe_load(yml.read_text())
        except yaml.YAMLError:
            continue
        if kind is None or (isinstance(meta, dict) and meta.get("kind") == kind):
            names.append(yml.stem)
    return names


# ------------------------------------------------- bound classification ---
#: Per-point positions relative to the two closed-tank bounds. The slow bound is
#: the homogeneous history (energy spread over the whole tank, lowest dP/dt); the
#: fast bound is the two-zone history at its smallest surface fraction (energy in
#: a thin layer, highest dP/dt). A real self-pressurisation should sit between.
BELOW_SLOW = "below_slow"        # rises slower than homogeneous (unphysical / heat loss)
INSIDE = "inside"                # between the bounds, as expected
ABOVE_FAST = "above_fast"        # rises faster than the thinnest-layer two-zone bound


def classify(P_data, P_slow, P_fast, rel_tol: float = 1e-3) -> list[str]:
    """Label each measured pressure against the slow (homogeneous) and fast
    (thinnest two-zone) bounds. Points within rel_tol of a bound count as inside
    (on the edge), so a history built from a bound is never flagged as outside it."""
    labels = []
    for p, lo, hi in zip(P_data, P_slow, P_fast):
        if p < lo * (1.0 - rel_tol):
            labels.append(BELOW_SLOW)
        elif p > hi * (1.0 + rel_tol):
            labels.append(ABOVE_FAST)
        else:
            labels.append(INSIDE)
    return labels


def on_slow_bound(P_data, P_slow, rel_tol: float = 1e-3) -> bool:
    """True if every point lies on the slow bound within rel_tol (the synthetic
    self-test: a history built from the homogeneous bound must land on it)."""
    return all(abs(p - lo) <= rel_tol * lo for p, lo in zip(P_data, P_slow))


# ------------------------------------------------- MHTB boundary flux (a) ---
def mli_flux_gap(ds: Dataset) -> dict:
    """Constant-k_eff prediction vs measured MLI boundary flux (PHASE3.md WP5,
    MHTB check a). Calibrate one effective conductivity to the lowest-temperature
    point, then predict the rest; a constant k_eff makes flux rise in proportion
    to ΔT, so the gap at the warmer boundary exposes the temperature trend it
    misses. Pure: flux = k_eff * ΔT / thickness. Returns the per-point gaps and
    the ratio comparison (measured flux ratio vs ΔT ratio)."""
    if ds.kind != "flux":
        raise ValueError(f"{ds.name}: not a flux dataset")
    cold = float(ds.meta["cold_boundary_K"])
    thick = float(ds.meta["blanket_thickness_m"])
    pairs = sorted(zip(ds.points["T_warm_K"], ds.points["flux_W_m2"]))
    if len(pairs) < 2:
        raise ValueError(f"{ds.name}: need at least two boundary temperatures")
    (T_lo, q_lo), (T_hi, q_hi) = pairs[0], pairs[-1]
    k_cal = q_lo * thick / (T_lo - cold)              # constant k_eff fit to the coldest point
    rows = []
    for T_w, q_meas in pairs:
        q_pred = k_cal * (T_w - cold) / thick
        rows.append(dict(T_warm_K=T_w, flux_measured=q_meas, flux_const_keff=q_pred,
                         gap_frac=(q_meas - q_pred) / q_pred))
    dT_ratio = (T_hi - cold) / (T_lo - cold)
    q_ratio = q_hi / q_lo
    return dict(k_eff_fit=k_cal, cold_K=cold, thickness_m=thick, points=rows,
                dT_ratio=dT_ratio, flux_ratio=q_ratio, trend_miss=q_ratio / dT_ratio,
                citation=ds.citation)
