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

**Expected to change in WP1** (surface bound with the anchor). Record the new values:

| Quantity | Report 2 value |
|---|---|
| Anchor f / surface E_store | LH2 0.100 / 2.64×10⁷ J; LO2 0.362 / 5.43×10⁸ J; LCH4 0.442 / 6.41×10⁸ J |
| Surface hold at the passive leak | 25.4 d, 644.8 d, 598.1 d |
| Fair t*, surface | LH2 56.8 d; LO2 116–228 d band; LCH4 156.5 d |
| Report-1 t*, surface | 80.2 d, 337.0 d, 309.2 d |
| With controller 1.4, surface | fair 90.5 d; report-1 116.5 d |
| Appendix A hand check (LCH4 surface) | 156.5 d |

For a design with the passive optimum's own leak, the new anchor must reproduce the
old f and E_store (it is the same calculation). That is the WP1 regression test.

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

- [ ] Run the suite; record the count and the commit in the status log.
- [ ] Mark PHASE2.md as superseded (one line at the top pointing here). Do not edit
      its boxes or log.
- [ ] Confirm `scripts/crossover_band.py` and `scripts/make_fig5_1.py` run against
      the current tree (they produced Report 2 Fig. 5.1 and the band edges).

### WP1 — Per-design conduction anchor (D1) — research-critical

- [ ] Tests first:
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
- [ ] Implement in `l3_ullage.py` / `l5_closure.py` (pure functions), wire through
      `trade.design_mass`, `partial_breakdown` and `best_design`. Cache E_store per
      (fluid, fill, P_vent, closure, leak, duration) where it helps run time.
- [ ] `run_case.py` reports, for each design it prices, the f and E_store it used.
- [ ] Rerun the three baselines and the controller case with `--save`. Log every §4
      "expected to change" value, old → new.
- [ ] Recompute Appendix A's hand check from the new E_store for the one-sub-blanket
      design and its partial design; record the new hand-check numbers in the log.

### WP2 — Crossover band in the trade (D2)

- [ ] Move the logic of `scripts/crossover_band.py` into `trade.crossover_band(case,
      closure, active, t_grid)`: geometric grid, bisection on each sign change, edges at
      zero tolerance and at a 1 kg tolerance, switch count, largest lead each side,
      and a status (`single`, `band`, `closed_never_pays`, `active_from_start`,
      `passive_throughout`).
- [ ] `run_case.py` prints the band and status; the old one-hour floor never appears.
- [ ] Insulation step option: `layers_per_step` (default 10, as now; allow 1) and
      `n_min` (default 1, allow 0 = no blanket). `optimizer_at_edge` flag when the optimum
      sits at n_min or n_max.
- [ ] Tests: a smooth synthetic case returns `single` at the closed-form t*; a staircase
      case returns `band`; the wall-penalty baseline returns `closed_never_pays`;
      `layers_per_step = 10` reproduces the Report 2 band edges (before WP1's change, or
      against a pinned fixture).
- [ ] Rerun the band scans with single-layer steps and record the edges. These replace
      the numbers that were cut from Report 2 Section 6.2.

### WP3 — Model options from the physics check (D3, D4)

- [ ] **Vent at P_base:** `run_case.py --p-vent` accepts `base` (= the register's
      P_base). Test: with P_vent = P_base the wall penalty is exactly zero and the
      result equals the no-penalty run at that P_vent.
- [ ] **Radiator environment load** (carried from PHASE2 WP5):
      q_net = ε_r·σ·(T_rad⁴ − T_sink⁴) − q_env,rad, with q_env,rad from the L0 functions
      using the radiator's α, ε and view factor (register entries, provisional).
      Tests: q_env,rad = 0 reproduces 413.4 W/m²; q_net ≤ 0 raises a clear error.
- [ ] **Small-cooler realism**, two options, both off by default:
  - cooler floor mass m_floor: m_cool = max(m_floor, Strobridge);
  - capacity-dependent Carnot fraction η(Q) from a register table (provisional,
    SOURCE NEEDED; the owner supplies points from the Strobridge/Radebaugh surveys).
  Tests: defaults reproduce the baseline; the floor raises the Appendix A partial
  design's mass and never lowers any design's mass.
