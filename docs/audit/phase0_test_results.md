# Phase 0 technical reliability audit — test and model-check results

Audit date: 2026-12-17. This current run supersedes the November 25, 2026 results preserved below. No source, configuration, input, scenario, or test files were changed.

## Environment and commands

- Interpreter: repository `.venv\Scripts\python.exe` (project Python >=3.11; actual interpreter version not captured this run).
- Test: `.venv\Scripts\python.exe -m pytest -q`.
- Model checks: `.venv\Scripts\python.exe -m gls.checks base`.
- Reproducibility: `gls.orchestrator.run` twice on an in-memory copy of `base` with n=5; compare B1 demand, each alternative’s B3 fields and B4 costs using NumPy equality including NaNs; compare B7 percentile dictionaries with Python equality.
- Pytest `--durations` was not specified; only total runtime is available.

## Complete pytest suite

**209 passed, 2 failed, 2 skipped; pytest-reported 348.70 seconds, PowerShell stopwatch 358.47 seconds; exit code 1.** No pytest warning summary was emitted.

Failures (expected results were not changed):

1. `tests/test_cost_structure.py::test_cost_structure_is_valid` — `gls.config.sources.cost_structure.validate()` returns `opex: tramo no válido` and `opex: el margen de operación solo aplica al tramo marítimo`. Current `data/inputs/costs/opex_structure.csv` uses `tramo=general` for the whole-chain margin, per December 16 B4 specification and `gls.checks.model_checks.check_cost_structure`. The CSV validator’s allowed tramos omit `general`, and its old maritime-only rule conflicts with the newer specification. Confirmed contract/document/test inconsistency; first reconcile the governing rule, do not weaken an assertion to force a pass.
2. `tests/test_cost_structure.py::test_no_fleet_capex_and_margin_only_maritime` — actual margin tramo is `['general']`; test expects `['maritimo']`. Stale expectation relative to `docs/b4_model_spec.md` §13.1 (December 16 decision) and model check, which require one end-to-end margin in `general`.

Skipped tests and reasons:

1. `tests/test_dashboard.py::test_excel_replica_matches_saved_results` — `data/raw` team Excel not present/versioned (`Excel del equipo no disponible (data/raw no se versiona)`).
2. `tests/test_operations.py::test_load_variability_with_history` — historical SPTMF monthly data absent (`Sin históricos SPTMF en data/raw: variabilidad por escala sin calibrar`).

The 2 failures identify contradictory cost-structure contracts. There was no warning summary in captured pytest output.

## Model checks: base

**109.36 seconds; exit code 0; summary: 29 PASS, 15 WARN, 0 FAIL, 5 SKIP.** The 1,000-simulation/eight-alternative chain ran. All warnings and skips:

### Warnings (15)

1. `escenario.decisiones_abiertas`: four unresolved decisions — APP perimeter/OPG, start year, 35-year concession horizon, cargo weight basis (net/gross).
2. `demanda.capas_montecarlo`: five layers disabled — Dirichlet category mix, Dirichlet island split, historical block bootstrap, extraordinary events, stochastic growth; dispersion flagged as understated.
3. `B2.calibracion_escalas_2025`: 1-MP Ruta 3 predicts 17.7 calls / 7,163 t versus 11 calls / 4,455 t observed (+61%); the check suggests provisional island split or route assignment as possible causes, not established causes.
4. `B2.patio_hub_insular`: hub yard capacity pending for 4-MP, 4-RORO, 4-LOLO; report gives design flow 50,901 t/year and separately shows base own/feeder flow of 27,968 + 7,163 t/year (+26%); these are different bases, so the base flow should not be read as the design total.
5. `B3.variabilidad_por_escala`: proxy model CV principal 0.10 vs 0.19 and Ruta 3 0.09 vs 0.23; target is approximate by vessel/month and needs dated call-level manifests. No raw history also means monthly resampling is off.
6. `B3.alternativas_simuladas`: 4 configured alternatives not simulated (3-RORO, 3-LOLO, 4-RORO, 4-LOLO) because `net.vessel.roro.capacity_t` / `net.vessel.lolo.capacity_t` are missing.
7–14. `B4.cobertura`: one warning per alternative: 1-MP 1/41 lines pending; 2-MP 7/82; 3-MP 7/117; 3-RORO 23/115; 3-LOLO 23/115; 4-MP 7/107; 4-RORO 22/109; 4-LOLO 22/107. Reasons include OX066, lines inheriting pending drivers, missing B3 fleet, and missing RoRo/LoLo LOA. Totals with pending values remain NaN.
15. `9.crecimiento_implicito_2019_2025`: observed SPTMF growth 4.7%/year; model mean 2025–2035 0.8%/year, 3.8 percentage points apart vs ±1% tolerance. Check notes weight basis homogeneous but unknown.

