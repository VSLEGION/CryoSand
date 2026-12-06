# CryoSand — Phase 3 Results Package

Generated **2026-12-06** from the Phase 3 code at branch `phase3-wp8`.
Fluid properties: **CoolProp**. Python 3.13.6, pytest 9.0.2.

This folder is a self-contained snapshot of every headline number, figure, and
generated table the third written report needs. It was produced by running the
full test suite and `scripts/make_figures.py`; the canonical machine-readable
source is [`results.json`](results.json), and every figure referenced below is in
[`figures/`](figures/).

> **Draft status.** Numbers here were generated with `make_figures.py --draft`
> because the working tree is uncommitted (Gate C needs a clean tree). The physics
> is final; only the DRAFT watermark on the figures is provisional. See
> [§11 Publication gates](#11-publication-gates).

---

## 1. Baseline configuration

All headline numbers use this configuration unless stated otherwise.

| Quantity | Value |
|---|---|
| Tank radius `r` | 2.0 m |
| Tank volume `V` | 71.21 m³ |
| Wetted/surface area `A` | 87.96 m² |
| Fill fraction | 0.90 (liquid volume / tank volume) |
| Storage pressure | 101 325 Pa (1 atm) |
| Vent set point `P_vent` | 300 000 Pa (3 bar) |
| Design unit | 10 MLI layers per sub-blanket |
| Baseline environment | LEO 400 km (warm boundary `T_s` = 259.0 K) |

### Environments

| Environment | Absorbed flux `q_abs` (W/m²) | Warm-boundary `T_s` (K) |
|---|---|---|
| LEO 400 km | 219.5 | 259.0 |
| Deep space, 1 AU | 108.9 | 217.4 |
| Mars transfer, 1.52 AU | 47.1 | 176.3 |

Cooler-asymmetry factor `F_leo` (LH2 reference) = 0.331.

---

## 2. Headline result — fair-trade crossover time `t*`

`t*` is the mission duration beyond which an actively-cooled design is lighter
than the passive/vented design. Reported for three propellants, three ullage
closures, and both crossover definitions (**fair** = passive vs the lighter of
PARTIAL/ZBO; **report-1** = passive vs ZBO). "band" means the sub-blanket count
switches across a range; "single" is a clean crossover. Units: **days**.

| Propellant | Closure | Fair `t*` | Report-1 `t*` |
|---|---|---|---|
| **LH2** | Vented | 57 | 57 |
| LH2 | Surface (fast bound) | 42 | 86 |
| LH2 | Homogeneous (slow bound) | 204 | 377 |
| **LCH4** | Vented | 3 | 3 |
| LCH4 | Surface | 44 | 164 |
| LCH4 | Homogeneous | 351 | 693 |
| **LO2** | Vented | 2 | 2 |
| LO2 | Surface | **24–86 (band)** | 182 |
| LO2 | Homogeneous | 317 | 921 |

*Full-precision values and `optimizer_at_edge` flags in `results.json → fair_trade`.
Generated LaTeX table: [`gen_fair_trade.tex`](gen_fair_trade.tex). Figure:
`figures/fig5_mass_saved_band.png` (and the carried-over `fig5_1_fair_band.png`).*

**Reading of the result.** The ullage closure dominates *when* closing the tank
pays. The homogeneous (well-mixed, slow-pressure-rise) bound pushes the crossover
out by factors of 3–8 relative to the surface (stratified, fast-rise) bound. The
two bounds bracket the true behaviour; the report's central claim is that the
closure assumption, not the propellant alone, sets the crossover.

---

## 3. Vented crossover map — `t*` vs radius

`t*` (days) for the vented design across radius and environment
(`results.json → crossover_map_days`; figure `figures/fig8_crossover_map.png`
and `figures/fig3_crossover_map.png`). Compact slice at three radii:

| Propellant · Env | r = 1 m | r = 2 m | r = 4 m |
|---|---|---|---|
| LH2 · LEO | 66.2 | 57.3 | 49.5 |
| LH2 · Deep space | 67.6 | 57.7 | 50.4 |
| LH2 · Mars | 69.2 | 58.6 | 50.6 |
| LCH4 · LEO | 3.11 | 2.71 | 2.45 |
| LCH4 · Deep space | 3.23 | 2.80 | 2.50 |
| LCH4 · Mars | 3.44 | 2.94 | 2.59 |
| LO2 · LEO | 2.01 | 1.60 | 1.43 |
| LO2 · Deep space | 1.92 | 1.64 | 1.46 |
| LO2 · Mars | 2.02 | 1.71 | 1.50 |

`t*` falls with radius (surface-to-volume ratio drops) and is weakly sensitive to
environment. The full 0.75–5.0 m curve for every fluid/env is in
`results.json → crossover_map_days` (162 rows total).

A full parametric **sweep** (648 rows: 3 fluids × 3 radii × 3 envs × 2 fills ×
3 closures × 2 definitions, both at `P_vent` = 3 bar and `P_base`) is saved in
[`runs/`](runs/) as JSON + CSV — see [§10](#10-full-sweep-grid). Status counts
across the grid: **514 single · 26 band · 108 liquid-full** (the liquid-full cells
are the fill-0.95 closed-tank cases whose ullage is too small to reach `P_vent`).

---

## 4. Closed-tank hold times and crossovers

Per-fluid heat leak, thermal state, and hold time at the baseline
(`results.json → hold_time`, `closed_crossover_days`).

| Quantity | LH2 | LO2 |
|---|---|---|
| Optimal sub-blankets `n` | 7 | 1 |
| Heat leak `Q_leak` (W) | 11.99 | 54.31 |
| Liquid mass `m_liquid` (kg) | 4 540.6 | 73 136.0 |
| Peak temp `T_max` (K) | 24.68 | 102.02 |
| Homogeneous hold (days) | 203.5 | 316.5 |
| Surface hold, `m_surf`=10³ (days) | 3.18 | 2.43 |
| Conduction-anchor hold (days) | 25.4 | 24.1 |

**Closed-tank crossover `t*` (days) by closure path:**

| Path | LH2 | LO2 |
|---|---|---|
| Vented | 57.3 | 1.60 |
| Surface (`s3`) | 55.9 | 7.08 |
| Conduction anchor (`cond`) | 80.2 | 70.1 |
| Homogeneous (`hom`) | 376.8 | 920.9 |

Figure: `figures/fig4_hold_time_band.png`.

---

## 5. Mass-vs-duration anchors (`fig2`)

`results.json → fig2`; figure `figures/fig2_mass_vs_duration.png`.

| Quantity | LH2 | LO2 |
|---|---|---|
| Vented `t*` (days) | 57.3 | 1.60 |
| ZBO system mass `m_zbo` (kg) | 255.4 | 52.8 |
| ZBO sub-blankets `n_zbo` | 6 | 1 |
| Heat leak at n=1 (W) | 76.8 | 54.3 |
| Heat leak at ZBO n (W) | 13.8 | 54.3 |

---

## 6. Sensitivity of `t*` (LH2, LEO, homogeneous, fair)

`results.json → sensitivity`; figure `figures/fig6_sensitivity.png`; table
[`gen_sensitivity.tex`](gen_sensitivity.tex).

- **Base `t*`** = 203.7 days (single crossover).
- **Monte Carlo** (n = 200, seed 0, all 200 finite): **p05 = 187.1, p50 = 267.7,
  p95 = 338.6** days; min 135.0, max 372.2.

**One-at-a-time (tornado), `t*` at the low / high end of each range:**

| Knob | Range | `t*` low → high (days) |
|---|---|---|
| `cryocooler.eta_carnot.Hydrogen` | 0.05–0.10 | 203.8 → 203.7 |
| `cryocooler.T_reject` | 250–350 K | 177.0 → 203.9 |
| `cryocooler.controller_factor` | 0–1.4 | 203.7 → 231.7 (band) |
| `cryocooler.floor_mass` | 0–20 kg | 203.7 → 232.9 |
| `power_system.specific_mass` | 0.01–0.05 kg/W | 177.1 → 203.8 |
| `radiator.areal_density` | 3–12 kg/m² | 203.7 → 203.7 |
| `foam.thickness` | 0–0.05 m | 203.7 → 138.8 (band) |

The controller factor and the cooler floor mass dominate the upward spread; foam
thickness is the one knob that pulls `t*` down (adds a parallel conduction path).

---

## 7. Benchmark vs Plachta & Kittel (2003), vented

Our vented `t*` under P&K's own assumptions (243 K warm boundary, 273 K reject,
controller factor 1.4, MLI flux ×1.8) vs their reported hold times
(`results.json → benchmark`; figure `figures/fig7_benchmark.png`; table
[`gen_benchmark.tex`](gen_benchmark.tex)).

| Propellant | Ours (days) | P&K reference (days) | Ratio |
|---|---|---|---|
| LH2 | 75.3 | 60 | 1.26× |
| LCH4 | 3.17 | 14 | 0.23× |
| LO2 | 2.01 | 7 | 0.29× |

LH2 lands within ~25% of the reference; the dense cryogens come out ~3–4× shorter.
**Caveat:** the P&K reference values are approximate and the owner must confirm
whether they are holds or crossovers before the report cites them
(`data/parameters.yaml → pk2003.reference_note`).

---

## 8. Design-option impacts

`results.json → options`. All options are OFF by default (Report 2 baseline).

| Option | LH2 | LO2 |
|---|---|---|
| ZBO system mass (baseline) | 255.4 kg | 52.8 kg |
| + Controller factor 1.4 | 325.2 kg (+69.9) | 64.1 kg (+11.2) |
| Pressure-vessel wall penalty | +414.0 kg | +414.0 kg |

Cooler asymmetry (`results.json → cooler`): radiator area per 100 W of lift —
LH2 **44.5 m²**, LO2 3.06 m², LCH4 2.28 m² (figure `figures/fig1_cooler_asymmetry.png`).

---

## 9. 2-D wall-conduction solver (WP9)

`results.json → wall`. The axisymmetric finite-volume solver confirms the lumped
wall assumption: the wall resistance is negligible against one MLI sub-blanket.

| Quantity | Value |
|---|---|
| Wall resistance `R_wall` (2 mm Al, A=88 m², k=10 pessimistic) | 2.27 × 10⁻⁶ K/W |
| One MLI sub-blanket `R_blanket` | 3.158 K/W |
| Ratio | 7.2 × 10⁻⁷ |

Solver validated against analytic limits in `tests/test_wall2d.py` (11 tests):
1-D slab/cylinder resistance, two-layer series, radiative-Robin linearisation.

---

## 10. Full sweep grid

`scripts/sweep.py --save phase3_grid` was run over the default grid. Output
(648 rows, tidy one row per propellant × radius × environment × fill × `P_vent` ×
closure × definition, with band edges, status, switches, and reference-duration
snapshot) is saved in [`runs/`](runs/) as `phase3_grid.json` + `.csv`. Run took
113 s single-process. Status counts: **514 single · 26 band · 108 liquid-full**.

---

## 11. Publication gates

| Gate | State | What it needs |
|---|---|---|
| **Gate C** (clean build) | **1 blocker** | Commit the tree (`git_dirty = true`). Driver side is clear. |
| **Gate B** (validation data) | **Open** | Owner digitizes pressure/flux/boil-off data into `data/validation/` (empty but for `README.md`). |

`results.json → gate` records the exact refusal. Until the tree is committed,
`make_figures.py` watermarks its output DRAFT; after a commit it writes clean
outputs with no other change.

---

## 12. Test suite

**160 collected · 159 passed · 1 skipped** (`logs/pytest_verbose.log`,
`logs/test_counts.txt`). The one skip is `test_boiloff_published`
(`tests/test_coolprop.py:108`) — it un-skips automatically once an MHTB boil-off
dataset exists in `data/validation/`.

| Module | Tests | Covers |
|---|---|---|
| test_limits.py | 53 | Analytic limits (written before the physics) |
| test_coolprop.py | 38 (1 skip) | Property-backed bound ordering/collapse, energy closure |
| test_anchor.py | 16 | Per-design conduction anchor (D1) |
| test_wall2d.py | 11 | 2-D wall solver (WP9) |
| test_app.py | 10 | Streamlit pages (AppTest) |
| test_gate.py | 7 | Gate C publication check |
| test_register.py | 6 | Register schema |
| test_options.py | 5 | Model options (D3/D4) |
| test_sweep.py | 4 | Sweep DataFrame shape |
| test_validation.py | 4 | Bracket + MHTB machinery |
| test_band.py | 3 | Crossover band (D2) |
| test_benchmark.py | 3 | P&K preset |

---

## 13. Parameter register — baseline `t*` drivers

The 14 crossover-driving parameters (`data/parameters.yaml`; LaTeX
[`appC_parameter_register.tex`](appC_parameter_register.tex)). All provisional
entries now carry a bracketing range (the sensitivity band); two MLI terms, the
radiator emissivity, and the strut conductance also carry literature citations.

| Parameter | Value | Range | Status | Source |
|---|---|---|---|---|
| mli.blanket.k_eff | 3e-5 W/m·K | 1e-5 – 1e-4 | provisional | MLI review, IOP Conf. Ser. MSE 396:012061 (2018); installed ~2× lab |
| mli.blanket.thickness | 0.025 m | 0.015 – 0.040 | provisional | same review (8–20 layers/cm) |
| mli.per_layer_areal_density | 0.02 kg/m² | (fixed) | **sourced** | Plachta & Kittel (2003) |
| struts.conductance | 5e-3 W/K | 1e-3 – 1e-2 | provisional | NIST cryo database (G-10, Ti-6Al-4V k-integrals) |
| radiator.emissivity | 0.9 | 0.79 – 0.92 | provisional | Grob, NASA/TM NTRS 20000021239; cf. Gilmore (2002) |
| radiator.T_radiator | 300 K | 250 – 350 | provisional | design choice = reject T |
| radiator.areal_density | 5 kg/m² | 3 – 12 | provisional | SOURCE NEEDED (sweep range) |
| cryocooler.eta_carnot.Hydrogen | 0.075 | 0.05 – 0.10 | provisional | PROJECT.md §4 |
| cryocooler.eta_carnot.Methane | 0.20 | 0.15 – 0.25 | provisional | PROJECT.md §4 |
| cryocooler.eta_carnot.Oxygen | 0.20 | 0.15 – 0.25 | provisional | PROJECT.md §4 |
| cryocooler.T_reject | 300 K | 250 – 350 | provisional | SOURCE NEEDED (sweep range) |
| cryocooler.controller_factor | 0.0 | 0 – 1.4 | provisional | P&K App. A.5 use 1.4 |
| cryocooler.floor_mass | 0 kg | 0 – 20 | provisional | SOURCE NEEDED |
| power_system.specific_mass | 0.025 kg/W | 0.01 – 0.05 | provisional | SOURCE NEEDED (~40 W/kg) |

> The web-sourced citations point to real, checkable documents but have not been
> verified against the printed primaries (Gilmore handbook, exact NIST fits). The
> owner should confirm and may promote any to `sourced` with a point value.

---

## 14. Validation status (Gate B)

`results.json → validation`: **no data (Gate B open).** `data/validation/` holds
only `README.md` (the required file format). Once the owner digitizes:

- self-pressurisation **pressure** histories (Aydelott / Lin / Van Dresar),
- the MHTB warm-boundary **flux** and **boil-off** points,

the bracket check (`scripts/bracket_check.py`) and MHTB check
(`scripts/mhtb_check.py`) run unchanged, `test_boiloff_published` un-skips, and
`figures/fig9_validation_pending.png` is replaced by the real plots.

---

## 15. Figures

All in [`figures/`](figures/). Generated fresh by `make_figures.py` except the two
carried-over GUI/architecture images (`fig3_1_architecture`, `fig5_1_fair_band`).

| File | Shows |
|---|---|
| fig1_cooler_asymmetry.png | Radiator area per 100 W of lift, by propellant |
| fig2_mass_vs_duration.png | System mass vs mission duration; vented crossover |
| fig3_crossover_map.png | Vented `t*` vs radius |
| fig3_1_architecture.png | Six-layer model architecture (carried over) |
| fig4_hold_time_band.png | Closed-tank hold time, homogeneous–surface band |
| fig5_mass_saved_band.png | Mass saved by closing, with band (kg + lb axes) |
| fig5_1_fair_band.png | Fair-trade band (carried over) |
| fig6_sensitivity.png | Tornado + Monte-Carlo `t*` sensitivity (LH2) |
| fig7_benchmark.png | Our vented `t*` vs Plachta & Kittel (2003) |
| fig8_crossover_map.png | Crossover map + homogeneous−surface difference |
| fig9_validation_pending.png | Placeholder until Gate B data arrives |
| sch1_heat_path.png | Heat-path schematic |
| sch2_closures.png | The three ullage closures |
| sch3_architecture.png | Layer architecture schematic |

---

## 16. Package contents

```
phase3_results/
  RESULTS.md                      <- this file
  results.json                    <- canonical machine-readable results
  results_macros.tex              <- 90 LaTeX macros (every number as a \macro)
  gen_fair_trade.tex              <- fair-trade crossover table
  gen_benchmark.tex               <- P&K benchmark table
  gen_sensitivity.tex             <- sensitivity table
  appC_parameter_register.tex     <- parameter register appendix
  appD_test_list.tex              <- test-list appendix
  figures/                        <- 14 PNGs (see §15)
  runs/                           <- full 648-row sweep (JSON + CSV)
  logs/                           <- pytest logs, make_figures log, pretty results.json, sweep log
```

**For the report-writing chat:** every number above is also a LaTeX macro in
`results_macros.tex` (e.g. the fair-homogeneous LH2 crossover). Pull numbers from
there rather than retyping, so the prose stays wired to the regenerated results.
