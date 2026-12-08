# CryoSand — Phase 3 Plan

**Period:** December 2026 (to the third written report)
**Starting point:** commit `0fdfe3e` (tree dirty) · `python -m pytest` → 80 passed, 1 skipped
**Phase 3 goal:** finish the December milestone of the proposal (a complete tool and the
first crossover map), correct the one known bias in the Report 2 results, validate
against published data, and produce **Report 3, which covers all three phases**.

---

## 0. How to use this file

**Start of every session**
1. Read PROJECT.md §3 (conventions), then this file. PHASE2.md is history: its
   unfinished packages are carried into this file and are not worked from there.
2. Run `python -m pytest`. Do not start work on a red baseline.
3. Pick the first unchecked box in the build order (§5).

**While working**
- Where a test is listed, write it before the code.
- When a task needs a number that can't be sourced, stop and flag it (§3). Don't guess.
- When a change moves a reference number (§4), say so in the status log with the
  old and new value and the reason.

**End of every session**
- Tick finished boxes and add one line to the status log (§11).
- Do not commit, push or open PRs. The owner does that.

**Which document wins**
- This file: what to build in Phase 3, and in what order.
- PROJECT.md: conventions and physics.
- PHASE2.md, CURRENT_STATE.md, HANDOFF.md: history and planning input only.

---

## 1. Goals

| # | Goal | Delivered by |
|---|---|---|
| G1 | Surface-bound crossovers free of the conduction-anchor bias | WP1 |
| G2 | The fair crossover reported as a band by the trade itself, never a floor value | WP2 |
| G3 | Model options flagged by the Report 2 physics check | WP3 |
| G4 | Sourced register with ranges; t* reported as a band; Plachta & Kittel benchmark explained | WP4 |
| G5 | Validation: bracket vs measured self-pressurization; MHTB heat flux and boil-off | WP5 |
| G6 | Objective E: the first crossover map, plus a map of where mixing changes the answer | WP6 |
| G7 | Report 3 outputs (all figures, tables and numbers) from a committed tree | WP8 |

What the phases mean in Report 3:
- **Phase 1** (Sep): L0–L5 model, vented trade, both closed-tank bounds (Report 1).
- **Phase 2** (Oct–Nov): one cooler model, fair three-design trade, closed-tank completeness,
  interactive tool, crossover bands (Report 2).
- **Phase 3** (Dec): this file.

---

## 2. Decisions (settled — reopen only with the owner)

### D1 — The conduction anchor is solved for each design

Today the anchor is solved once per run, from the passive optimum's leak, and the
resulting E_store is used for every design. That overstates E_store for designs with
a larger leak (fewer sub-blankets), which reach the vent pressure sooner with a
thinner layer. The LO2 and LCH4 surface crossovers are set by exactly those designs,
so they are biased long. Rough size, from Table 5.2 by linear interpolation (not a
model result): one-sub-blanket hold time 116 → about 23 d (LO2), 157 → about 44 d (LCH4).

The rule from now on:
- A **passive** design's E_store comes from the layer grown until it has absorbed its
  own stored energy, at **that design's own leak**.
- A **partial** design reaches P_vent exactly at mission end, so its E_store comes from
  the layer grown for the **mission duration** under its net heat (Q_leak − x).
  Solve x and E together (fixed point or brentq on x).
- f is capped at 1; at f = 1 the result must equal the homogeneous bound exactly.
- The homogeneous bound needs no anchor and must not change at all.
- A fixed f (the GUI sweep, f = 1e-3, etc.) still works as before; only
  `f = "anchor"` changes meaning.

### D2 — A crossover is a band, and the trade says so

The trade returns the first and last duration at which the active side wins, the
number of switches, and the largest lead of each side. When the closed tank never
pays inside the scanned range, the result says `closed_never_pays`. When the active
design already wins at the shortest duration, it says `active_from_start`. No
function returns a floor value as if it were a crossover.

### D3 — Venting at P_base is a design option, not a special case

The wall penalty applies only to pressure above P_base. A closed tank allowed to
rise only to P_base pays no wall penalty and keeps the energy stored on the way.
The trade must be able to run with P_vent = P_base under the same functions.

### D4 — New model options default to off

Every new option (radiator environment load, cooler floor mass, capacity-dependent
efficiency) defaults to the value that reproduces the Report 2 baseline. Turning one
on is an explicit argument or register switch, never a silent change.

### D5 — Report 3 is cumulative

Report 3 presents Phases 1, 2 and 3 as one piece of work. Numbers from Reports 1
and 2 that this phase changes are regenerated, not quoted. Figures and tables come
from `make_figures.py` only.

---

## 3. Rules

Carried from PROJECT.md and PHASE2.md:
- SI base units in all physics. Convert only for display.
- CoolProp is the only fluid-property source.
- Pure physics functions; state in frozen dataclasses.
- Test first wherever an analytic limit exists.
- Parameter values live only in `data/parameters.yaml`. Report numbers are generated macros.
- If a term is negligible, report the number. Don't drop it silently.
- **Never invent a value or a data point.** An unsourced parameter goes in the register
  with a range, `status: provisional` and the note `SOURCE NEEDED`. Measured data enters
  only through files the owner adds to `data/validation/`. No values or digitized
  points from memory.
- **The app holds no physics.**
- **No tool credits anywhere.** No generated-by notes, co-author trailers or tool names
  in code, comments, docs, commit messages or the report.
- **Git is owner-only.** No commits, pushes, PRs or branch changes.
- `python -m pytest` must pass before work is handed back.

---

## 4. Reference numbers (regression anchors)

Baseline: LEO 400 km, r = 2 m, L = 1.5 r, 90 % fill, 1 atm storage, vent 3 bar.
LH2 runs at 57 d; LO2 and LCH4 at 30 d. Values from Report 2 (commit `0fdfe3e`).

**Must not change in Phase 3** (unless an option is switched on):

| Quantity | Value |
|---|---|
| Passive optimum, LH2 at 57 d | n = 7, Q_leak = 11.99 W, 254.7 kg |
| ZBO optimum, LH2 | n = 6, Q_leak = 13.79 W, W_in = 2,524 W, A_rad = 6.14 m², 255.4 kg |
| ZBO optimum, LO2 / LCH4 | n = 1; 52.8 kg / 39.3 kg |
| Vented t* | 57.3 d (LH2), 1.6 d (LO2), 2.7 d (LCH4) |
| Homogeneous E_store | 2.11×10⁸ J (LH2), 1.49×10⁹ J (LO2), 1.44×10⁹ J (LCH4) |
| Homogeneous hold at the passive leak | 203.5 d, 1,762.2 d, 1,342.9 d |
| Fair t*, homogeneous | LH2 94–230 d band; LO2 317–623 d band; LCH4 351.4 d |
| Report-1 t*, homogeneous | 376.8 d, 920.9 d, 692.9 d |
| With controller factor 1.4 | vented 90.4 d; fair homogeneous band 181–304 d |
| Wall penalty at placeholder values | +414 kg (4.71 → 7.06 mm); 709 kg with P_base = 1 atm |

