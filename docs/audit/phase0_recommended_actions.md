# Phase 0 technical reliability audit — recommended actions

Audit date: 2026-12-17. This current action plan supersedes the November 25, 2026 plan preserved below. No corrections were implemented in this phase.

## 1. Reconcile contracts and input evidence

1. Resolve the whole-chain margin rule across `docs/b4_model_spec.md` §13.1, OX047/`opex_structure.csv`, `cost_structure.validate()`, `B4.estructura`, and two failing tests. Current code/data/check support tramo `general`; validator/tests require `maritimo`. Establish intended contract, then update affected artifacts together in a later implementation phase. Do not change assertions merely to pass. **Consequence:** source validation fails and tools/tests disagree about accepted cost data.
2. Obtain official 2025 freight by island, route, category and weight basis; reconcile OIM category mix with the SPTMF base. **Evidence:** B2 Ruta 3 +61% discrepancy and open base-basis warning. **Consequence:** routes, fleet and capacity remain provisional.
3. Confirm APP/OPG perimeter and concession start/length with MIT/D&O. **Evidence:** scenario check flags four open decisions including perimeter and 2028/35-year assumptions. **Consequence:** actor cashflows and B5 cannot be defined reliably.

## 2. Establish defensible demand uncertainty

4. Supply historical monthly and call-level cargo data with coverage, source, weight basis, island/category mapping and missing-data metadata. Keep outside version control where required. **Evidence:** raw history unavailable; two tests skip; B3 variability proxy differs from target. **Consequence:** monthly and per-call dispersion remains uncalibrated.
5. Review the demand growth break (recent observed 4.7% vs modeled 0.8% for 2025–2035), explain whether new vessel capacity captures repressed demand, and quantify defensible alternatives. **Consequence:** long-run demand/capacity is sensitive to this decision.
6. Specify and validate only evidence-based distributions, correlations, regime probabilities and events; publish active uncertainty layers in every output. **Evidence:** five layers are disabled in base; no general cross-driver correlation model. **Consequence:** current Monte Carlo percentiles are conditional and may understate joint tails.

## 3. Close design and operational validation before comparisons

7. Complete physical Design quantities (yard, berth, berths) and test capacity against demand percentiles with independent calculations. **Evidence:** physical design values are NaN/stub and check 6 skips. **Consequence:** capacity adequacy is not demonstrated.
8. Reconcile B2 route loads/calibration and B3 service variability using independent observations; add held-out calibration cases. Do not tune against only the same data used to derive assumptions.
9. Resolve missing RoRo/LoLo vessel data and B4 LOA/cost dependencies; publish a case-by-case completeness matrix. **Evidence:** four of eight alternatives not simulated; 1–23 cost lines pending in every case. **Consequence:** current comparisons cover unequal technical and cost scope.
10. Implement genuine fleet/contour/cost iteration only after design, operations and cost quantities are validated. Until then label `max_iterations` as repeated evaluation, not optimization.

## 4. Complete downstream blocks with verification gates

11. Resolve B4 line coverage and the cost structure rule; validate unit conversions, indirect-cost bases, replacement timing and transfer treatment against independent worked examples.
12. Implement B5 cashflows, discounting, perimeter/actor allocation, tariff, IRR, DSCR and value-for-money only after B4 inputs and project perimeter are settled. Add balance and invariant tests.
13. Implement B6 with traceable emissions/impact factors, units, exclusion thresholds and approved shadow prices. Do not synthesize missing environmental data.
14. Implement B7 ranking, robustness and risk outputs only after candidate metrics are defined, coverage is comparable and missing values have an explicit policy.

## 5. Reliability coverage and release criteria

15. Add metamorphic tests for mass conservation, coordinate alignment, units, missing/partial inputs, zero demand, event overlap, route/fleet limits and capacity overflow.
16. Add reproducibility tests for repeated runs, changed seeds, independent named streams, common random numbers across alternatives, and supported dependency/platform versions. Compare NaNs semantically in result contracts rather than with ordinary Python equality.
17. Add independent golden/reference calculations per implemented block and at least one full-chain case with complete inputs. Keep each unavailable block explicitly marked stub/partial.
18. Align README, demand docs, model specs, validator, checks and tests to one dated source of truth; retain older decisions as dated history rather than active instructions.

## Recommended completion gates

- No unresolved Critical finding for intended use; for investment/selection use, B5–B7 must produce validated outputs and B3/B4 alternative coverage must be comparable.
- Every model-check skip is resolved with evidence or explicitly accepted; every warning has an owner/decision.
- Suite passes without changing assertions merely to pass; update tests only when authoritative requirements change and are reviewed.
- Run metadata contains code revision, dependency versions, input hashes/versions, scenario and all RNG stream seeds.
- Independent reference values and repeat-run/seed-sensitivity results are documented.

---

# Preserved November 25, 2026 audit snapshot

# Phase 0 — recommended actions (no implementation in this phase)

