# Phase 0 technical reliability audit — current risk register

Audit date: 2026-12-17. This current-state assessment supersedes the November 25, 2026 snapshot retained below. Confirmed defects/limitations are separated from potential risks and design recommendations. No corrections were implemented.

## Confirmed defects and implementation limitations

### C1 — Financial, environmental, and decision outputs are unavailable

- **Affected:** [`src/gls/finance/block.py`](../../src/gls/finance/block.py), `run`; [`src/gls/environment/block.py`](../../src/gls/environment/block.py), `run`; [`src/gls/evaluation/block.py`](../../src/gls/evaluation/block.py), `run`; [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `run`.
- **Description:** B5 and B6 return stub contracts filled with NaN. B7 produces limited scalar percentiles but leaves `ranking=None` and `stub=True`.
- **Evidence:** Direct implementation; base chain checks skip sources/uses and DSCR; check output lists these blocks as stubs.
- **Severity:** Critical for investment, financial viability, environmental comparison, or alternative-selection claims; High for repository maturity.
- **Recommended correction:** Implement and validate B5/B6/B7 only after validated B4 quantities, actor perimeter, financial assumptions, environmental factors and missing-data policy; validate against independent worked examples.
- **Dependencies/consequences:** No NPV/IRR/DSCR/tariff gap/VfM/environmental ranking can be concluded. Successful CLI exit is not decision support.

### C2 — Design contract reports a design object without physical capacity

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `size_design`; [`src/gls/contracts.py`](../../src/gls/contracts.py), `Design.validate`; [`src/gls/checks/model_checks.py`](../../src/gls/checks/model_checks.py), `check_capacity`.
- **Description:** Design demand percentile is computed, but yard area, berth length and berth count are NaN and `stub=True`. Validation checks only percentile range and nonempty demand dictionary.
- **Evidence:** Direct code; check 6 skips all eight alternatives because offered capacities are unavailable.
- **Severity:** High.
- **Recommended correction:** Distinguish demand design basis from physical design completion; require finite, physically validated capacities before downstream use.
- **Dependencies/consequences:** B4 quantities and capacity sufficiency cannot be verified; infrastructure costs/service claims may be misread as completed design.

### C3 — B2 base calibration is outside tolerance on Ruta 3

- **Affected:** [`src/gls/network/sizing.py`](../../src/gls/network/sizing.py), `size`/`_size_pure`; [`src/gls/checks/network_checks.py`](../../src/gls/checks/network_checks.py), `check_calibration`.
- **Description:** Base plan calculates 17.7 annual calls / 7,163 t on Ruta 3 against 11 / 4,455 t observed, +61%, compared with configured tolerance ±5%.
- **Evidence:** Reproduced in `gls.checks base`.
- **Severity:** High.
- **Recommended correction:** Reconcile official island/route cargo and route ownership with primary manifests before changing calibration assumptions.
- **Dependencies/consequences:** Affects calls, route volumes, fleet and hub/port sizing; causal attribution to provisional island split is not confirmed.

### C4 — B3 load variability does not match the available proxy target

- **Affected:** [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/operations/sim.py`](../../src/gls/operations/sim.py), `simulate`; [`src/gls/checks/operations_checks.py`](../../src/gls/checks/operations_checks.py), `check_load_variability`.
- **Description:** Simulated CV is 0.10 principal and 0.09 Ruta 3 versus approximate targets 0.19 and 0.23. The check labels targets approximate, based on monthly per-vessel data, not call-level observations.
- **Evidence:** Base model-check warning; history-dependent variability test skips without `data/raw`.
- **Severity:** High for service-percentile/calibration use; target is itself a proxy, so causal defect is not established.
- **Recommended correction:** Obtain dated per-call manifest weights and validate both target and simulation against held-out observations before calibrating.
- **Dependencies/consequences:** May alter vessel occupancy, backlog, delivery intervals and service tails.

### C5 — Four of eight base alternatives are not simulated

- **Affected:** [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/operations/patterns.py`](../../src/gls/operations/patterns.py), `build_lines`; [`data/inputs/input_registry.csv`](../../data/inputs/input_registry.csv), RoRo/LoLo vessel capacity inputs.
- **Description:** 3-RORO, 3-LOLO, 4-RORO and 4-LOLO remain unsimulated because vessel capacity values are missing. Feeder simulation code exists, so the older statement that no hub feeder is implemented is stale; current limitations are data coverage and partial simulation outputs.
- **Evidence:** `B3.alternativas_simuladas` warning; tests exercise feeder paths with supplied inputs.
- **Severity:** High.
- **Recommended correction:** Supply validated vessel/operational data, expose per-case completeness and block comparisons when coverage is unequal.
- **Dependencies/consequences:** Four of eight cases cannot support comparable operating/cost results. Fuel and ABG queue remain NaN by design/pending data.

### C6 — Cost structure schema, validator and tests contradict the current margin rule

- **Affected:** [`data/inputs/costs/opex_structure.csv`](../../data/inputs/costs/opex_structure.csv), OX047; [`src/gls/config/sources/cost_structure.py`](../../src/gls/config/sources/cost_structure.py), `TRAMOS`/`validate`; [`src/gls/checks/model_checks.py`](../../src/gls/checks/model_checks.py), `check_cost_structure`; [`tests/test_cost_structure.py`](../../tests/test_cost_structure.py), two tests.
- **Description:** December 16 B4 notes define one end-to-end margin in tramo `general`; live CSV uses `general`; model check accepts and reports this. However `TRAMOS` excludes `general`, validator enforces maritime-only, and tests expect `maritimo`.
- **Evidence:** Full test run: 2 failures. `validate()` returns invalid-tramo and maritime-only issues; test expects actual `['general']` to equal `['maritimo']`. Base model check passes its separate general-margin rule.
- **Severity:** High for data-contract integrity; Medium for current calculation because code/data and recent specification agree on `general`, validator/tests are stale.
- **Recommended correction:** Reconcile authoritative margin definition across specification, CSV vocabulary, validator, check and tests in a later implementation phase. Preserve current expected results during this audit.
- **Dependencies/consequences:** Cost-structure validation fails; tools/tests disagree about accepted cost data.

### C7 — B2↔B3 iteration and system-cost optimization are not implemented

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `run`.
- **Description:** `net.fleet.max_iterations` repeats identical B2→B3 calls using same design demand; no convergence test, contour-based feedback, fleet/frequency update or B4 cost objective occurs. Orchestrator docstring explicitly says this remains unimplemented.
- **Evidence:** Direct loop/code and log text.
- **Severity:** High.
- **Recommended correction:** Keep this labeled as repeated evaluation until validated design, operational outputs and an optimization objective support a genuine iterative solver.
- **Dependencies/consequences:** Fleet plan is not a converged least-system-cost solution and should not be described as optimized.

### C8 — Cost totals have incomplete coverage

- **Affected:** [`src/gls/costs/block.py`](../../src/gls/costs/block.py), `run`; [`src/gls/checks/model_checks.py`](../../src/gls/checks/model_checks.py), `check_cost_coverage`.
- **Description:** B4 now emits cost lines/values but 1–23 lines remain pending per alternative; pending values include OX066, B3 fleet drivers and RoRo/LoLo LOA. Complete totals are unavailable when required lines are pending.
- **Evidence:** Base check counts by alternative; direct code returns `CostFrame`, not an empty stub.
- **Severity:** High for comparative cost claims.
- **Recommended correction:** Close or classify each material pending cost/quantity and report coverage by value/category, not line count alone.
- **Dependencies/consequences:** Incomplete OpEx/CapEx propagates to lifecycle comparison; B5 remains stub regardless.

## Potential risks and design recommendations (not confirmed numerical defects)

### P1 — Monte Carlo distribution is conditional and likely narrower than declared decision use

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `run`, `_bootstrap`, `_events`, `level_noise`; [`src/gls/checks/demand_checks.py`](../../src/gls/checks/demand_checks.py), `check_layers`; `data/scenarios/base.yaml`.
- **Description/evidence:** Base warning lists five inactive layers; raw history absent. Growth rates fixed, category/island shares not Dirichlet-sampled, events absent, no block bootstrap. This confirms conditional coverage, not that any particular percentile is wrong.
- **Severity:** High.
- **Recommended correction:** Validate distributions/dependencies against primary data; label quantiles conditional on active uncertainty. Do not invent parameters.
- **Dependencies/consequences:** Requires reviewed histories and justified distribution/dependence inputs; design and downside/capacity quantiles may change materially.

### P2 — Demand growth assumption is materially below the recent historical rate

- **Affected:** [`src/gls/checks/model_checks.py`](../../src/gls/checks/model_checks.py), `check_implied_growth`; scenario demand pathways.
- **Description/evidence:** Check compares SPTMF 2019–2025 4.7%/year with model mean 2025–2035 0.8%/year, 3.8 percentage points apart vs ±1% tolerance. This is an explicit assumption break requiring explanation, not a programming defect.
- **Severity:** High.
- **Recommended correction:** Document why recent load growth is not extrapolated, test the supply-constrained/repressed-demand interpretation, and present evidence-based bounds.
- **Dependencies/consequences:** Influences capacity and long-horizon demand, costs and resilience.

### P3 — Input basis and allocation remain provisional

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `island_split`, `base_mix`; registry inputs; B2 calibration.
- **Description/evidence:** Checks/input status flag cargo weight basis (net/gross) and provisional island allocation; OIM 2019 category mix is applied to SPTMF 2025 total. Base-year reproduction is an accounting construction, not independent validation.
- **Severity:** High.
- **Recommended correction:** Obtain official 2025 category/island data and reconcile weight basis with primary SPTMF/OIM records.
- **Dependencies/consequences:** Changes route/category forecasts, sizing and calibration.

### P4 — Random streams are reproducible but not governed by one scenario seed

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `run`; [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/costs/block.py`](../../src/gls/costs/block.py), `_sampler`; scenario seed config.
- **Description/evidence:** B1 uses scenario seed; B3 uses `ops.sim.seed`; B4 uses `cost.mc.seed` plus ID. Paired n=5 rerun gave equal B1/B3/B4 arrays, but scenario seed does not govern every stream. This may be intentional common-random-number design.
- **Severity:** Medium.
- **Recommended correction:** Publish named stream seeds in result metadata and test repeatability, stream independence, seed sensitivity and common random numbers explicitly.
- **Dependencies/consequences:** Needed for reproducible scenario comparisons and explaining output changes.

### P5 — Contract validation is structural, not fully semantic or unit-aware

- **Affected:** [`src/gls/contracts.py`](../../src/gls/contracts.py), `Cube.validate`, `CubeBundle.validate`, `ServicePlan.validate`; [`src/gls/checks/chain_checks.py`](../../src/gls/checks/chain_checks.py), `check_sim_index`.
- **Description/evidence:** Generic checks enforce dimension names, shape, declared unit string and sim index; they do not enforce uniqueness/identity/order of all coordinate labels, field-specific finite/nonnegative constraints, unit conversions or flow conservation. This is a coverage gap, not a demonstrated misalignment in this run.
- **Severity:** Medium.
- **Recommended correction:** Add semantic contracts for coordinates, allowed NaNs, nonnegative quantities and cross-field conservation with explicit units.
- **Dependencies/consequences:** Shape-compatible but semantically misaligned arrays could pass and contaminate downstream results.

### P6 — Aggregation and missingness behavior merits adversarial testing

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `annual_inbound_by_island`, `run`; [`src/gls/checks/model_checks.py`](../../src/gls/checks/model_checks.py), base calibration aggregation; B2/B3 aggregations.
- **Description/evidence:** Production annual helper uses `np.sum`, propagating NaN, but some calibration/planning calculations use `np.nansum`/`np.nanmean`. No malformed/partial inbound cube was tested. Silent omission depends on producer and exact slice.
- **Severity:** Medium.
- **Recommended correction:** Test all-NaN and partially missing inbound slices and define completeness policy before aggregation.
- **Dependencies/consequences:** Could understate route loads or make calibration summaries appear more complete than source data.

### P7 — Documentation status is inconsistent across project layers

- **Affected:** [`README.md`](../../README.md), [`docs/model_spec.md`](../model_spec.md), [`docs/demand_model.md`](../demand_model.md), [`docs/b4_model_spec.md`](../b4_model_spec.md), [`CLAUDE.md`](../../CLAUDE.md), implementation/tests.
- **Description/evidence:** Architecture v0.2 describes intended stubs/optimization, while newer specs/code reflect B2/B3/B4 work; demand docs retain older regression/sensitivity narratives despite current scenarios using `intensity_driver: fixed`; B4 whole-chain margin conflicts with old validator/test rules. Stale November audit text also says B4 is empty and feeders absent.
- **Severity:** Medium.
- **Recommended correction:** Maintain a single dated implementation-status table and resolve precedence/decisions before code/test changes.
- **Dependencies/consequences:** Readers may rely on obsolete behavior, assumptions or validation results.

### P8 — One-year operating evaluation does not establish horizon-wide operational reliability

- **Affected:** [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`docs/b3_model_spec.md`](../b3_model_spec.md), §1/limitations.
- **Description/evidence:** B3 simulates selected `ops.sim.eval_year` for each demand simulation, not full annual sequences over concession horizon. Multiple fields remain NaN and four cases are not simulated.
- **Severity:** Medium to High depending on intended use.
- **Recommended correction:** Validate that evaluation year/metrics answer the decision question; extend temporal simulation only when supported by data/use case.
- **Dependencies/consequences:** Long-run operations, replacements, climate/disruptions and evolving fleet/service may not be represented.

## Earlier snapshot items now stale

The November report text below is preserved as historical context, but assertions that B4 emits an empty frame, B4–B6 are all stubs, hub feeders are not simulated, and base check has six warnings are superseded by this December run. B5/B6 remain stubs; B4 is implemented but incomplete; feeders have partial code/tests; current checks are 15 WARN and five SKIP.

---

# Preserved November 25, 2026 audit snapshot

# Phase 0 — model integrity and risk register

Audit date: 2026-11-25. Findings distinguish **confirmed defects** (reproduced by code behavior/check output) from **potential risks** (conditions or assumptions needing validation). No corrections were implemented.

## Confirmed defects and limitations

### R1 — Core decision chain is not implemented

- **Affected:** [`src/gls/costs/block.py`](../../src/gls/costs/block.py), `run`; [`src/gls/finance/block.py`](../../src/gls/finance/block.py), `run`; [`src/gls/environment/block.py`](../../src/gls/environment/block.py), `run`; [`src/gls/evaluation/block.py`](../../src/gls/evaluation/block.py), `run;` [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `run`.
- **Description/evidence:** B4 emits an empty `CostFrame`; B5 and B6 return NaN-filled contracts; B7 only calculates scalar percentiles and returns `ranking=None`, `stub=True`. Base execution lists B4–B6 and B7 as stubs; checks 6–8 skip. The output cannot support cost, finance, environment, or alternative selection.
- **Severity:** Critical.
- **Recommended correction:** Implement and validate blocks in dependency order with independent unit and integration references; do not treat a clean chain/CLI exit as a model result.
- **Dependencies/consequences:** Requires validated costs, operational quantities, actor/perimeter rules, financial assumptions and environmental factors. Until then no project NPV/IRR/DSCR, tariff gap, VFM, environmental comparison, or decision ranking is available.

### R2 — Design phase reports demand sizing as successful while all physical capacities remain NaN

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `size_design`; [`src/gls/contracts.py`](../../src/gls/contracts.py), `Design.validate`.
- **Description/evidence:** `size_design` computes a demand percentile but sets yard, berth and berth-count values to NaN and `stub=True`. `Design.validate()` checks only percentile range and nonempty demand dictionary, not stub status or finite physical sizing values. The chain therefore proceeds with an incomplete design, and check 6 skips.
- **Severity:** High.
- **Recommended correction:** Make stage status explicit and prevent downstream interpretation as a completed design until required capacities are finite and validated.
- **Dependencies/consequences:** B2/B3 sizing and B4 CapEx need physical quantities; premature design use can understate investment or service shortfall.

### R3 — Base Monte Carlo understates uncertainty relative to the stated model design

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `run`, `_bootstrap`, `_events`; [`src/gls/checks/demand_checks.py`](../../src/gls/checks/demand_checks.py), Monte Carlo layer check.
- **Description/evidence:** Confirmed by `demanda.capas_montecarlo` warning: no Dirichlet composition/island split, no block bootstrap (history absent), no extraordinary events, and fixed growth rates. Only configured level noise/regime pathways vary in the base run. Percentile outputs omit these uncertainties.
- **Severity:** High.
- **Recommended correction:** Obtain/validate history and defensible distribution parameters, activate layers where evidence supports them, and explicitly label conditional quantiles when layers remain excluded. Do not invent distributions.
- **Dependencies/consequences:** Requires client historical cargo data and calibration choices. Capacity percentiles and financial downside/upside bands may materially change.

### R4 — B2 Ruta 3 calibration exceeds allowed tolerance

- **Affected:** [`src/gls/network/sizing.py`](../../src/gls/network/sizing.py), `_size_pure`; [`src/gls/checks/network_checks.py`](../../src/gls/checks/network_checks.py), `check_calibration`.
- **Description/evidence:** Base model predicts 17.7 Ruta 3 calls (7,163 t) against 11 observed calls (4,455 t), +61%; check tolerance is ±5%. Check itself identifies provisional Isabela allocation or main-route service as possible causes. This is a confirmed calibration mismatch; its causal explanation is not confirmed.
- **Severity:** High.
- **Recommended correction:** Reconcile island-level SPTMF volumes and vessel-route assignment with primary data; recalibrate only after resolving route ownership and weigh basis.
- **Dependencies/consequences:** Depends on official island/route split. Affects vessel frequency, fleet, port capacity, and operating comparison of all alternatives.

### R5 — B3 load variability does not reproduce observed variability

- **Affected:** [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/operations/sim.py`](../../src/gls/operations/sim.py), `simulate`; [`src/gls/checks/operations_checks.py`](../../src/gls/checks/operations_checks.py), `check_calibration`.
- **Description/evidence:** Calibration reports principal per-call CV 0.10 vs observed 0.19 (−49%) and Ruta 3 0.09 vs 0.23 (−61%), both beyond ±15%. B3 distributes monthly demand into daily values and schedules departures, but current process does not reproduce observed load dispersion.
- **Severity:** High.
- **Recommended correction:** Validate shipment arrival process, departure jitter, capacity/backlog and calibration data; add an independent distributional calibration target before using service percentiles.
- **Dependencies/consequences:** Requires reliable monthly/call-level manifests and a clarified model of cargo accumulation. Affects vessel occupancy, delivery frequency, queues and service reliability.

### R6 — B3 only serves a subset of modeled alternatives and outputs partial metrics

- **Affected:** [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/operations/patterns.py`](../../src/gls/operations/patterns.py), `build_lines`; [`src/gls/operations/sim.py`](../../src/gls/operations/sim.py), `simulate`.
- **Description/evidence:** `B3.alternativas_simuladas` warns that four alternatives are unsimulated due to pending parameter values; the C hub feeder is not yet simulated. Fuel, yard inventory, dwell and ABG queue stay NaN by explicit design. B3 models one evaluation year and omits climate and explicit truck/barge queues.
- **Severity:** High.
- **Recommended correction:** Close required data requests and implement supported transfer/feeder cases; retain explicit unsimulated state and prevent cross-alternative rankings until coverage is comparable.
- **Dependencies/consequences:** Depends on new-vessel capacity/speed, terminal productivity, receiving windows, feeder/transfer operation and client operational data. Incomplete alternative coverage biases comparisons.

### R7 — `np.nansum` converts unknown inbound quantities to zero in annual aggregation

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `annual_inbound_by_island`; [`src/gls/operations/block.py`](../../src/gls/operations/block.py), monthly aggregation in `run`.
- **Description/evidence:** `np.nansum` is used to aggregate over month/category. If any required inbound cells are missing, they are silently omitted and an all-NaN slice becomes zero. This conflicts with the repository's stated rule that unknown values remain NaN, although the current base inbound cube cells were finite (14,208,000 finite of 17,760,000; remaining values are known outbound NaNs).
- **Severity:** Medium.
- **Recommended correction:** Validate completeness for required inbound slices before summing; distinguish structural NaNs (outbound not modeled) from unknown inbound data and propagate unknown totals.
- **Dependencies/consequences:** May affect B2 design/route loads and B3 monthly demand if missing inputs enter inbound cells.

### R8 — Windows CLI output fails under default cp1252 console encoding

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `main`; [`src/gls/checks/__main__.py`](../../src/gls/checks/__main__.py), `main`.
- **Description/evidence:** Both commands computed results, then raised `UnicodeEncodeError` printing `σ` under cp1252. Both succeeded when rerun with `PYTHONUTF8=1`.
- **Severity:** Low.
- **Recommended correction:** Use encoding-safe output or avoid relying on terminal encoding for check/run results; add Windows default-console CLI smoke coverage.
- **Dependencies/consequences:** Affects Windows users with legacy console encoding; can obscure completed output and return exit code 1 despite successful computation.

### R9 — Orchestrator does not implement its documented fleet convergence/optimization loop

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `run`.
- **Description/evidence:** Spec/docstring promises B2↔B3 iteration until contour requirements are met at minimum system cost. Current loop repeats the same design inputs and B2/B3 calls up to `net.fleet.max_iterations` without checking contour compliance, changing fleet/frequency or selecting a cost objective; then proceeds to B4 stub. In practice, B3 values are not fed back to B2.
- **Severity:** High.
- **Recommended correction:** Implement a convergence criterion and a finite candidate/optimization policy, or clearly label the current loop as non-optimizing orchestration.
- **Dependencies/consequences:** Requires functional B3, design capacity and cost calculations; otherwise fleet and service claims are unsupported.

## Potential risks and design recommendations

### R10 — Island allocation and weight basis remain provisional

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `island_split`, `run`; [`data/inputs/input_registry.csv`](../../data/inputs/input_registry.csv), cargo base/share inputs.
- **Description/evidence:** Run notes confirm provisional island shares and application of OIM 2019 gross-weight composition to SPTMF 2025 total whose net/gross basis is unresolved. This is acknowledged, not a code defect.
- **Severity:** High.
- **Recommended correction:** Obtain official 2025 island allocation, cargo category mix, and reconciled weight basis; maintain source/year/status metadata.
- **Dependencies/consequences:** Drives B2 route volumes, calibration, infrastructure and alternative selection.

### R11 — Scenario seed does not govern operations randomness

- **Affected:** [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `run`; [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`; [`src/gls/config/scenario.py`](../../src/gls/config/scenario.py), `Simulation`.
- **Description/evidence:** Demand uses scenario seed; B3 creates a separate RNG using `ops.sim.seed`, default 20261124. Same inputs repeat exactly (confirmed), but changing the advertised scenario seed does not necessarily change B3 departure jitter. Separate streams can be intentional/common-random-number design, but that contract is not explicit in scenario reporting.
- **Severity:** Medium.
- **Recommended correction:** Document and report all RNG streams/seeds, or derive named deterministic streams from the scenario seed and alternative/simulation indices.
- **Dependencies/consequences:** Affects sensitivity comparisons, replayability and ability to attribute output changes to input changes.

### R12 — Cross-field contracts do not fully enforce coordinate identity or numerical validity

- **Affected:** [`src/gls/contracts.py`](../../src/gls/contracts.py), `Cube.validate`, `CubeBundle.validate`; [`src/gls/checks/chain_checks.py`](../../src/gls/checks/chain_checks.py), `check_sim_index`.
- **Description/evidence:** Per-cube validation checks dimension names, shape and nonempty unit. Shared simulation checks compare `sim` coordinates only. Other shared coordinate labels/order, duplicate labels, finite/nonnegative values and data-type constraints are not generically enforced. B2 `ServicePlan.validate` similarly checks family/legs/inviability but not flow conservation or numeric integrity.
- **Severity:** Medium.
- **Recommended correction:** Extend contract validation with unique coordinate labels, exact shared-index equality, field-specific NaN allowance, valid ranges, and unit-aware cross-field invariants.
- **Dependencies/consequences:** Can otherwise permit shape-compatible but misaligned values to pass and contaminate downstream calculations.

### R13 — Input distributions and independence assumptions need empirical justification

- **Affected:** [`src/gls/stats.py`](../../src/gls/stats.py), `sample`; [`src/gls/demand/block.py`](../../src/gls/demand/block.py), `level_noise`, `visitor_growth`, `intensity_growth`.
- **Description/evidence:** Distribution implementations are deterministic under a fixed generator and bounds convention is documented, but no parameter correlations/copula are applied. Growth, visitor level and consumption level may co-move; current independent draws can misstate tail risk. This is a modeling risk, not an established numerical defect.
- **Severity:** Medium.
- **Recommended correction:** Elicit/test dependence using primary time series or expert ranges; document the implied independence and compare correlated sensitivity cases.
- **Dependencies/consequences:** Requires additional data/calibration and may widen or shift joint demand tails.

### R14 — Two averaging/selection operations may hide demand structure

- **Affected:** [`src/gls/orchestrator.py`](../../src/gls/orchestrator.py), `run` and `size_design`; [`src/gls/operations/block.py`](../../src/gls/operations/block.py), `run`.
- **Description/evidence:** Design takes each simulation's maximum annual demand over a 37-year horizon, then its percentile; operations use one selected year and derive line parameters from mean annual island demand across simulations. These choices are documented for the current phases, but long-horizon maximum selection and mean-based line derivation need independent validation against the intended capacity/service policy.
- **Severity:** Medium.
- **Recommended correction:** Add reference tests and decision review for horizon-wise maximum, percentile order, evaluation year, and whether routing/fleet should use per-simulation flows.
- **Dependencies/consequences:** Influences design peaks, frequency and downstream service calculations.

### R15 — Documentation and code status are out of sync

- **Affected:** [`README.md`](../../README.md), [`docs/model_spec.md`](../model_spec.md), [`CLAUDE.md`](../../CLAUDE.md), compared with B2/B3 modules and recent specs.
- **Description/evidence:** README still labels all B1–B7 as stubs except demand/percentiles; newer code/specs show B2 implemented and B3 partially implemented. Meanwhile orchestrator's fixed loop is described as convergence and the B2 report contains older/updated calibration figures in separate places. Documentation discrepancy is confirmed.
- **Severity:** Medium.
- **Recommended correction:** After technical decisions, maintain one status matrix and update overview/spec text to match tested behavior, including explicit partial coverage and data dependencies.
- **Dependencies/consequences:** Users can overestimate functionality or rely on stale calibrations.

### R16 — Statistical calibration routines require review for sparse/missing categories

- **Affected:** [`src/gls/demand/calibration.py`](../../src/gls/demand/calibration.py), `residuals`, `_alpha`, `calibrate`.
- **Description/evidence:** `residuals()` replaces infinite and missing log residuals with 0.0; sparse/missing category-month cells can therefore become neutral residuals. `_alpha()` uses median component-wise moment estimates. These may be reasonable safeguards, but they can erase missing-data distinctions and are not validated against independent reference calibration.
- **Severity:** Medium.
- **Recommended correction:** Preserve missingness until an explicit policy handles it, report cell coverage, and test estimator bias/robustness on synthetic and observed data.
- **Dependencies/consequences:** Affects bootstrap dispersion and Dirichlet uncertainty when historical files are supplied.

## Non-issues confirmed in this audit

- Same base inputs and seeds produced exactly repeatable B1 demand in this environment.
- Contract checks 1–3, block isolation and shared simulation index passed for the current run.
- Base year inbound volume is 87,563 t by construction and calibrates within the configured total/island/category checks; this does not resolve provisional allocations or validate forecast paths.
- No finding here authorizes or implements a correction.
