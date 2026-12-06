# Validation data (owner-supplied)

The validation checks (PHASE3.md WP5) read **only** the files in this directory.
The code never invents a data point. Until a dataset is dropped in here, its
check reports "no data" and the session moves on.

Each dataset is a `<name>.yaml` (metadata + citation) and, for `pressure` and
`flux` kinds, a `<name>.csv` with the digitized points. Cite the exact figure or
table every value is read from.

## `pressure` — closed-tank self-pressurisation history

```yaml
kind: pressure
fluid: Hydrogen                 # Hydrogen | Oxygen | Methane
citation: "Van Dresar & Lin (1992), NASA TM-105411, Fig. 7"
geometry: {radius_m: 1.0, length_m: 3.0}
fill: 0.9
P0_Pa: 101325.0
heat_input_W: 40.0              # OR heat_flux_W_m2: 2.5
heating: "uniform wall"
```
`<name>.csv`: columns `time_s, P_Pa`.

Checked by `scripts/bracket_check.py`: the digitized history is plotted over the
homogeneous (slow) and two-zone (fast, at the conduction anchor and over an f
band) pressure bounds, with a table of how many points fall inside / above the
fast bound / below the slow bound. If the data rises faster than the two-zone
bound at its smallest f, that is reported — f is never tuned to hide it.

## `flux` — steady MLI boundary heat flux

```yaml
kind: flux
fluid: Hydrogen
citation: "Martin & Hastings (2001), NASA TM-2001-211089, Table/Fig N"
cold_boundary_K: 20.3
blanket_thickness_m: 0.0254
```
`<name>.csv`: columns `T_warm_K, flux_W_m2`.

Checked against the constant-`k_eff` prediction. Constant `k_eff` is expected to
miss the temperature trend (flux should rise faster than ΔT); the gap is recorded.

## `boiloff` — steady vented boil-off at a measured heat input

```yaml
kind: boiloff
fluid: Hydrogen
citation: "..."
geometry: {radius_m: 1.0, length_m: 3.0}
fill: 0.9
heat_input_W: 40.0
measured_boiloff_kg_s: 1.0e-4   # OR measured_boiloff_kg_day: 8.64
```
No CSV. Un-skips `test_boiloff_published` (model boil-off from the measured heat
input vs the measured boil-off, within 10 %).

## Datasets to digitize (§8)

- Aydelott, Lin, Van Dresar self-pressurisation histories → `pressure`
- MHTB boundary heat flux (164 K and 305 K warm boundaries) → `flux`
- MHTB boil-off at the measured heat input → `boiloff`