**Expected to change in WP1** (surface bound with the anchor). New values recorded
2026-12-05 (WP1 done). The *headline* anchor (at the passive-optimum leak) is
unchanged — it is the regression anchor — but each design is now priced at its own
f, so the surface crossovers move. Single-bisection values here; WP2 replaces the
surface fair/report-1 figures with bands.

| Quantity | Report 2 value | WP1 value (per-design anchor) |
|---|---|---|
| Anchor f / surface E_store (passive-optimum leak, headline) | LH2 0.100 / 2.64×10⁷ J; LO2 0.362 / 5.43×10⁸ J; LCH4 0.442 / 6.41×10⁸ J | unchanged (0.0997 / 2.64×10⁷; 0.3617 / 5.44×10⁸; 0.4417 / 6.41×10⁸) |
| Surface hold at the passive leak (headline) | 25.4 d, 644.8 d, 598.1 d | unchanged |
| Fair t*, surface | LH2 56.8 d; LO2 116–228 d band; LCH4 156.5 d | LH2 41.6 d; LO2 24.1 d; LCH4 44.3 d |
| Report-1 t*, surface | 80.2 d, 337.0 d, 309.2 d | LH2 86.4 d; LO2 181.9 d; LCH4 164.2 d |
| With controller 1.4, surface | fair 90.5 d; report-1 116.5 d | fair 70.2 d; report-1 128.8 d |
| Appendix A hand check (LCH4 surface) | 156.5 d | 44.3 d (n=1 own leak 47.40 W: f 0.442→0.120, E 6.41×10⁸→1.82×10⁸ J) |

Per-design surface anchor at the baseline duration (new output of `run_case.py`):
LH2 57 d passive n=8 f=0.110 E=2.85×10⁷, partial n=7 f=0.150 E=3.66×10⁷; LO2 30 d
passive n=2 f=0.132 E=2.05×10⁸, partial n=1 f=0.078 E=1.25×10⁸; LCH4 30 d passive
n=1 f=0.120 E=1.82×10⁸, partial n=1 f=0.099 E=1.51×10⁸.

Homogeneous numbers are untouched (report-1 376.8 / 920.9 / 692.9 d reproduced
exactly; `test_homogeneous_untouched`).

For a design with the passive optimum's own leak, the new anchor reproduces the
old f and E_store (it is the same calculation). That is `test_anchor_regression`.

---

## 5. Build order and gates

| Order | Work package | Gate |
|---|---|---|
| 1 | WP0 Housekeeping | |
| 2 | WP1 Per-design conduction anchor | |
| 3 | WP2 Crossover band in the trade | **Gate A** — corrected baseline numbers recorded |
| 4 | WP3 Model options from the physics check | |
| 5 | WP4 Register, sensitivity, benchmark | |
| 6 | WP5 Validation | **Gate B** — report figures allowed |
| 7 | WP6 Sweeps and the crossover map | |
| 8 | WP7 App v2 (trimmed) | |
| 9 | WP8 Report 3 outputs | **Gate C** — clean, committed tree |
| 10 | WP9 2-D wall port | optional; otherwise Spring 2027 |

- **Gate A:** WP1 and WP2 ticked, tests green, the three baseline cases and their band
  scans rerun, and every changed number in §4 logged with old and new values.
- **Gate B:** every parameter that drives t* is sourced, or is provisional with a range
  and included in the t* band. Bracket check and both MHTB checks run and recorded,
  whatever they show.
- **Gate C:** report outputs written by `make_figures.py` from a committed tree
  (`git_dirty = false`).

If time runs short, the order of what to drop is: WP9, then WP7, then the Monte Carlo
part of WP4. WP1, WP2, WP5 and WP6 are not droppable: Report 3 rests on them.

---

## 6. Work packages

### WP0 — Housekeeping

- [x] Run the suite; record the count and the commit in the status log.
- [x] Mark PHASE2.md as superseded (one line at the top pointing here). Do not edit
      its boxes or log.
- [x] Confirm `scripts/crossover_band.py` and `scripts/make_fig5_1.py` run against
      the current tree (they produced Report 2 Fig. 5.1 and the band edges).

### WP1 — Per-design conduction anchor (D1) — research-critical

- [x] Tests first (`tests/test_anchor.py`, all green):
  - `test_anchor_regression`: with the passive optimum's leak, the new anchor gives the
    Report 2 f and E_store for LH2, LO2 and LCH4 (relative 1e-6).
  - `test_anchor_self_consistent`: for any design, E_store(f(t_hold)) = Q_leak · t_hold
    to 1e-6, where t_hold is that design's own hold time.
  - `test_anchor_monotone_in_leak`: a larger leak gives a smaller f and smaller E_store.
  - `test_anchor_partial_at_mission_end`: the partial design's x and E satisfy
    (Q_leak − x) · t = E_store(f(t)) at the mission duration, with x ≥ 0.
  - `test_anchor_caps_at_homogeneous`: when the layer would exceed the liquid, f = 1 and
    E_store equals the homogeneous value exactly.
  - `test_homogeneous_untouched`: homogeneous results are bit-identical to before.
- [x] Implement in `l3_ullage.py` (`conduction_layer_fraction`, pure) / `model.py`
      (`conduction_layer_fraction_at_time`, `anchor_provider`); wire through
      `trade.design_mass`, `partial_breakdown` and `best_design` via `_E_at`
      (E_store may be a float OR a per-design provider callable). Passive E_store
      cached per leak inside the provider.
- [x] `run_case.py` reports, for each design it prices, the f and E_store it used
      (new `surf_{passive,partial,zbo}_*` output keys and a printed block).
- [x] Rerun the three baselines and the controller case with `--save` (runs/
      `*_wp1_*`). §4 "expected to change" values logged old → new.
- [x] Recompute Appendix A's hand check from the new E_store for the one-sub-blanket
      design and its partial design; recorded in §4 (156.5 → 44.3 d).

### WP2 — Crossover band in the trade (D2)

- [x] `trade.crossover_band(c, closure, active, E_store, t_grid, tol_kg, n_min)`:
      geometric grid, bisection on each sign change, edges at zero tolerance and at
      1 kg, switch count, largest lead each side, `optimizer_at_edge`, and a status
      (`single`, `band`, `closed_never_pays`, `active_from_start`, `passive_throughout`).
      Returns a frozen `CrossoverBand`. Reproduces `crossover_band.py` exactly
      (LH2 hom 93.6–229.5 / 94.3–230.4, 11 switches).