- [ ] Record in the log what each option does to the three baseline crossovers.

### WP4 — Register, sensitivity, benchmark (rest of PHASE2 WP5)

- [ ] Register schema per entry: `value, low, high, unit, source, status (sourced |
      provisional | assumption), note`. Test `test_register_schema`: every entry has
      every field; every non-sourced entry has low ≤ value ≤ high.
- [ ] New entries from WP3, all `provisional` + `SOURCE NEEDED` until the owner fills them.
- [ ] `sensitivity(case, closure, active)`: t* (band edges) at each non-sourced
      parameter's low and high, one at a time; then a seeded Monte Carlo band (uniform
      over ranges, N = 500). Saved to `runs/`.
- [ ] **Plachta & Kittel preset** (`pk2003`): fixed 243 K environment, 273 K reject,
      controller factor 1.4, k_eff matched to their MLI heat flux (their 1.8 degradation
      factor applied to the flux, not to sourced Lockheed coefficients). Output: our
      vented t* for LH2, LO2 and LCH4 under their assumptions beside their values
      (about two months, one week and two weeks). This is the explanation of the
      4–5× gap for LO2/LCH4 that Report 2 left open; report what it shows either way.

### WP5 — Validation (PHASE2 WP6)

- [ ] **Data format** (owner supplies): `data/validation/<name>.yaml` — fluid, tank
      volume and shape, fill, heat input (W) or flux, heating configuration, initial
      pressure, citation with figure or table number — plus `<name>.csv` with columns
      `time_s, P_Pa`. Code never invents points.
- [ ] `scripts/bracket_check.py`: for each dataset, homogeneous and two-zone pressure
      histories at the experiment's own heat input (two-zone at the anchor and over an
      f band); plot data over the bounds; table of inside / above the fast bound /
      below the slow bound, with times. A finding, not a pass/fail test.
- [ ] `test_bracket_machinery`: a synthetic dataset built from the homogeneous bound
      lies exactly on the slow bound.
- [ ] If data rises faster than the two-zone bound at its smallest f, report it. Never
      tune f to hide it.
- [ ] **MHTB**, two checks, each named in its test docstring:
  - (a) L1 heat flux vs measured 0.085 W/m² at a 164 K warm boundary and 0.22 W/m² at
    305 K (Martin & Hastings 2001). Constant k_eff is expected to miss the trend
    (flux rises 2.6× while ΔT rises 2.0×); record the gap.
  - (b) L3 boil-off from the measured heat input vs measured boil-off, within 10 % →
    un-skip `test_boiloff_published`.
- [ ] These checks use the owner's data files only. If a file is missing, the check
      reports "no data" and the session moves on.

### WP6 — Sweeps and the crossover map (PHASE2 WP7)

- [ ] `trade.sweep(grid, closures, active_sets)` → tidy pandas DataFrame, one row per
      (propellant, environment, radius, fill, P_vent, closure, definition): band edges,
      status, optimum n per design, Q_leak, Q_lift, hold time, and flags (`liquid_full`,
      `optimizer_at_edge`, `radiator_cannot_reject`). Saved through `--save` with provenance.
- [ ] Default grid: propellants {LH2, LO2, LCH4} × radius {1, 2, 4} m × every environment
      preset in the register × fill {0.90, 0.95} × closures {vented, surface (anchor),
      homogeneous} × definitions {fair, report-1}, at P_vent = 3 bar. Add P_vent = P_base
      as a second slice.
- [ ] Map script: t* over radius × environment for each propellant and closure, plus a
      **difference map** (homogeneous minus surface) showing where the mixing assumption
      changes the answer. Bands drawn as bands (both edges), never one edge.
- [ ] Target: the default grid finishes in under 10 minutes on a laptop. Multiprocessing
      only if needed.
- [ ] One paragraph in the status log: where in the map closing the tank pays, where the
      closure choice flips the architecture, and which cells are flagged.

### WP7 — App v2, trimmed (PHASE2 WP8)

- [ ] `3_Crossover_Map.py`: heatmap of t* over two chosen axes; closure and definition
      selectors; difference map; hover shows designs, band edges and flags. Loads the
      latest saved sweep.
