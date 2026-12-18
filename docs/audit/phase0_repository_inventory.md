# Phase 0 technical reliability audit — current repository state

Audit date: 2026-12-17. This current-state report supersedes the November 25, 2026 snapshot preserved below. Audit scope was read-only for source, configuration, input data, scenarios and tests. Only the four requested audit reports were updated; older text is retained verbatim after this section.

## Repository and Git state

- Root: `C:\Users\jramosve\Galapagos-Logistic-Model`; branch `main`, HEAD `eb107f3`, tracking `origin/main`.
- Initial status: `?? Context.md`, `?? docs/audit/`, `?? importtime.txt`; no modified or staged tracked files. The audit directory and its six Markdown reports pre-existed (dated 2026-11-25) and were preserved. `Context.md` and `importtime.txt` were also preserved.
- Repository inventory: Python package in `src/gls`; Streamlit UI in `app/` plus `dashboard.py`; source-controlled inputs and scenarios in `data/`; checks and tests in `src/gls/checks` and `tests`; specifications and validation artifacts in `docs/` and `notebooks/`; generated `outputs/`; local `.venv/`. `data/raw/` is absent, so the base scenario’s configured `data/raw/historicos_sptmf.xlsx` is unavailable.
- Specs read: `CLAUDE.md`, `README.md`, `docs/model_spec.md`, `docs/demand_model.md`, `docs/inputs_vs_assumptions.md`, `docs/b2_model_spec.md`, `docs/b2_network.md`, `docs/b3_model_spec.md`, `docs/b4_model_spec.md`, `docs/context_update_2026-11-05.md`, `docs/context_prompt.md`, and `docs/backlog.md`. Workbook specs/templates reviewed by filename and code references; binary workbook content was not exhaustively audited cell-by-cell.
- The user-provided external PDF was present in Downloads. No PDF text-extraction package or `pdftotext` executable was installed; its findings were not used to form independent findings in this report.

## Execution chain and data contracts

```text
data/scenarios/{base,high_case,restringido}.yaml
 + data/inputs/input_registry.csv + demand_parameters.xlsx
 + data/inputs/network/*.csv + categories.csv + operations/costs tables
 + optional data/raw/historicos_sptmf.xlsx (not present)
      ↓ config.scenario: YAML + registry/workbook + overrides
B1 gls.demand.block.run → DemandCube [sim, year, month, island, category, direction]
      ↓ annual inbound means and design-percentile demand
Design (orchestrator.size_design) → demand percentile only; physical capacity fields NaN, stub=True
      ↓ each alternative
B2 gls.network.block.run → ServicePlan (configuration, routes/flows, vessels, feasibility, pending inputs)
      ↓
B3 gls.operations.block.run → OpsResults (SimPy event operation for supported lines; one evaluation year)
      ↓
B4 gls.costs.block.run → CostFrame (cost lines, distributions, capex/opex drivers; some rows pending/NaN)
      ↓                         ↓
B5 finance.block.run → NaN FinResults (stub)      B6 environment.block.run → NaN EnvResults (stub)
                                      ↓
B7 evaluation.block.run → scalar percentiles where available; ranking=None, stub=True
```

B1, B2, B3, and B4 feed into the chain at different completion levels. B1 is implemented and matches the base-year calibration by construction; forecast uncertainty layers and empirical calibration are incomplete. B2 resolves network alternatives, routes, flows and vessel planning, but base calibration is discrepant and unknown values can leave plans conditional. B3 has an event simulation including feeder-related code, but only supported alternatives with available data yield simulated operations; the check warns four of eight configured cases are unsimulated. B4 calculates a cost frame, not an empty stub; it produces cost lines/amounts but several lines are pending and totals may be NaN. Physical Design capacity remains a stub. B5 and B6 are stubs. B7 computes limited scalar percentiles but no ranking and remains stubbed.

### B1–B7 dependencies

| Block | Inputs and contract | Current output/use | Reliability/status |
|---|---|---|---|
| B1 Demand | Registry + demand workbook + scenario + optional historic cargo; `DemandCube` contains t, m³, population, residents and visitors | B2 annual inbound by island; B3 selected-year monthly inbound; demand reports | Implemented; base-year calibration is constructed from base total/mix/split. Raw history absent; outbound and m³ outputs need coefficients/densities; five uncertainty layers off per checks. |
| B2 Network | B1 base/design demand + network decision/link/route tables; `ServicePlan` | B3 service lines; B4 active cost items | Implemented with conditional/missing values; base Ruta 3 annual calls/tonnage differ by +61% from observed. |
| B3 Operations | B1 monthly demand + B2 plan + registry + Design + SimPy; `OpsResults` | B4 operational drivers; currently finite operational outputs feed B7 | Partial: event simulation and some feeder handling exist. Four configured RoRo/LoLo cases have missing capacity and are unsimulated. Fuel, ABG queue, some yard/dwell outputs remain NaN. One evaluation year only. |
| B4 Costs | B2 plan, Design, B3 outputs, demand, CSV structures + registry unit costs; `CostFrame` | Intended B5 input and UI comparison | Implemented but coverage incomplete. Model check warns 1–23 pending lines per alternative; cost structure validator/tests conflict with recent whole-chain margin rule. |
| B5 Finance | B4 + demand + operations + perimeter; `FinResults` | System/APP lenses | Stub; declared contract values NaN. |
| B6 Environment | B2 plan + B3 operations + environmental factors; `EnvResults` | Environmental outcomes | Stub; declared contract values NaN. |
| B7 Evaluation | B3/B5/B6 bundles + governed percentiles; `Decision` | Scalar percentiles; intended ranking/robustness/risk outputs | Partial stub: scalar simulation fields get percentiles; ranking is `None`, stub true; finance/environment have no numeric results. |

