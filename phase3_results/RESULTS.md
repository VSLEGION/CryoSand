# CryoSand — Phase 3 Results Package (post-review)

Regenerated **2026-12-06** from the Phase 3 code at branch `phase3-wp8`, after the
seven review fixes below. Fluid properties: **CoolProp**. Python 3.13.6, pytest 9.0.2.

Canonical machine-readable source: [`results.json`](results.json). Every figure is in
[`figures/`](figures/); every number is also a LaTeX macro in
[`results_macros.tex`](results_macros.tex).

> **Draft status.** Figures carry a DRAFT watermark only because the working tree
> is uncommitted (Gate C needs a clean tree). The physics and numbers are final —
> committing and rerunning `make_figures.py` **without** `--draft` yields identical,
> un-watermarked outputs with no other change.

## What changed in this review pass

1. **One dense band grid.** The fair-trade table, macros, fig5 and the sensitivity now
   scan **1500 log-spaced durations** (matching `scripts/crossover_band.py`); the fig8
   map keeps a coarse 60-point grid. The coarse grid had been collapsing the staircase:
   **LH2 homogeneous fair is now the 94–230 d band, not a single "204 d".** Headline
   macros are now band edges (`\xfairHfirst`/`\xfairHlast`), not one collapsed value.
2. **Legacy paths removed.** The single-bisection `closed_crossover_days` (s3/cond/hom)
   and its macros (`tcv/tcs/tcc/tch/tcond/fcond/ths`) are gone; every crossover comes
   from the `fair_trade` band.
3. **`optimizer_at_edge` fixed.** It now flags only when the optimum **at a reported
   band edge** sits at n_min/n_max — so it is `False` for LH2 (interior optimum) and
   `True` for LO2/LCH4 (whose optimum pins at n=1). Previously it was `True` everywhere.
   `liquid_full` is confirmed per-closure (surface no longer inherits homogeneous).
4. **Sensitivity** now runs on **both** the LH2 vented t\* (unique) and the homogeneous
   band edges, at **N=500**. Foam is recorded as a **series** resistance with **no mass
   term** in the model (see §6).
5. **P&K benchmark** is run at the paper's **tank bodies** (spheres) and compared as
   **body crossovers** (NASA/TM-2003-211691), not hold times (see §7).
6. **Wall-penalty slice** added to the sweep; the 3-bar slice is penalty-off by default.
7. **Display**: one decimal below 10 d; fig8 per-propellant colour scales + readable
   labels; fig5/fig7 labels; the radius economy-of-scale note in §3.

---

## 1. Baseline configuration

| Quantity | Value |
|---|---|
| Tank radius `r` | 2.0 m |
| Tank volume `V` | 71.21 m³ |
| Surface area `A` | 87.96 m² |
| Fill fraction | 0.90 |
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

---

## 2. Headline result — fair-trade crossover `t*` (days)

Baseline r = 2 m, LEO. **fair** = passive vs the lighter of PARTIAL/ZBO; **report-1** =
passive vs ZBO. "band" = the sub-blanket count switches across a range; "single" = one
clean crossover. Full precision and the `optimizer_at_edge` flag in
`results.json → fair_trade`; LaTeX table [`gen_fair_trade.tex`](gen_fair_trade.tex).

| Propellant | Closure | Fair `t*` | Report-1 `t*` |
|---|---|---|---|
| **LH2** | Vented | 57 | 57 |
| LH2 | Surface (fast bound) | 42 | 86 |
| LH2 | Homogeneous (slow bound) | **94–230 (band)** | 377 |
| **LCH4** | Vented | 2.7 | 2.7 |
| LCH4 | Surface | 44 | 164 |
| LCH4 | Homogeneous | 351 | 693 |
| **LO2** | Vented | 1.6 | 1.6 |
| LO2 | Surface | **24–86 (band)** | 182 |
| LO2 | Homogeneous | **317–623 (band)** | 921 |

**`optimizer_at_edge`:** `False` for LH2 (the crossover optimum is interior and
trustworthy); `True` for LCH4 and LO2 (their optimum pins at n = 1 sub-blanket — the
true optimum may be "no insulation", so those edges depend on the n = 1 floor).

**Reading.** The ullage closure dominates *when* closing the tank pays: the homogeneous
(well-mixed, slow-rise) bound pushes the crossover out 3–8× beyond the surface
(stratified, fast-rise) bound. The two bracket reality; the report's claim is that the
closure assumption, not the propellant alone, sets the crossover.

---

## 3. Vented crossover map — `t*` vs radius (days)

`results.json → crossover_map_days`; figures `fig3_crossover_map.png`,
`fig8_crossover_map.png`. Slice at three radii, LEO:

| Propellant | r = 1 m | r = 2 m | r = 4 m |
|---|---|---|---|
| LH2 | 66.2 | 57.3 | 49.5 |
| LCH4 | 3.1 | 2.7 | 2.5 |
| LO2 | 2.0 | 1.6 | 1.4 |