- [ ] `4_Validation.py`: bracket plot per dataset; MHTB comparison; inside/outside table.
- [ ] Band display on the existing pages (edges, not one value).
- [ ] `AppTest` for each new page.
- [ ] Sensitivity and register pages, and the compare tray, only if time remains.

### WP8 — Report 3 outputs (requires Gate B; finishes at Gate C)

- [ ] `make_figures.py` regenerates every figure and table Report 3 needs, including the
      Phase 1 and Phase 2 ones whose numbers changed: architecture, mass vs duration with
      band (old Fig. 5.1), hold times, fair-trade table (propellant × closure ×
      definition), controller and wall-penalty tables, sensitivity table, benchmark
      table, bracket plots, MHTB comparison, crossover map and difference map, and
      `results_macros.tex` with every number the text quotes.
- [ ] Every figure: lettering at least 3 mm tall at printed size; SI with US units
      (secondary axis or labels); no title text baked into the image.
- [ ] Gate C check: refuse to write report outputs when `git_dirty` is true or a
      t*-driving parameter is provisional without a range, unless `--draft` (adds a draft
      watermark). Test.
- [ ] Create `report3/` from `report2/` (same class, preamble and SJSU layout; title page
      "Third Written Report"). Chapter files and order:
      1. Introduction (problem, objectives, what each phase did)
      2. Literature review (from Report 2, plus any validation sources added)
      3. Physical model L0–L5 (Phase 1; from Report 1)
      4. Closed-tank trade (Phase 2; from Report 2 Ch. 3, with D1 and D3)
      5. The tool (Phase 2–3; app pages)
      6. Verification and validation (tests; bracket check; MHTB)
      7. Results (corrected baseline crossovers and bands; sensitivity; benchmark;
         crossover map)
      8. Discussion (answers to Objectives R and E)
      9. Limitations and Spring 2027 plan
      Appendices: hand check (recomputed), derivations, parameter register, test list.
- [ ] Wire every number in the chapter files to `results_macros.tex`; mark any sentence
      whose number no longer holds with `% CHECK:` so the owner can find it. **Chapter
      prose is the owner's**: do not write new narrative text beyond captions, table
      notes and the `% CHECK:` markers.
- [ ] `scripts/build_docx_report3.py` from `build_docx_report2.py` (paths, title,
      chapter list). Keep its table-width, equation and package-cleanup fixes, and add one:
      equation tables get no borders (Report 2's Word print showed a rule under every
      numbered equation).
- [ ] Rebuild: `latexmk -pdf CryoSand_ThirdReport.tex`, then the Word build.

### WP9 — 2-D wall port (optional; otherwise Spring 2027)

- [ ] As PHASE2 WP10: axisymmetric ThermoSand port into `l2_wall.py`, radiative boundary
      via h_r = εσ(T² + T∞²)(T + T∞), iterated; tests `test_robin_limits`,
      `test_2d_matches_1d_slab`; report the wall resistance number as negligible.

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
  specific mass, MLI k_eff, P_base, σ_allow and SF.
- Digitize Aydelott, Lin and Van Dresar pressure histories and the MHTB heat-flux and
  boil-off data into `data/validation/`, with figure/table citations.
- Supply capacity–efficiency points if the η(Q) option is to be used.
- All git operations; commit before Gate C so outputs are clean.
- Report prose, and a check of the program's policy on AI assistance before submission.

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

- [ ] All tests green, including the WP1 anchor tests and, if MHTB data is in,
      `test_boiloff_published`.
- [ ] t* for LH2, LO2 and LCH4 under every closure and both definitions, as bands, with
      the anchor solved per design and a sensitivity band.
- [ ] The P_vent = P_base case run and reported.
- [ ] Bracket check and MHTB checks run on every supplied dataset, results recorded either way.
- [ ] Crossover map and difference map generated from a committed tree.
- [ ] Report 3 builds to PDF and Word from `report3/`, every number from `results_macros.tex`.
- [ ] PROJECT.md matches the code.

## 11. Status log

| Date | Session | Done | Notes |
|---|---|---|---|
| 2026-12-05 | planning | PHASE3.md written | Start: 80 passed / 1 skipped at `0fdfe3e` (dirty). PHASE2 WP0–WP4 done; WP5 partial (controller, struts, foam); WP6–WP10 not started |