## Monte Carlo, seeds, and reproducibility

- B1 uses a single `numpy.random.default_rng(scenario.simulation.seed)` for sequential parameter and process draws. `stats.sample` supports fixed, triangular, normal and lognormal distributions with documented range conventions. Dirichlet composition/island shares, historical block bootstrap, uncertain growth and Poisson events are optional and off in base. The base check warns that five layers are inactive, including history bootstrap because raw history is absent.
- Base B1 uses configured level noise; no general correlation/copula across drivers or sampled parameters was established. Empirical joint-tail validation was not found.
- B3 creates its own RNG from `ops.sim.seed`, separate from `simulation.seed`; documented as intentional for common random numbers across alternatives. B4 cost draws use deterministic per-parameter streams derived from `cost.mc.seed` and input ID.
- Paired full-chain run at n=5: B1 demand arrays, each alternative’s B3 fields and B4 costs compared equal including NaNs. Ordinary Python equality on B7 percentile dictionaries returned False; since those dictionaries can contain NaN, that comparison is inconclusive, not evidence of stochastic variation. Cross-version/platform bitwise reproducibility was not tested.
- Model checks report the common 1,000-row `sim` index and contract checks pass. This does not prove all non-simulation coordinates align semantically across fields/blocks.

## Execution status

- `.venv\Scripts\python.exe -m pytest -q`: 209 passed, 2 failed, 2 skipped; pytest time 348.70 s, measured wall time 358.47 s. Failures are cost-structure contract/expectation conflicts, detailed in `phase0_test_results.md`.
- `.venv\Scripts\python.exe -m gls.checks base`: 29 PASS, 15 WARN, 0 FAIL, 5 SKIP; 109.36 s; exit 0. No check FAIL is not a model reliability/completion pass.
- Repeated n=5 orchestration was used for reproducibility comparisons (15.53 s); numeric B1/B3/B4 equality was exact for the paired run.

## Confidence boundary

The audit establishes execution, some schema consistency, base demand total reconciliation by construction, and repeat-run determinism for tested seeded outputs in this environment. It does not establish a validated logistics solution, realistic tail risk, full alternative comparability, complete costs, finance, environmental performance, or decision ranking. See the current-state risk and recommendation reports above the preserved November snapshot.

---

# Preserved November 25, 2026 audit snapshot

# Phase 0 — repository inventory and execution map

Audit date: 2026-11-25. Read-only audit of the project state. No source, configuration, data, scenario, or test files were changed. The only new files are the four Phase 0 reports in `docs/audit/`.

## Repository state and scope

- Branch: `claude/zen-bell-64xcv2`, tracking `origin/claude/zen-bell-64xcv2`.
- Initial Git status: one pre-existing untracked file, `importtime.txt`; it was preserved. No staged or modified tracked files were reported.
- Workspace has source (`src/gls`), UI (`app`, `dashboard.py`), inputs and scenarios (`data`), validation notebooks, tests, and specifications (`CLAUDE.md`, `README.md`, `docs/`).
- Client inputs are incomplete by design: `data/raw/` is not present/versioned and the base scenario does not load historical cargo data. Consequently the residual bootstrap is off.
- `.venv` is the working environment (Python 3.12.7, NumPy 2.5.5, pandas 3.1.1, Pydantic 2.14.4, SimPy 4.1.2, pytest 9.2.0, Streamlit 1.67.0). `pyproject.toml` declares Python >=3.11, core dependencies, and optional `dev`, `sim`, and `app` extras.

## Documents reviewed

Reviewed `CLAUDE.md`, `README.md`, `docs/model_spec.md`, `docs/demand_model.md`, `docs/b2_model_spec.md`, `docs/b2_network.md`, `docs/b3_model_spec.md`, `docs/context_update_2026-11-05.md`, and `docs/context_prompt.md`. The November 2026 context and `CLAUDE.md` establish the latest project assumptions. B2 and B3 specs refine the older model spec. Important documented caveats include provisional island shares and cargo weigh basis; incomplete historic inputs; unknown APP perimeter and concession horizon; pending environmental shadow prices; and limited B3 coverage.