Recommendations are sequenced to reduce the chance of building financial or decision outputs on unvalidated operational inputs. No changes were made as part of this audit.

## 1. Resolve data and model perimeter first

1. Obtain official island- and route-level 2025 cargo volumes, category mix and source weight basis (net/gross), and reconcile the Ruta 3 mismatch. **Evidence:** `B2.calibracion_escalas_2025` warns +61%; model notes mark split/weight basis provisional. **Dependencies:** SPTMF/OPG data and vessel-route assignment. **Consequence if deferred:** route sizing, fleet and infrastructure remain materially uncertain.
2. Confirm APP perimeter, concession horizon/start, and who owns/operates OPG functions. Confirm environmental valuation factors and pending client requirements. **Evidence:** scenario warning lists four open decisions. **Dependencies:** MIT/D&O/CAF decisions. **Consequence if deferred:** finance and comparison boundaries cannot be defined.
3. Supply reviewed historical monthly cargo series in the expected format, with source, weigh basis, category/island coverage and coverage calendar. **Evidence:** base history path is not available; block bootstrap is disabled. **Dependencies:** client data plus validation by ALG. **Consequence if deferred:** uncertainty bands exclude historical seasonality/dispersion layers.

## 2. Establish B1 numerical integrity and uncertainty governance

4. Validate all stochastic inputs and layers against historical holdouts; document units, bounds semantics, distributions and dependence assumptions. Add evidence-based Dirichlet parameters, bootstrap exclusions, growth uncertainty and event processes only where supported. **Affected:** `gls.demand.block`, `gls.stats`, demand checks. **Consequence:** P10/P50/P90 and capacity design may move when currently absent uncertainty is represented.
5. Add missingness-aware inbound aggregation and coordinate/range/unit contract checks before expanding the model. **Affected:** `annual_inbound_by_island`, B3 monthly aggregation, `Cube.validate`, `check_sim_index`. **Consequence:** avoids silent conversion of unknown required values to zero or alignment errors.
6. Report all RNG streams and seeds in run metadata; derive reproducible, named streams from a scenario seed or explicitly state the independent seed contract. Test both repeatability and intended changes when seeds change.

## 3. Calibrate and complete operational coverage before comparisons

7. Investigate B3 call-level CV discrepancies and B2 Ruta 3 calibration using independent observed datasets; avoid calibrating only to the same data used to configure the model. **Affected:** `operations.simulate`, `operations.patterns`, `network.sizing`. **Dependencies:** call-level cargo/itinerary data. **Consequence:** model service reliability, utilization and fleet can remain biased.
8. Complete missing operational inputs for A1/B1/B/D and the hub-feeder implementation for C; define what constitutes comparable service and disclose unsimulated status. **Affected:** B3 patterns/simulator and input registry. **Consequence:** alternative comparison is not complete until all alternatives have comparable coverage.
9. Implement the documented fleet/service iteration with explicit stopping rule, contour constraints and a cost objective only after B3, design and B4 quantities are validated. **Affected:** orchestrator, network sizing, operations, costs. **Consequence:** current repetition is not optimization and should not be described as such.

## 4. Implement the decision-support chain in dependency order

10. Complete `Design` capacity outputs and validate finite dimensions/capacities before B4 consumes them.
11. Implement B4 cost quantities and fixed-vs-parametric reconciliation with independent benchmarks.
12. Implement B5 cash-flow/discounting, actor/perimeter allocation, tariff, IRR/DSCR and VFM checks.
13. Implement B6 emissions, local impacts and exclusion rules with traceable factors and units.
14. Complete B7 ranking, robustness and risk inputs with tested metric direction, missing-data handling, weights and ties.

For items 10–14, blocks must remain independent and consume validated contracts. **Consequence if sequenced earlier:** financial and environmental conclusions may give false precision while their upstream quantities and coverage remain partial.

## 5. Reliability and user-facing release gates

15. Complete the current pytest run and fix only confirmed defects without changing expected results. Retain the failure as a baseline until root cause is understood.
16. Add unit, integration, synthetic-reference, calibration, metamorphic and reproducibility tests listed in `phase0_test_results.md`; include edge cases for NaNs, units, dimensions, event overlaps, zero demand and incomplete data.
17. Make CLI output encoding-safe on standard Windows consoles; test run/check CLIs in UTF-8 and cp1252 environments.
18. Reconcile README/spec status with code after decisions, distinguishing implemented, partial, stub, and unavailable-input states.

## Suggested exit criteria for Phase 0

- Official/provisional data status is explicit and route allocation is reconciled or represented as a bounded scenario.
- Every non-stub block has independent numeric validation and documented input coverage.
- Tests and model checks complete with recorded failures/warnings/skips; critical failures are resolved or accepted with explicit limitations.
- Deterministic reruns and seed-stream behavior are documented and tested.
- No alternative ranking is presented while B4–B7 remain stub/partial or alternatives have unequal operational coverage.