**Why `t*` falls with radius (economy of scale).** Heat leak scales with surface area
(∝ r²) while stored propellant scales with volume (∝ r³). A bigger tank therefore has
less heat leak *per unit of propellant* — its surface-to-volume ratio drops as 1/r — so
a passive tank loses a smaller fraction of its load per day and stays competitive with a
cooler for longer at small radius. The cooler's mass, by contrast, tracks the (smaller,
per-volume) leak, so the crossover duration shrinks as the tank grows. The effect is
monotonic and weakly sensitive to environment.

---

## 4. Closed-tank hold times (baseline)

`results.json → hold_time`; figure `fig4_hold_time_band.png`.

| Quantity | LH2 | LO2 |
|---|---|---|
| Optimal sub-blankets `n` | 7 | 1 |
| Heat leak `Q_leak` (W) | 12.0 | 54.3 |
| Liquid mass (kg) | 4 541 | 73 136 |
| Peak temp `T_max` (K) | 24.7 | 102.0 |
| Homogeneous hold (days) | 203.5 | 316.5 |

*(The legacy single-bisection closed-crossover columns were removed — see §2 for the
closed crossovers, now taken from the fair-trade band.)*

---

## 5. Cooler asymmetry and option costs

`results.json → cooler`, `options`. Radiator specific power φ = W_in/Q_lift:
**LH2 183, LO2 11.6, LCH4 8.4** (figure `fig1_cooler_asymmetry.png`).

| Option (baseline OFF) | LH2 | LO2 |
|---|---|---|
| ZBO system mass | 255.4 kg | 52.8 kg |
| + Controller factor 1.4 | 325.2 kg (+69.9) | 64.1 kg (+11.2) |
| Pressure-vessel wall penalty | +414.0 kg | +414.0 kg |

---

## 6. Sensitivity of `t*` (LH2)

`results.json → sensitivity`; figure `fig6_sensitivity.png`; table
[`gen_sensitivity.tex`](gen_sensitivity.tex). Monte Carlo **N = 500**, seed 0.

| Case | base `t*` | MC p05 / p50 / p95 (days) |
|---|---|---|
| **Homogeneous** (band) | 94–230 d | **187.8 / 268.1 / 339.8** |
| **Vented** (unique) | 57.3 d | **52.7 / 84.5 / 127.2** |

One-at-a-time tornado (homogeneous, first edge) in the figure/table. The controller
factor and cooler floor mass dominate the upward spread.

> **Foam is a model limitation, reported here.** Foam enters the model **only as a
> series thermal resistance** `R_foam` (in series with the blankets and wall) and
> carries **no mass term** — so the `foam.thickness` knob can only *lengthen* `t*` by
> cutting the heat leak; it can never add a mass penalty. (Earlier package prose called
> foam a "parallel" path — that was wrong; it is series.) Adding a foam mass term is
> future work before foam is used quantitatively.

---

## 7. Benchmark vs Plachta & Kittel — body crossovers

`results.json → benchmark`; figure `fig7_benchmark.png`; table
[`gen_benchmark.tex`](gen_benchmark.tex). Both columns are **crossovers**, each evaluated
at the paper's **tank body** (a sphere), under P&K's assumptions (243 K MLI boundary,
273 K reject, controller factor 1.4, k_eff ×1.8). Reference values from
**NASA/TM-2003-211691** (verify against the paper before citation).

| Propellant | Tank body | CryoSand `t*` (d) | P&K `t*` (d) | Ratio |
|---|---|---|---|---|
| LH2 | 3.3 m sphere | 88.6 | 64 | 1.38× |
| LCH4 | 2.2 m sphere | 4.3 | 8.5 | 0.51× |
| LO2 | 2.2 m sphere | 2.7 | 5 | 0.54× |

Run at the correct (smaller) spheres, the dense-cryogen gap narrows markedly from the
earlier baseline-geometry comparison (LO2 0.29×→0.54×, LCH4 0.23×→0.51×); LH2 lands ~40%
above the reference.

---

## 8. 2-D wall-conduction solver (WP9)

`results.json → wall`. Wall resistance **2.27×10⁻⁶ K/W** vs one MLI sub-blanket
**3.16 K/W** — ratio **7.2×10⁻⁷**, confirming the lumped-wall assumption. Validated in
`tests/test_wall2d.py` (11 tests).

---

## 9. Publication gates

| Gate | State | What it needs |
|---|---|---|
| **Gate C** (clean build) | 1 blocker now | Commit the tree. Drivers are all ranged. |
| **Gate B** (validation data) | Open | Owner digitizes pressure/flux/boil-off into `data/validation/`. |

Once committed, `make_figures.py` writes un-watermarked outputs identical to these.

---

## 10. Full sweep grid