`B4.estructura` passes and reports one margin in the general chain, overheads by society, and one transfer excluded from system lens. This conflicts with `cost_structure.validate()` and two tests, which enforce maritime-only margin.

### Skips (5)

1. `registro.total_vs_islas`: no total with complete island breakdown.
2. `4a.balance_de_masas`: B1 return outputs/consumption coefficients unavailable.
3. `6.capacidad_vs_demanda_diseno[1-MP,2-MP,3-MP,3-RORO,3-LOLO,4-MP,4-RORO,4-LOLO]`: Design/B2/B3 physical capacity unavailable; cases grouped into one skip.
4. `8a.fuentes_igual_usos[all eight alternatives]`: B5 sources/uses not implemented.
5. `8b.dscr_vs_covenant[all eight alternatives]`: B5 DSCR/covenant comparison not implemented.

### PASS interpretation

Checks 1, 1b, 2 and 3 passed: current contract validation, block import isolation, common sim index, percentile placement (with declared sizing exception). Base-year calibration (check 5) passes because model parameters are constructed from that base total/mix/island allocation. These checks do not independently validate assumptions, physical sizing, full cost, finance or environmental outputs.

## Reproducibility experiment

Two complete in-memory orchestrations (n=5, 15.53 seconds total) with identical scenario/registry: B1 `t`, every configured alternative’s B3 contract fields, and B4 `CostFrame.values` compared exactly equal including NaNs. B5/B6 were stubs. B7 percentile dicts returned `False` under ordinary Python equality; NaN does not equal itself, so this comparison is inconclusive. This establishes same-environment seeded repeatability for tested numeric outputs, not cross-platform/library-version reproducibility or intended seed sensitivity.

## Coverage gaps

Missing reliability evidence includes independent B1/B2/B3 numeric goldens; alternative end-to-end comparisons with matched data coverage; independent history holdout calibration; random stream tests across changed seeds/versions; cross-field coordinate/unit/finite-value invariants; mass conservation under missing/partial inputs; and B4–B7 finance/environment/ranking reference tests. See current risk report for detailed gaps.

---

# Preserved November 25, 2026 audit snapshot

# Phase 0 — tests and model check results

Audit date: 2026-11-25. Commands ran without source or test changes. Durations are wall-clock measurements from PowerShell `Stopwatch`; timings vary with machine load.

## Environment and commands

- `.venv`: Python 3.12.7, pytest 9.2.0; installed dependencies include SimPy 4.1.2.
- Test command: `python -m pytest -q -p no:cacheprovider` using `.venv/Scripts/python.exe`, with `PYTHONDONTWRITEBYTECODE=1`, to avoid pytest cache and bytecode writes.
- Model checks: `python -m gls.checks base`, UTF-8 console enabled.
- Execution smoke check: `python -m gls.orchestrator base`, UTF-8 console enabled.
- Reproducibility check: invoke `orchestrator.run(load_scenario('base'))` twice and compare `DemandCube.fields['t'].values` with `numpy.array_equal(..., equal_nan=True)`.

## Test suite

**Completed: 135 passed, 1 failed, 1 skipped; 151.65 s wall time (pytest reports 146.22 s); exit code 1.** One skipped test. Pytest emitted no additional warnings.

Failure:

- `tests/test_operations.py::test_comparator_reproduces_itinerary` (line 40): expected principal-route `cv_t_per_call` 0.19 ±0.08; observed 0.097959 (lower allowed bound 0.11). This is consistent with the B3 calibration warning from `gls.checks base` (0.10 vs 0.19, −49%). The result is not fixed by weakening the expectation.

An initial attempt using the configured system interpreter failed immediately: `No module named pytest` (0.49 s, exit 1). This was an interpreter-selection error, not a project test result. The repository `.venv` does include pytest and is the interpreter used for the active suite.

## Model checks: `gls.checks base`

Completed in **41.21 s**, exit code 0; summary **26 PASS, 6 WARN, 0 FAIL, 6 SKIP**.

Warnings:

1. `escenario.decisiones_abiertas`: APP perimeter, 2027 start year, 35-year horizon, and cargo net/gross basis unresolved.
2. `demanda.capas_montecarlo`: five stochastic layers off (Dirichlet category mix, Dirichlet island split, historical block bootstrap, extraordinary events, uncertain growth rates); check states uncertainty is understated.
3. `B2.calibracion_escalas_2025`: alternative A Ruta 3 model predicts 17.7 calls / 7,163 t vs 11 observed / 4,455 t (+61%); suspected island allocation or main-route service ambiguity.
4. `B3.calibracion_itinerario`: two load CV calibration measures outside ±15%: principal 0.10 vs 0.19 (−49%), Ruta 3 0.09 vs 0.23 (−61%).
5. `B3.alternativas_simuladas`: four alternatives not simulated due to missing registered values; C requires a triangular feeder model not yet simulated.
6. `9.crecimiento_implicito_2019_2025`: observed SPTMF growth is 4.7% annual while base model mean for 2025–2035 is 1.5% (3.2 percentage points apart; tolerance ±1%).

Skips:

1. `registro.total_vs_islas`: no total with a complete breakdown.
2. `4a.balance_de_masas`: return flows/consumption coefficients not implemented.
3. `6.capacidad_vs_demanda_diseno[A,A1,B1,B,C,D]`: capacity outputs unavailable.
4. `7.capex_sin_doble_computo[A,A1,B1,B,C,D]`: B4 has no cost items.
5. `8a.fuentes_igual_usos[A,A1,B1,B,C,D]`: B5 is a stub.
6. `8b.dscr_vs_covenant[A,A1,B1,B,C,D]`: B5/covenant unavailable.

The remaining PASS checks establish schema/range integrity, scenario, route table and contract checks, and base calibration by construction. They do not validate outputs from stub blocks.

## Orchestrator smoke run

`python -m gls.orchestrator base` with UTF-8 output completed in **35.77 s**, exit code 0. It ran 1,000 simulations over six alternatives, reported no contract interface violations, and printed base inbound volume 87,563 t. Stub report: B4, B5 and B6 for all six alternatives, plus B7. B2 and B3 were not stubs, although several B3 alternatives did not simulate. Base-run notes show missing raw history, provisional island split, OIM 2019 composition applied to a 2025 total with unknown weight basis, disabled layers, no outbound coefficients or densities, no temporary residents, and no visitor island allocation. Exit code 0 means no interface errors; it is not a reliability or completion pass.

An initial non-UTF-8 smoke run did complete the computation but failed while printing `σ` in `orchestrator.main` (`UnicodeEncodeError`, cp1252; 19.38 s, exit 1). The same happened in the first `gls.checks` invocation. Both succeeded when rerun with `PYTHONUTF8=1`. This is a confirmed Windows console compatibility issue.

## Reproducibility

Two complete base runs produced exact equality for B1 demand values including NaNs (`True`), same shape `(1000, 37, 12, 4, 8, 2)`, with 14,208,000 finite values. This confirms same-process-environment repeatability for the current base scenario. It does not establish cross-version/platform bitwise equivalence, nor reproducibility of outputs affected by unpinned dependencies; B3 uses its own default seed independent of scenario seed.

## Missing test coverage

- End-to-end numeric golden tests for each implemented block against independently calculated reference outputs, including multiple alternatives and scenarios.
- Contracts should validate coordinate identity/order (all shared dimensions, not only simulation IDs), finite-value policy, and unit conversions, not only shape/unit labels.
- B2 property tests for route uniqueness, conservation of flows, capacity arithmetic, mixed itineraries, missing-input propagation, and calibration across known observed cases.
- B3 edge cases: leap years/365-day convention, warm-up boundary, demand overflow/backlog, zero demand, missing/negative parameters, capacity rejection, resource queues, overlapping disruptions, feeder and partial service paths.
- Monte Carlo calibration tests for empirical means/quantiles, tail behavior, dependence/correlation, degenerate bounds, random-seed propagation, and sensitivity to each switched-off layer.
- Cross-run and cross-environment reproducibility tests with dependency/version metadata and separate demand/operations seeds.
- Financial identity checks, discounting/cash-flow timing, actor perimeter reconciliation, CapEx/OpEx double count, tariff/IRR/DSCR, and environmental factor/unit tests once B4–B6 exist.
- Decision-ranking tests for missing metrics, directionality, normalization, ties, robustness, and risk-input generation.