- [x] `run_case.py` prints the band and status per closure/definition; the old
      one-hour floor is gone (degenerate cases print the status word, e.g.
      `active_from_start`). Single `t_star_*` values kept but floor-guarded (nan).
- [x] Insulation step option: `layers_per_step` (register default 10; `--layers-per-step 1`
      for single-layer) in `scenario.trade_case` (scales `n_max`); `n_min` (default 1,
      0 = bare tank) in `best_design`/`crossover_band`; `optimizer_at_edge` flag.
- [x] Tests: `test_band_single_analytic` (smooth → single at the closed-form t*),
      `test_band_homogeneous_is_a_staircase` (→ band), `test_band_report2_fixture_layers_per_step_10`
      (pinned hom edges), plus synthetic `active_from_start` / `passive_throughout` /
      `closed_never_pays`. The wall-penalty baseline returns **`active_from_start`, not
      `closed_never_pays`** as the plan expected — the penalty falls only on the
      pressurising passive/partial designs, so an unpenalised ZBO wins from the start
      (`test_band_wall_penalty_no_floor`). Flagged for the owner (§8).
- [x] Reran the band scans at default (10-layer) and single-layer steps for all three
      fluids; edges recorded in §11 and saved (runs/`*_wp2_band_default*`,
      runs/`*_wp2_band_l1*`). Single-layer turns the coarse band into a fine sub-kg
      sawtooth; the <1 kg-tolerance band is the meaningful crossover region.

### WP3 — Model options from the physics check (D3, D4)

- [x] **Vent at P_base:** `run_case.py --p-vent base` (= the register's P_base).
      `test_vent_at_pbase_zero_wall_penalty`: with P_vent = P_base the wall penalty is
      exactly zero and the penalised and un-penalised trade cases are identical.
- [x] **Radiator environment load:** `L4.radiator_net_flux(eps, T_rad, T_sink, q_env_rad)`
      = gross flux − q_env_rad, raising when q_net ≤ 0; `scenario.radiator_environment_flux`
      computes q_env_rad from the L0 functions with the radiator's α, ε and view factors
      (new register entries, all 0 by default → q_env_rad = 0). Tests:
      `test_radiator_net_flux_default_is_gross` (413.4 W/m²), `test_radiator_net_flux_raises_when_overwhelmed`,
      `test_radiator_env_flux_zero_by_default` / `_turns_on_with_register`.
- [x] **Small-cooler realism**, both off by default:
  - cooler floor mass: `L4.cooler_mass = max(Strobridge, floor)` (register `cryocooler.floor_mass`,
    `TradeCase.cooler_floor`); only applies when a cooler exists.
  - capacity-dependent η(Q): `L4.carnot_fraction(Q, eta_const, points)` (register
    `cryocooler.eta_vs_Q.points`, `TradeCase.eta_points`); empty table → constant η.
  Tests: `test_cooler_mass_floor`, `test_carnot_fraction_*`, `test_cooler_floor_never_lowers_and_raises_partial`
  (floor raises the LCH4 partial, never lowers any design), `test_eta_points_default_matches_constant`.
- [x] Crossover impact recorded in §11. Vent at P_base (2 bar) is the one option with a
      real register value; the floor/η(Q)/radiator loads are off until the owner sources
      their inputs (§8), so their impact is left to the sensitivity sweep (WP4).

### WP4 — Register, sensitivity, benchmark (rest of PHASE2 WP5)

- [x] Register schema per entry: `value, low, high, unit, source, status (sourced |
      provisional | assumption), note`. Test `test_register_schema`: every entry has
      every field; every non-sourced entry has low ≤ value ≤ high. (`cryosand/register.py`,
      `tests/test_register.py`.)
- [x] New entries from WP3, all `provisional` + `SOURCE NEEDED` until the owner fills them.
      Provisional sweep ranges also added to `T_reject`, `power_system.specific_mass`,
      `radiator.areal_density` (each marked SOURCE NEEDED).
- [x] `sensitivity(case, closure, active)`: t* (band edges) at each non-sourced
      parameter's low and high, one at a time; then a seeded Monte Carlo band (uniform
      over ranges, N = 500). Saved to `runs/`. (`cryosand/sensitivity.py`,
      `scripts/sensitivity.py`; property-free tests in `test_limits.py`.)
- [x] **Plachta & Kittel preset** (`pk2003`): fixed 243 K environment, 273 K reject,
      controller factor 1.4, k_eff matched to their MLI heat flux (their 1.8 degradation
      factor applied to the flux, not to sourced Lockheed coefficients). Output: our
      vented t* for LH2, LO2 and LCH4 under their assumptions beside their values
      (about two months, one week and two weeks). This is the explanation of the
      4–5× gap for LO2/LCH4 that Report 2 left open; report what it shows either way.
      (`scenario.pk2003_case`, `scripts/pk2003.py`, `tests/test_benchmark.py`.)

### WP5 — Validation (PHASE2 WP6)

- [x] **Data format** (owner supplies): `data/validation/<name>.yaml` — fluid, tank
      volume and shape, fill, heat input (W) or flux, heating configuration, initial
      pressure, citation with figure or table number — plus `<name>.csv` with columns
      `time_s, P_Pa`. Code never invents points. (`cryosand/validation.py` loader +
      `data/validation/README.md` format/template; three kinds: pressure, flux, boiloff.)
- [x] `scripts/bracket_check.py`: for each dataset, homogeneous and two-zone pressure
      histories at the experiment's own heat input (two-zone at the anchor and over an
      f band); plot data over the bounds; table of inside / above the fast bound /
      below the slow bound, with times. A finding, not a pass/fail test. (Machinery
      done and self-tested; reports "no data" until the owner supplies files.)
- [x] `test_bracket_machinery`: a synthetic dataset built from the homogeneous bound
      lies exactly on the slow bound. (`tests/test_validation.py`; also a fast-bound
      over-speed flag test and the pure `classify` test.)
- [x] If data rises faster than the two-zone bound at its smallest f, report it. Never
      tune f to hide it. (`check_dataset` flags `faster_than_fast`; f_min is an explicit
      input, never fitted.)