## Execution chain and data contracts

```text
data/scenarios/base.yaml
  + data/inputs/input_registry.csv
  + data/inputs/demand_parameters.xlsx
  + data/inputs/network/*.csv
        │ config.scenario loads YAML, merges registry + workbook, applies overrides
        ▼
gls.orchestrator.run
  ├─ B1 gls.demand.block.run → DemandCube [sim, year, month, island, category, direction]
  ├─ sizing (design demand percentile of each simulation's peak annual inbound demand)
  └─ for each configured alternative:
       ├─ B2 gls.network.block.run → ServicePlan (routes, flows, fleet sizing, pending inputs)
       ├─ B3 gls.operations.block.run → OpsResults [sim, island], one selected evaluation year
       ├─ B4 gls.costs.block.run → CostFrame (currently empty stub)
       ├─ B5 gls.finance.block.run → FinResults (currently NaN stub)
       └─ B6 gls.environment.block.run → EnvResults (currently NaN stub)
  └─ B7 gls.evaluation.block.run → percentiles of scalar fields, no ranking (partial stub)
```

The implementation is materially ahead of the old README/spec step-0 description: B1 and B2 are implemented, and B3 has a partial event simulation. B4–B6 remain explicit stubs; B7 calculates percentiles but not the documented decision functions. `Design` is also marked stub and its capacity fields remain NaN. Despite the orchestrator docstring, the active chain currently performs a fixed `max_iterations` loop and does not evaluate convergence or optimize fleet based on contour compliance/cost. The same design is reused for all alternatives.

### Block dependencies and contracts

| Block | Inputs | Outputs / downstream use | Status |
|---|---|---|---|
| B1 Demand (`demand/`) | merged registry, demand workbook, scenario, optional raw history | `DemandCube`; B2 receives annual island demand; B3 receives monthly inbound volume; B7 receives demand fans | Implemented Monte Carlo, but optional stochastic layers are disabled in base run; outbound and m³ outputs are NaN without coefficients/densities |
| B2 Network (`network/`) | registry, B1 base/design annual island demand, network tables/config | `ServicePlan`; B3 reads line/vessel/routes; B4/B6 should consume infrastructure/flows | Implemented configuration validation and preliminary sizing; pending values propagate as NaN; several known calibration gaps |
| B3 Operations (`operations/`) | B1 selected year's monthly demand; B2 plan; registry; SimPy | `OpsResults`; B4/B5/B6 consume operational quantities/results | Partial: SimPy event loop works for supported lines; hub feeders and four of six base alternatives cannot run with pending values; several outputs are deliberately NaN |
| B4 Costs (`costs/`) | B2 plan, Design, B3 outputs, cost register | `CostFrame` → B5 | Stub: empty frame |
| B5 Finance (`finance/`) | B4, B1 demand, B3 operations, scenario perimeter | `FinResults` → B7 | Stub: all results NaN |
| B6 Environment (`environment/`) | B2, B3 | `EnvResults` → B7 | Stub: all results NaN |
| B7 Evaluation (`evaluation/`) | B3/B5/B6 outputs, percentiles | `Decision` | Partial: scalar percentiles are calculated; ranking/robustness/risk inputs are not |

Cross-cutting: `contracts.py` defines field/dimension/unit schemas; the orchestrator calls each object's `validate()` and checks shared simulation indices; checks 1–3 enforce these interfaces, block isolation and percentile placement. `config/` reads scenario, registry, parameter workbook and network tables. `checks/` combines registry, scenario, model, network, operations and chain checks.

## Monte Carlo and reproducibility map

- B1 creates one `numpy.random.default_rng(seed)` per `demand.run`; the scenario seed drives parameter samples, driver noise, regime selection, events, and monthly bootstrap.
- `stats.sample` implements fixed, triangular, normal and lognormal samples using registry bounds. No covariance/copula is present for sampled parameters; B1's stated Dirichlet layer draws composition and island shares separately when configured.
- Base run notes show Dirichlet mix/island, block bootstrap, events and stochastic growth are off. The run warns that five Monte Carlo layers are inactive; this narrows uncertainty represented by the output.
- B3 initializes a separate RNG using `ops.sim.seed` (default 20261124), not the scenario's `simulation.seed`. Repeated runs with unchanged inputs are deterministic; B1 and B3 seed governance is split.
- Repeated base execution was checked by running the full orchestrator twice and comparing B1 demand arrays including NaNs: exact equality was `True`; shape `(1000, 37, 12, 4, 8, 2)` and 14,208,000 finite values.

## Status interpretation

Successful execution and passing interface checks establish execution and schema integrity only. They do not establish operational, financial, environmental, or decision-model validity. See the risks report for confirmed defects versus conditional risks and recommendations.