`scripts/sweep.py --wall-penalty --save phase3_grid` over the default grid **plus a
wall-penalty-on slice at 3 bar**. **972 rows** (`runs/…_phase3_grid.{json,csv}`): one row
per propellant × radius × environment × fill × (P_vent, wall_penalty) × closure ×
definition. Status counts: **634 single · 26 band · 96 active_from_start · 216
liquid_full**. The 96 `active_from_start` rows are the penalty-on cells, where the wall
penalty makes the pressurising passive/partial designs heavier than a cooler from the
start. The 216 liquid-full rows are the fill-0.95 closed cells. The 3-bar penalty-off
slice is the Report 2 baseline.

---

## 11. Test suite

**162 collected · 161 passed · 1 skipped** (`logs/pytest_verbose.log`,
`logs/test_counts.txt`). The skip is `test_boiloff_published` (awaits MHTB data).

| Module | Tests |
|---|---|
| test_limits.py | 54 |
| test_coolprop.py | 38 (1 skip) |
| test_anchor.py | 16 |
| test_wall2d.py | 11 |
| test_app.py | 10 |
| test_gate.py | 7 |
| test_register.py | 6 |
| test_options.py / test_sweep.py | 5 / 5 |
| test_band.py / test_benchmark.py | 3 / 3 |
| test_validation.py | 4 |

New this pass: `test_optimizer_at_edge_reflects_the_band_edge_only` (test_limits),
`test_sweep_surface_does_not_inherit_homogeneous_liquid_full` (test_sweep).

---

## 12. Parameter register — baseline `t*` drivers

All provisional drivers carry a bracketing range; MLI k_eff/thickness, radiator
emissivity and strut conductance also carry literature citations
([`appC_parameter_register.tex`](appC_parameter_register.tex)).

| Parameter | Value | Range | Source |
|---|---|---|---|
| mli.blanket.k_eff | 3e-5 W/m·K | 1e-5 – 1e-4 | MLI review, IOP Conf. Ser. MSE 396:012061 (2018) |
| mli.blanket.thickness | 0.025 m | 0.015 – 0.040 | same review (8–20 layers/cm) |
| mli.per_layer_areal_density | 0.02 kg/m² | (fixed, **sourced**) | Plachta & Kittel (2003) |
| struts.conductance | 5e-3 W/K | 1e-3 – 1e-2 | NIST cryo database (G-10, Ti-6Al-4V) |
| radiator.emissivity | 0.9 | 0.79 – 0.92 | Grob, NASA/TM NTRS 20000021239; Gilmore (2002) |
| radiator.T_radiator | 300 K | 250 – 350 | design choice = reject T |
| radiator.areal_density | 5 kg/m² | 3 – 12 | SOURCE NEEDED (sweep range) |
| cryocooler.eta_carnot {H/M/O} | 0.075 / 0.20 / 0.20 | per PROJECT.md §4 | PROJECT.md §4 |
| cryocooler.T_reject | 300 K | 250 – 350 | SOURCE NEEDED |
| cryocooler.controller_factor | 0.0 | 0 – 1.4 | P&K App. A.5 |
| cryocooler.floor_mass | 0 kg | 0 – 20 | SOURCE NEEDED |
| power_system.specific_mass | 0.025 kg/W | 0.01 – 0.05 | SOURCE NEEDED (~40 W/kg) |

Web-sourced citations are not yet verified against printed primaries; the owner confirms
and may promote any to `sourced`.

---

## 13. Validation status (Gate B)

`results.json → validation`: **no data (Gate B open).** `data/validation/` holds only
`README.md`. Supplying the Aydelott/Lin/Van Dresar pressure histories and the MHTB flux
+ boil-off data runs the bracket/MHTB checks and un-skips `test_boiloff_published`.

---

## 14. Figures

`fig1` cooler asymmetry · `fig2` mass vs duration · `fig3` vented t\* vs radius ·
`fig4` hold-time band · `fig5` mass saved with band · `fig6` sensitivity tornado ·
`fig7` P&K body-crossover benchmark · `fig8` crossover map + hom−surf difference
(per-row colour scales) · `fig9` validation placeholder · `sch1–3` schematics ·
`fig3_1`/`fig5_1` carried over.

---

## 15. Package contents

```
phase3_results/
  RESULTS.md                      <- this file
  results.json                    <- canonical results
  results_macros.tex              <- LaTeX macros (every number as a \macro)
  gen_fair_trade / gen_benchmark / gen_sensitivity .tex
  appC_parameter_register.tex  appD_test_list.tex
  figures/                        <- PNGs (§14)
  runs/                           <- 972-row sweep grid (JSON + CSV), incl. wall-penalty slice
  logs/                           <- pytest logs, make_figures log, sweep log, pretty results.json
```

**For the report-writing chat:** pull numbers from `results_macros.tex` (e.g.
`\xfairHfirst`/`\xfairHlast` for the LH2 homogeneous band) rather than retyping, so the
prose stays wired to the regenerated results.