- [~] **MHTB**, two checks, each named in its test docstring: (machinery built;
      findings pending the owner's digitized data, §8)
  - (a) L1 heat flux vs measured 0.085 W/m² at a 164 K warm boundary and 0.22 W/m² at
    305 K (Martin & Hastings 2001). Constant k_eff is expected to miss the trend
    (flux rises 2.6× while ΔT rises 2.0×); record the gap. (`validation.mli_flux_gap`
    + `scripts/mhtb_check.py`; measured values come from an owner `flux` dataset, not
    hard-coded — "no data" until supplied. Logic self-tested on synthetic data.)
  - (b) L3 boil-off from the measured heat input vs measured boil-off, within 10 % →
    un-skip `test_boiloff_published`. (Test now loads a `boiloff` dataset if present and
    asserts the 10 % match; skips cleanly with no data. Machinery self-tested.)
- [x] These checks use the owner's data files only. If a file is missing, the check
      reports "no data" and the session moves on.

### WP6 — Sweeps and the crossover map (PHASE2 WP7)

- [x] `trade.sweep(grid, closures, active_sets)` → tidy pandas DataFrame, one row per
      (propellant, environment, radius, fill, P_vent, closure, definition): band edges,
      status, optimum n per design, Q_leak, Q_lift, hold time, and flags (`liquid_full`,
      `optimizer_at_edge`, `radiator_cannot_reject`). Saved through `--save` with provenance.
      (`trade.SweepCell` + `trade.sweep`, pandas imported lazily so trade.py stays pure;
      cells built in `scripts/sweep.py`; snapshot columns at the band's reference duration.)
- [x] Default grid: propellants {LH2, LO2, LCH4} × radius {1, 2, 4} m × every environment
      preset in the register × fill {0.90, 0.95} × closures {vented, surface (anchor),
      homogeneous} × definitions {fair, report-1}, at P_vent = 3 bar. Add P_vent = P_base
      as a second slice. (108 cells → 648 rows in ~3.8 min; saved `runs/*_wp6_map`.)
- [x] Map script: t* over radius × environment for each propellant and closure, plus a
      **difference map** (homogeneous minus surface) showing where the mixing assumption
      changes the answer. Bands drawn as bands (both edges), never one edge.
      (`scripts/crossover_map.py`; cells annotated first–last, flagged cells greyed; a
      fill slice chosen explicitly, default 0.90.)
- [x] Target: the default grid finishes in under 10 minutes on a laptop. Multiprocessing
      only if needed. (~228 s single-process; not needed.)
- [x] One paragraph in the status log: where in the map closing the tank pays, where the
      closure choice flips the architecture, and which cells are flagged.

### WP7 — App v2, trimmed (PHASE2 WP8)

- [x] `3_Crossover_Map.py`: heatmap of t* over radius × environment; closure, definition,
      P_vent and fill selectors; difference map (hom − surf); cells annotated first–last,
      hover shows status, band edges and optimum n per side, flagged cells greyed. Loads the
      latest saved sweep (`compute.load_latest_sweep` / `map_slice`).
- [x] `4_Validation.py`: bracket plot per pressure dataset with an inside/above/below table;
      MHTB flux gap and boil-off comparison. Shows "no data" with the file format until the
      owner supplies files.
- [x] Band display on the existing pages (edges, not one value). (`compute.evaluate` now
      returns a `band` per closure; the home page crossover cards show the band via
      `compute.band_label`, single value in the tooltip.)
- [x] `AppTest` for each new page. (4 new tests in `tests/test_app.py`: band in results,
      sweep load + pivot, and both pages run with or without data.)
- [~] Sensitivity and register pages, and the compare tray, only if time remains. (Deferred:
      not required for Report 3; the WP4 sensitivity and register already have CLIs and tests.)
- Bounds extracted to `cryosand/bracket.py`, shared by the script, the app and the tests.

### WP8 — Report 3 outputs (requires Gate B; finishes at Gate C)

- [~] `make_figures.py` regenerates every figure and table Report 3 needs: architecture
      schematics (drives `make_schematics.build`), cooler asymmetry, mass vs duration,
      hold-time band, mass-saved-with-band (fig5), sensitivity tornado (fig6), benchmark
      (fig7), crossover map + difference map (fig8, in-memory sweep), and `results_macros.tex`
      (90 macros). Tables are generated to `gen_fair_trade.tex`, `gen_benchmark.tex`,
      `gen_sensitivity.tex` and the two data appendices. (Bracket/MHTB figures render only
      when the owner supplies validation data — Gate B; `fig9_validation_pending` placeholder
      and `\ValidationStatus` otherwise. `--report-dir` defaults to `report3`.)
- [x] Every figure: serif text (no baked-in titles — titles live in the `\caption`); mass
      plots carry a US `[lb]` secondary axis beside SI `[kg]` (`add_lb_axis`). (Heatmap cell
      annotations in the map are necessarily small; the axis/label text meets the size rule.)
- [x] Gate C check: `cryosand/gate.py` (`T_STAR_DRIVERS`, `gate_c_problems`) + `tests/test_gate.py`
      (7 tests). `make_figures.py` refuses to write when the tree is dirty or any t*-driving
      parameter is provisional without a range, unless `--draft` (watermark via `save`).
      Currently blocks a clean build on 5 unranged drivers (MLI k_eff, blanket thickness,
      strut conductance, radiator eps and T_rad) plus the dirty tree — see §8/Gate B.
- [x] Create `report3/` from `report2/` (same class, preamble, SJSU layout; title page
      "Third Written Report"; `\input{results_macros.tex}`). Chapters 1–9 in the required
      order and 4 appendices (hand check, derivations, parameter register — generated —, and
      test list — generated). Prose ported from Reports 1–2 (ch3 model from Report 1); GUI
      and fig3_1/fig5_1 figures carried over so the port builds.
- [~] Wire every number to `results_macros.tex`; stale claims flagged `% CHECK:`. (Every
      chapter is topped with a `% CHECK:` porting banner naming its source, the macros now
      available and the figures to reconcile. Per-sentence wiring of the owner's prose is left
      to the owner — **chapter prose is the owner's**; I added only banners, captions and the
      generated tables.)
- [x] `scripts/build_docx_report3.py` from `build_docx_report2.py` (report3 paths, Third
      Written Report title, 9-chapter + 4-appendix list). Keeps the table-width, equation and
      package-cleanup fixes and adds `clear_table_borders`: the numbered-equation tables carry
      no rules.
- [ ] Rebuild: `latexmk -pdf CryoSand_ThirdReport.tex`, then the Word build. (Owner's
      environment: `latexmk`/`pandoc`/`python-docx` are not installed here. Scaffold verified
      instead — all 19 `\input` targets resolve and every new script byte-compiles.)

### WP9 — 2-D wall port (optional; otherwise Spring 2027)

- [x] As PHASE2 WP10: axisymmetric 2-D finite-volume conduction solver in `l2_wall.py`
      (`solve_conduction_2d`, harmonic-mean faces via `network.k_face`; Dirichlet, Neumann
      and Robin edges; radiative Robin `radiative_h` = εσ(T²+T∞²)(T+T∞), Picard-iterated on
      the surface temperature). Tests in `tests/test_wall2d.py` (12): the h_r identity
      `h_r·(T−T∞)=εσ(T⁴−T∞⁴)`, Robin→Dirichlet (h→∞) and Robin→insulated (h→0) limits, a
      radiative BC that genuinely iterates and energy-balances, `wall_resistance_slab`
      reproducing `R_wall_plane` to 3e-14, a two-layer series check, and axisymmetric
      convergence to `R_wall_cylinder`. **Wall resistance negligible:** at the baseline
      (2 mm Al, A=88 m², k=10) the 2-D plane R = 2.27e-6 K/W (matches 1-D to 3e-14) and the
      axisymmetric shell R = 5.30e-6 K/W — 7.2e-7 of one MLI sub-blanket (3.16 K/W).

---

## 7. Out of scope (Spring 2027)

- Two-phase CFD dataset and surrogate; PINN surrogate.
- Lockheed MLI correlation coefficients (until sourced).
- Attitude dependence, eclipses, orbit-transient heating.
- Thermodynamic vent system.
- Optimizing T_rad inside the trade.

## 8. Owner-only tasks

- Report 2 feedback: list every comment from Dr. Papadopoulos here before WP8 starts;
  each one must be addressed in Report 3.
- Report 3 due date and any required template.
- Source register values and ranges (WP3/WP4 entries), above all η, power and radiator
  specific mass, MLI k_eff, P_base, σ_allow and SF. New WP3 entries, all provisional and
  off by default: `cryocooler.floor_mass`, `cryocooler.eta_vs_Q.points` (Strobridge/Radebaugh
  survey points), and `radiator.alpha` / `view_factor_sun` / `view_factor_planet` (the
  radiator environmental-load coupling).
- **Provisional sweep ranges added in WP4, all `SOURCE NEEDED`** (value unchanged, range is
  mine for the sensitivity sweep and must be replaced by a sourced one): `cryocooler.T_reject`
  [250, 350] K, `power_system.specific_mass` [0.010, 0.050] kg/W, `radiator.areal_density`
  [3, 12] kg/m². The WP4 sweep below quantifies t*'s dependence on these; the band width is
  only as trustworthy as the ranges.
- **Verify the `pk2003` benchmark block** against Plachta & Kittel (2003) before Report 3
  cites it: `T_env` 243 K, `T_reject` 273 K, `controller_factor` 1.4, `mli_degradation` 1.8,
  and the `reference_days` (approx. 60 / 7 / 14 d for LH2 / LO2 / LCH4) — confirm whether those
  are passive hold times or passive-vs-ZBO crossovers, since our number is the vented crossover.
- Digitize Aydelott, Lin and Van Dresar pressure histories and the MHTB heat-flux and
  boil-off data into `data/validation/`, with figure/table citations.
- Supply capacity–efficiency points if the η(Q) option is to be used.
- All git operations; commit before Gate C so outputs are clean.
- Report prose, and a check of the program's policy on AI assistance before submission.
- **Decide (WP2):** the wall-penalty baseline comes out `active_from_start`, not
  `closed_never_pays` as the plan guessed. The penalty is charged only to the
  pressurising PASSIVE/PARTIAL designs (a ZBO tank stays near storage pressure), so
  an unpenalised ZBO cooler is lighter from the shortest mission — the closed passive
  tank is simply dominated. If instead every design should carry the structural wall
  (built for vent pressure regardless), the penalty would cancel in the trade and not
  move the crossover; say which modelling choice to keep.

## 9. Suggested schedule

| Days (from start) | Work |
|---|---|
| 1–2 | WP0, WP1 |
| 3 | WP2 (Gate A) |
| 4 | WP3; owner sourcing and digitizing in parallel |
| 5 | WP4 |
| 6 | WP5 (Gate B) |
| 7–8 | WP6 |
| 9 | WP7 (trimmed) |
| 10–11 | WP8 (Gate C) |

Compress or drop per §5 if the due date is closer than this.

## 10. Phase 3 is done when

- [x] All tests green, including the WP1 anchor tests and, if MHTB data is in,
      `test_boiloff_published`. (160 passed / 1 skipped; the skip is `test_boiloff_published`,
      which un-skips automatically once a `boiloff` dataset is supplied.)
- [x] t* for LH2, LO2 and LCH4 under every closure and both definitions, as bands, with
      the anchor solved per design and a sensitivity band. (`gen_fair_trade.tex`, anchor via
      `model.anchor_provider`, band via `sensitivity.sensitivity`.)
- [x] The P_vent = P_base case run and reported. (WP3 crossover deltas; WP6 sweep includes a
      P_base slice.)
- [~] Bracket check and MHTB checks run on every supplied dataset, results recorded either way.
      (Machinery done and self-tested; **no datasets supplied yet** — Gate B; recorded "no data".)
- [~] Crossover map and difference map generated from a committed tree. (Generated as `fig8`;
      currently from a **draft/dirty** tree — the clean version needs the owner's commit, Gate C.)
- [~] Report 3 builds to PDF and Word from `report3/`, every number from `results_macros.tex`.
      (Scaffold + 90 macros + generated tables wired; **PDF/Word build is the owner's
      environment** — latexmk/pandoc absent here — and per-sentence wiring is the owner's prose.)
- [x] PROJECT.md matches the code. (Audited: §3 environment line, §5 repo layout
  (added register/scenario/sensitivity/validation/bracket/gate modules, types.py,
  app/pages+components, repo-root tests, data/parameters.yaml + validation/), §6
  Cryocooler field `specific_mass`→`s_cool_const` and TradeCase/SystemMassParams
  note, §11 status brought through Phase 2 and Phase 3 (159 passed, 1 skipped).)

## 11. Status log

| Date | Session | Done | Notes |
|---|---|---|---|
| 2026-12-06 | Review fixes | 7-item pre-Report-3 review pass | Suite **161 passed / 1 skipped** (+2: `test_optimizer_at_edge_reflects_the_band_edge_only`, `test_sweep_surface_does_not_inherit_homogeneous_liquid_full`). (1) `make_figures` headline bands/macros/fig5/sensitivity now scan a dense 1500-pt grid (fig8 map kept at 60); the LH2 homogeneous fair result is the **94–230 d band** again, not a collapsed 204 d. `xfair*`/`xrepone*` are now band-edge macros (first/last). (2) Legacy `closed_crossover_days` (s3/cond/hom) and macros `tcv/tcs/tcc/tch/tcond/fcond/ths` removed — crossovers come only from `fair_trade`. (3) `trade.crossover_band.optimizer_at_edge` now flags only when a **reported band edge's** optimum is at n_min/n_max (False for LH2, True for LO2/LCH4 pinned at n=1), not every scanned duration; `liquid_full` confirmed per-closure (surface ≠ homogeneous) with a test. (4) Sensitivity rerun on LH2 **vented (unique, base 57.3 d, MC 52.7/84.5/127.2)** and **homogeneous band (94–230, MC 187.8/268.1/339.8)** at **N=500**; foam recorded as a SERIES resistance with **no mass term** in the model (model limitation). (5) P&K benchmark now run at the paper's **tank bodies** — spheres via a `length=0` override (LH2 3.3 m, LO2/LCH4 2.2 m) — against **body crossovers** from NASA/TM-2003-211691 {64, 5, 8.5 d}: ours 88.6/4.3/2.7 d → ratios 1.38/0.51/0.54 (dense-cryogen gap narrows vs the old baseline-geometry 0.29/0.23). (6) `sweep.py --wall-penalty` adds a penalty-on 3-bar slice (972 rows: 634 single/26 band/96 active_from_start/216 liquid_full); 3-bar penalty-off is the default. (7) Display: one decimal below 10 d, fig8 per-propellant colour scales + readable labels, fig5/fig7 labels, radius economy-of-scale note in the results doc. Reran `make_figures --draft` (86 macros) and the sweep; `phase3_results/` regenerated. **Not committed** (owner); committing clears Gate C and a non-draft rerun is identical. |
| 2026-12-06 | WP5 cont. | Source/range the 5 baseline t* drivers — **Gate B (drivers)** | Suite **159 passed / 1 skipped**; `test_gate` updated (`test_real_register_drivers_are_ranged_or_sourced`). Ranged + cited the five drivers that blocked a clean build, all kept `provisional` (value a design point, range = sensitivity band; `register.schema_problems` clean, every range brackets its value): **mli.blanket.k_eff** 3e-5, range [1e-5, 1e-4] W/mK (MLI review, IOP Conf. Ser. MSE 396:012061 (2018); installed ~2× lab best; T-dependence still ignored); **mli.blanket.thickness** 0.025, range [0.015, 0.040] m (30 layers at 8–20 layers/cm, same review); **radiator.emissivity** 0.9, range [0.79, 0.92] (Grob, NASA/TM NTRS 20000021239: Ag-Teflon 0.79 / white paint 0.85; cf. Gilmore 2002); **radiator.T_radiator** 300, range [250, 350] K (design choice = cooler reject T, mirrors `cryocooler.T_reject`); **struts.conductance** 5e-3, range [1e-3, 1e-2] W/K (NIST cryo database G-10 / Ti-6Al-4V k-integrals; geometry-dependent, owner pins A/L). Gate C driver side now **clear** (`gate_c_problems(False, register) == []`); only the dirty tree remains, so `make_figures` still runs `--draft` until the owner commits. Citations are web-sourced to real, checkable documents — owner to confirm against primaries (Gilmore App. A, the NIST fits) and may promote any to `sourced` with a point value. Not committed (owner). |
| 2026-12-05 | planning | PHASE3.md written | Start: 80 passed / 1 skipped at `0fdfe3e` (dirty). PHASE2 WP0–WP4 done; WP5 partial (controller, struts, foam); WP6–WP10 not started |
| 2026-12-05 | WP0 | Housekeeping done | Suite 80 passed / 1 skipped at committed HEAD `6f8666e`. PHASE2.md marked superseded (header line, boxes/log untouched). `crossover_band.py` + `make_fig5_1.py` both run on the current tree; LH2 reproduces Report 2 edges exactly (surf fair 56.8 d / report-1 80.2 d; hom fair 94–230 d / report-1 376.8 d). |
| 2026-12-06 | WP9 | 2-D axisymmetric wall conduction solver | Suite **160 passed / 1 skipped** (new `tests/test_wall2d.py`, 12). `cryosand/layers/l2_wall.py` gains `solve_conduction_2d` — a cell-centred finite-volume conduction solver on a uniform (through × span) grid, harmonic-mean face conductances (`network.k_face`, so a layered wall is exact), four edges each taking a `BC` of kind dirichlet / neumann / robin / radiative. The radiative boundary linearises grey-body exchange as `radiative_h(eps,T_s,T_inf)=εσ(T_s²+T∞²)(T_s+T∞)` and Picard-iterates h_r on the reconstructed surface temperature (the identity `h_r·(T−T∞)=εσ(T⁴−T∞⁴)` makes the linearisation exact). `wall_resistance_slab` and `wall_resistance_cylinder` wrap it with Dirichlet hot/cold and insulated sides. Tests (analytic limits, written first): h_r↔σT⁴ identity; Robin→Dirichlet (h→∞) and Robin→insulated (h→0); a radiative BC that iterates (>1) and energy-balances; slab R == `R_wall_plane` to 3e-14 (uniform k); two-layer wall == series resistance; axisym converges to `R_wall_cylinder` (≤0.2% at n=400). **Deliverable — wall resistance negligible:** baseline (2 mm Al, A=88 m², k=10 pessimistic) 2-D plane R=2.27e-6 K/W (matches 1-D to 3e-14), axisym shell R=5.30e-6 K/W (matches 1-D to 2e-12); either is **7.2e-7 of one MLI sub-blanket** (3.16 K/W) — confirms PROJECT.md's lumped assumption. scipy.sparse imported locally so importing l2_wall stays light. Not committed (owner). |
| 2026-12-06 | WP8 | Report 3 machinery: make_figures, Gate C, report3/ scaffold, Word build | Suite **148 passed / 1 skipped** (new `tests/test_gate.py`, 7). **Gate C:** `cryosand/gate.py` holds `T_STAR_DRIVERS` (the 14 baseline crossover drivers) and `gate_c_problems(git_dirty, entries)`; `make_figures.py` refuses to write report outputs when the tree is dirty or any driver is provisional without a range, unless `--draft` (watermark via `save`). On the current register 5 drivers block a clean build (MLI `k_eff`, blanket thickness, strut conductance, radiator ε and T_rad — all provisional, no range) on top of the dirty tree; `test_gate` fixes the rule and guards the driver names against register drift. **make_figures rewritten** as the single entry point (`--report-dir` default `report3`, `--draft`): keeps fig1–4, adds fig5 mass-saved-with-band (kg + lb secondary axis), fig6 sensitivity tornado, fig7 P&K benchmark, fig8 crossover map + hom−surf difference map (in-memory sweep, 162 rows, ~60 s), drives `make_schematics.build(figdir)` for the architecture schematics, and writes `results.json` + `results_macros.tex` (90 macros) + generated tables `gen_fair_trade.tex` / `gen_benchmark.tex` / `gen_sensitivity.tex` + data appendices `appC_parameter_register.tex` / `appD_test_list.tex`. Validation (bracket/MHTB) renders only with owner data — Gate B; placeholder + `\ValidationStatus="no data (Gate B open)"` otherwise. Draft numbers (baseline r=2 LEO): fair homogeneous LH2 204 d / LCH4 351 d / LO2 317 d; vented LH2 57 / LCH4 3 / LO2 2 d; LH2 sensitivity band 187–339 d; benchmark LH2 75/60 (1.3×), LCH4 3.2/14 (0.2×), LO2 2.0/7 (0.3×). **report3/**: `CryoSand_ThirdReport.tex` (Third Written Report, `\input{results_macros.tex}`) + 9 chapters in the required order (ch3 model from Report 1, the rest from Report 2) + 4 appendices; every chapter topped with a `% CHECK:` porting banner (source, available macros, figures to reconcile) — **prose left to the owner**; GUI + fig3_1/fig5_1 figures carried over so the port builds. `scripts/build_docx_report3.py` from the Report 2 builder (report3 paths, 9-chapter/4-appendix list, Third Written Report) + `clear_table_borders` so numbered-equation tables carry no rule. **Not built here:** `latexmk`/`pandoc`/`python-docx` are not installed — PDF + Word builds are the owner's step; scaffold verified instead (all 19 `\input` targets resolve; new scripts byte-compile). **Gate B and Gate C remain open** (owner supplies validation data, commits before a clean build); make_figures only runs `--draft` until then. |
| 2026-12-06 | WP7 | App v2: Crossover Map + Validation pages, band display | Suite 141 passed / 1 skipped (4 new tests in `tests/test_app.py`). Bounds factored into `cryosand/bracket.py` (f_band, bounds, check_dataset) so the script, app and tests share one implementation; `scripts/bracket_check.py` and `tests/test_validation.py` now use it. `cryosand/app/pages/3_Crossover_Map.py` loads the newest sweep (`compute.load_latest_sweep`, picks the latest runs/*.json with meta.tool==sweep.py) and draws, per propellant, a radius×env heatmap of the first band edge for the chosen closure plus a hom−surf difference map; cells annotated first–last, hover shows status/edges/optimum n, flagged cells greyed; selectors for definition, P_vent, fill, closure (`compute.map_slice`). `cryosand/app/pages/4_Validation.py` draws a plotly bracket plot per pressure dataset with an inside/above/below table, the MHTB flux gap and boil-off comparison, and a "no data" state with the file format until the owner supplies files (`compute.bracket_curves/mhtb_flux_tables/mhtb_boiloff_rows`). Home-page crossover cards now show the **band** (edges) via `compute.band_label`, single value in the tooltip; `compute.evaluate` gained a per-closure `band` (SURFACE priced through the anchor provider, D1). New plotly builders in `figures.py` (crossover heatmap, difference, bracket, MHTB flux). Deferred (time): the sensitivity/register pages and compare tray — not needed for Report 3; both already have CLIs + tests. Verified by AppTest (project standard); no live server run. |
| 2026-12-05 | WP6 | Sweep + crossover map and difference map | Suite 137 passed / 1 skipped (new `tests/test_sweep.py`, 4 property-free pandas-only tests). `trade.SweepCell` + `trade.sweep` emit one tidy row per (propellant, env, radius, fill, P_vent, closure, definition) — band edges (days), status, switches, leads, reference-duration snapshot (n per side, Q_leak, Q_lift, hold), and the flags `liquid_full`/`optimizer_at_edge`/`radiator_cannot_reject`; pandas imported lazily so trade.py stays pure. `scripts/sweep.py` builds the cells (CoolProp; anchor provider for SURFACE, probed for liquid-full in the builder so failures surface there), runs the default grid (3 fluids × 3 radii {1,2,4} m × 3 envs × 2 fills {0.90,0.95} × 3 closures × 2 defns, P_vent 3 bar and P_base), **648 rows in 228 s** single-process (target <10 min met; no multiprocessing). `scripts/crossover_map.py` draws, per propellant, t* over radius×env for each closure plus a hom−surf difference map, bands shown as first–last, flagged cells greyed; a fill slice is chosen explicitly (default 0.90). Saved `runs/*_wp6_map.{json,csv}` and `runs/crossover_map_fair_3bar_fill{0.9,0.95}.png`. **Findings (fair, 3 bar):** status counts 514 single / 26 band / 108 liquid-full. At **fill 0.90 a cooled design pays in every closed cell** (54/54 finite crossover); fastest for the dense cryogens at small radius / LEO (LO2 surface 20–28 d, LCH4 38–50 d, LH2 42–49 d). **The closure choice dominates *when* closing pays:** the hom−surf first-edge gap is large and positive everywhere and grows with radius and distance — LH2 +50 to +339 d, LO2 +131 to +1161 d, LCH4 +129 to +1388 d (well-mixed makes closing look far less attractive, most of all for LO2/LCH4 at r=4 m, Mars). Surface and homogeneous give a *different status* in 5 cells (band↔single). **At fill 0.95 every closed cell is liquid-full** (0/54 pay) — the ullage is too small to reach P_vent before the warm zone fills; vented is unaffected. No cell hit `radiator_cannot_reject` on this grid. |
| 2026-12-05 | WP5 | Validation machinery (bracket + MHTB) — **Gate B (machinery)** | Suite 133 passed / 1 skipped (`tests/test_validation.py` 4 + 3 property-free in `test_limits.py`; `test_boiloff_published` still skips — no data). **No owner data yet**, so every real finding waits (§8); what is built and self-tested: `cryosand/validation.py` loads three dataset kinds (pressure/flux/boiloff) from `data/validation/` with a required citation, coerces metadata to float, and returns "no data" (never an error) when the directory is empty or absent; format documented in `data/validation/README.md`. `scripts/bracket_check.py` builds the homogeneous (slow) and two-zone (fast, at the conduction anchor and down an f band) pressure bounds for each `pressure` dataset, classifies every point inside / above fast / below slow with first-crossing times, and plots data over the bounds (matplotlib → runs/). `test_bracket_machinery`: a history built from the homogeneous bound lands exactly on the slow bound (`on_slow_bound`); a companion test confirms data above the thinnest-f two-zone bound is flagged (`faster_than_fast`), f_min an explicit input never fitted. MHTB: `validation.mli_flux_gap` fits one constant k_eff to the coldest boundary point and reports the warm-boundary gap and the measured-flux-ratio-vs-ΔT-ratio trend miss (measured values come from an owner `flux` file, not hard-coded); `scripts/mhtb_check.py` reports (a) flux and (b) boil-off, each "no data" until supplied; `test_boiloff_published` now asserts the model boil-off (Q/h_fg) matches a measured `boiloff` dataset within 10 % and un-skips automatically when one exists. Nothing saved to runs/ (no data to check). **Gate B closes once the owner digitizes Aydelott/Lin/Van Dresar pressure histories and the MHTB flux + boil-off into `data/validation/`; the checks then run unchanged.** |
| 2026-12-05 | WP4 | Register schema, sensitivity, P&K benchmark | Suite 126 passed / 1 skipped (new `tests/test_register.py` 6, `tests/test_benchmark.py` 3, + 4 property-free sensitivity tests in `test_limits.py`). **Schema:** `cryosand/register.py` normalises every numeric register entry to `name, value, low, high, unit, source, status, note` (dotted names; scenario sections and non-numeric records excluded); `schema_problems` enforces a valid status and `low ≤ value ≤ high` for anything not sourced; `test_register_schema` green. **Sensitivity:** `cryosand/sensitivity.py` (pure, no CoolProp — perturbs `TradeCase` fields directly, so N=500 runs in seconds) + `scripts/sensitivity.py`. Sweeps the 7 ranged, un-sourced knobs that move t* at baseline (η, T_reject, controller, floor, s_pow, s_rad, foam t); the 2+5 ranged-but-inert knobs (foam k, strut exponent at r=r_ref, tank_structure.* behind the off wall penalty) are listed, not swept. LH2 LEO hom fair: baseline band 93.6–229.5 d; one-at-a-time t*(low→high): η 122.5→93.2, T_reject 92.8→122.9, controller 93.6→180.8, floor 93.6→232.9, s_pow 93.1→122.8, s_rad 93.4→122.4, foam 93.6→110.7 d; Monte-Carlo single-crossover band (t_crossover, as Report 2) p05/p50/p95 = 187.8 / 268.1 / 339.8 d (controller and floor, both baselined at their range's low end, dominate the upward spread). Added provisional SOURCE-NEEDED ranges for T_reject, specific_mass, areal_density. **P&K benchmark:** `scenario.pk2003_case` + `scripts/pk2003.py` + `pk2003` register block (243 K env, 273 K reject, controller 1.4, k_eff ×1.8 degradation). Our vented t* vs their reported: LH2 75.3 vs ~60 d (1.26×), LO2 2.0 vs ~7 d (0.29×), LCH4 3.2 vs ~14 d (0.23×) — under their own assumptions our dense-cryogen crossovers are ~3–4× SHORTER, so the degradation/controller/reject do not close the gap the other way; active cooling pays even faster than they report (owner to verify whether their figures are holds or crossovers, §8). Saved runs/`*_wp4_sens_lh2_hom*`, runs/`*_wp4_pk2003*`. |
| 2026-12-05 | WP3 | Model options from the physics check (D3, D4) | Suite 110 passed / 1 skipped (new `tests/test_options.py` + property-free additions to `test_limits.py`). Three options, all off by default and reproducing Report 2 exactly: (1) **vent at P_base** (`--p-vent base`) — no wall penalty when P_vent = P_base; venting LEO at P_base (2 bar) vs 3 bar drops the homogeneous report-1 crossover LH2 376.8→215.9, LO2 920.9→546.2, LCH4 692.9→410.4 d (less stored energy, lower P_max, zero structural penalty). (2) **radiator environment load** — `L4.radiator_net_flux` subtracts q_env (from L0 with radiator α/ε/view factors, new register entries, default 0 → 413.4 W/m² net); raises if q_net ≤ 0. (3) **small-cooler realism** — `L4.cooler_mass` floors the Strobridge mass (register `floor_mass`, default 0) and `L4.carnot_fraction` allows η(Q) from a register table (default empty → constant η). New `TradeCase` fields `cooler_floor`, `eta_points`; `scenario`/`run_case`/`crossover_band` wired. Register `radiator.T_sink` set to 4.0 K to match `constants.T_DEEP_SPACE` (baseline bit-identical). Floor/η/radiator loads need owner-sourced inputs before their crossover impact is quantified (§8); deferred to the WP4 sensitivity sweep. Nothing saved to runs/. |
| 2026-12-05 | WP2 | Crossover band in the trade (D2) — **Gate A** | Suite 104 passed / 1 skipped. `trade.crossover_band` + `CrossoverBand` added (status, tol-0 and tol-1 kg edges, switches, leads, `optimizer_at_edge`); `best_design` gained `n_min`; `scenario.trade_case` gained `layers_per_step` (scales n_max). run_case prints bands + status (no one-hour floor); crossover_band and run_case take `--layers-per-step`. Tests: 3 in `tests/test_band.py` + 4 property-free in `tests/test_limits.py`. **Wall-penalty is `active_from_start`, not `closed_never_pays`** (plan error; penalty only on pressurising designs) — flagged §8. Corrected baseline bands (10-layer): LH2 surf fair 41.6 d (single), hom 93.6–229.5 d (11 sw); LO2 surf 24.1–85.9 d (3 sw), hom 316.5–623.4 d (3 sw); LCH4 surf 44.3 d (single), hom 351.4 d (single); report-1 LH2/LO2/LCH4 surf 86.4/181.9/164.2, hom 376.8/920.9/692.9 d. Homogeneous reproduces §4 exactly. Single-layer (§6.2 replacement, <1 kg band): LH2 hom ≈247 d (single), LO2 hom 159.5–562.8 d, LCH4 hom 141.9–489.0 d; surf LO2 12.8–78.1, LCH4 8.3–83.5, LH2 42.7 d — finer steps give a sub-kg sawtooth (21–27 raw switches). Saved runs/`*_wp2_band_default*`, runs/`*_wp2_band_l1*`. Gate A: WP1+WP2 ticked, tests green, three baselines + band scans rerun, §4 logged. |
| 2026-12-05 | WP1 | Per-design conduction anchor (D1) | Suite 96 passed / 1 skipped (new `tests/test_anchor.py`, 6 tests). E_store is now a float OR a per-design provider (`model.anchor_provider`); passive anchored at its own leak, partial grown for the mission, capped at homogeneous. Homogeneous untouched (`test_homogeneous_untouched`; report-1 376.8/920.9/692.9 d reproduced). Surface crossovers moved — **fair**: LH2 56.8→41.6, LO2 116–228 band→24.1, LCH4 156.5→44.3 d; **report-1**: LH2 80.2→86.4, LO2 337.0→181.9, LCH4 309.2→164.2 d; **controller 1.4**: fair 90.5→70.2, report-1 116.5→128.8 d. Appendix A hand check 156.5→44.3 d (LCH4 n=1, own leak 47.40 W: f 0.442→0.120, E 6.41→1.82×10⁸ J). LO2/LCH4 came down as D1 predicted (the passive-optimum-leak E was overstated for the low-n designs that set those crossovers). run_case single-bisection values; WP2 produces the bands. `crossover_band.py`'s scan was also switched to the per-design provider so the script stays self-consistent (LH2 surface band now 41.6 d, matching the search value); WP2 relocates this logic into `trade.crossover_band`. 4 runs saved (runs/`*_wp1_*`). |
