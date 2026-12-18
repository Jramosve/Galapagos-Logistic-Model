# Phase 1A — B3 cargo-per-call variability: root-cause investigation

Date: 2026-11-25. Diagnostic only; no model, data, scenario or test changes were made. The only new files are this report and [`phase1a_b3_recommended_model.md`](./phase1a_b3_recommended_model.md).

## Executive conclusion

The simulator’s low CV is primarily a consequence of the demand representation and the calibration target, not a single arithmetic error in the CV formula.

1. **The model delivers a smooth deterministic arrival rate to each route.** In the tested 2025 base-year evaluation, the monthly demand sequence is fixed across the 40 B3 replications. B3 divides each month evenly across its calendar days. Between departures, the simulator integrates that piecewise-constant rate; it has no consignment sizes, cargo booking dates, missed cutoffs, or shipment-level bursts. The only random input affecting the supported base route cargo per departure is the registered ±1-day departure jitter.
2. **The target called “per-call” is not a sample of actual individual call loads.** The raw SPTMF workbook is absent. The target builder computes each vessel-month’s `tons / calls` and repeats that same monthly average once per call. The reported CV is therefore the call-weighted dispersion of *vessel-month average loads*, omitting within-month call-to-call variation. Its value cannot be fully reproduced or independently validated without the source workbook.
3. **The statistic pools different observation windows and sample constructions.** The stored target summarizes 2024–2025 (59 principal and 31 Ruta 3 calls per the registry); B3 simulates one 2025 year (28 and 20 departures per simulated run). B3 computes a CV within each simulation and the check averages those CVs. The observed code computes one sample CV over replicated monthly averages. The CV definitions are algebraically similar, but their units of observation and time populations do not match.

The independent simulator reproduction yields principal CV **0.0980** (within-run average; pooled 0.0965) and Ruta 3 **0.0890** (pooled 0.0870), matching the reported calibration. The Phase 0 comparisons against 0.19 and 0.23 are arithmetically correct as comparisons of stored numbers, but those target numbers are not verified individual-call CVs. The evidence does not support treating the target CVs as proven truth or adding noise to force a match.

## Scope and evidence examined

Reviewed [`block.py`](../../src/gls/operations/block.py), [`sim.py`](../../src/gls/operations/sim.py), [`patterns.py`](../../src/gls/operations/patterns.py), [`operations_checks.py`](../../src/gls/checks/operations_checks.py), [`sptmf_calls.py`](../../src/gls/checks/sptmf_calls.py), [`test_operations.py`](../../tests/test_operations.py), [`b3_model_spec.md`](../b3_model_spec.md), demand generation, the registry, and `data/inputs/operations/{itinerarios_2026.csv,secuencia_carga.csv,vessel_routes.csv,buques_tipo.csv}`.

The base B3 unit test fixture uses 40 simulations and scenario `base`; its `eval_year` is 2025. The direct diagnostic rebuilt the same comparator setup as the failing test, called the B3 `simulate()` engine directly for all 40 demand scenarios, and independently computed sample standard deviation (`ddof=1`) divided by mean from each run’s individual voyage tonnage. This confirms the simulator-side values without relying on the already-aggregated `cv_t_per_call` field.

**Data limitation:** neither `data/raw/Demand_Forecast.xlsx` (the source used by `gls.checks.sptmf_calls`) nor `data/raw/historicos_sptmf.xlsx` exists in this checkout. Consequently, the observed CV calculation’s code and registry summary can be audited, but the 59/31 monthly source rows, row-level route assignments, exact CV, empirical distribution and 2024/2025 period filter cannot be recomputed here. Registry summaries say the reported targets came from 2024–2025: 59 principal calls, mean 2,654 t and P10–P90 2,056–3,242 t; 31 Ruta 3 calls, mean 388 t and P10–P90 214–468 t.

## End-to-end implementation trace

### 1. Monthly demand allocation

`operations.block.run()` selects one evaluation year from B1, selects `direction="in"`, and sums categories: `monthly = np.nansum(v, axis=3)`. The scenario base fixes the evaluation year at 2025 through `ops.sim.eval_year`. B1’s 2025 base is anchored to the observed annual total; its base-year level-noise factor is explicitly fixed to 1. The Dirichlet mix/island draws and history-based monthly bootstrap are not active in the base scenario. Thus across these B3 replications, 2025 monthly demand is the same deterministic profile, rather than 40 independent demand-year realizations.

### 2. Daily cargo allocation

`block._daily()` computes `monthly / DAYS` and repeats each month’s value for every day. Cargo arrival within a month is therefore uniform by day. Monthly seasonality remains, but intramonth timing and batch-size variability are erased. The “warm-up” prepends the last 60 days of this same annualized daily profile; it does not introduce new stochastic arrivals.

### 3. Departure scheduling and jitter

`patterns.build_lines()` maps B2’s service plan into one line per role. The base comparator has one pattern per route, a 13-day principal headway and an 18-day Ruta 3 headway, both fixed in the registry; fleet counts are also fixed at two. `sim.dispatcher()` schedules departure `k × headway` plus an independent uniform jitter. The registry sets `ops.sched.departure_jitter_days = 1`, documented as ±1 day. If the vessel has not returned or loading is incomplete, actual departure is delayed, but supported test comparator rotations largely satisfy the fixed calendar. The 2025 line does not randomly select among patterns because there is one pattern per role.

### 4. Capacity and loading

Cargo for island `i` at departure time is `backlog[i] + arrived(i,last_pick[i],depart)`. `arrived()` integrates cumulative daily tonnage with linear interpolation; this is continuous-rate accumulation, not shipment arrivals. The principal Fusión capacity is 4,924 t/call; the simulated mean is about 2,864 t/call and the simulated P90 is about 3,233 t/call, so the cap does not bind in this comparator. Ruta 3 capacity is not specified (NaN), so it cannot bind. The record therefore shows no capacity clipping as a source of observed variation in this calibration.

If a finite capacity is exceeded, the code caps the total and allocates the same proportional reduction across island cargo, retaining the remainder in a backlog for a later call. This is a simplified fair-share residual mechanism. It does not model cargo-specific acceptance, FIFO consignments, priority, partial shipment handling or cutoff misses. These branches are not the active cause of the low comparator CV.

Loading productivity affects load duration and can delay departures. It does not make the flow random: the amount available is still the integrated smooth rate. In the comparator the registered rates are 545 t/day for the principal route and 42 t/day for Ruta 3.

### 5. Cargo per departure and route grouping

Each voyage records `t = sum(cargo.values())`; the diagnostic uses that exact field for departures within the 365-day evaluation window. In a multistop principal voyage, cargo for the route’s served islands is summed into a single route-level observation. B3 does not preserve vessel-specific cargo/capacity distributions within one line. By contrast, the observed target groups vessels into routes via `vessel_routes.csv`, first forms vessel-month rows, and uses each row’s average tonnage per call.

### 6. CV aggregation

For each simulation and route, `block.run()` calculates `loads_t.std(ddof=1) / loads_t.mean()`. `operations_checks.calibration_table()` groups the per-simulation calibration rows by route and takes the arithmetic mean of each numeric column, including the per-simulation CV. The test then checks the principal mean CV against 0.19 ±0.08. The observed routine repeats each vessel-month average by its reported number of calls and calculates one sample CV over that constructed vector. This is not individual-call data.

## Independent reproduction and distribution comparison

The independent reproduction used the same 40-simulation fixture, 2025 B1 demand, registered inputs, comparator plan and random seed as B3. It re-ran `simulate()` and computed CV from raw `voyages[*]["t"]` rather than reading `calibration[*]["cv_t_per_call"]`.

| Route | B3 calls per run | Mean t/call | SD t/call (pooled 40 runs) | P10 | P25 | P50 | P75 | P90 | Pooled CV | Mean within-run CV |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Principal | 28 | 2,863.5 | 276.4 | 2,500.3 | 2,661.3 | 2,859.1 | 3,052.8 | 3,233.3 | 0.0965 | 0.0980 |
| Ruta 3 | 20 | 353.0 | 30.7 | 309.7 | 332.6 | 352.5 | 374.4 | 393.0 | 0.0870 | 0.0890 |

The pooled CV differs slightly from the production check’s mean within-run CV because pooling includes between-run mean variation. The exact statistic required by the test/check is reproduced: principal **0.0980**. The check’s rounded Ruta 3 value is **0.09**.

| Statistic | Observed target summary, registry (2024–2025) | B3 independent raw-voyage sample (2025 replicated 40 times) | Reading |
|---|---:|---:|---|
| Principal mean | 2,654 t | 2,864 t | B3 mean is 7.9% higher; this is not just a scale-free CV comparison. |
| Principal P10–P90 | 2,056–3,242 t | 2,500–3,233 t | Simulated P90 is close, but its P10 is 21.6% higher and its 10–90 span is 733 t vs 1,186 t (38.2% narrower). |
| Principal CV | 0.19 | 0.0980 | 48.4% lower. |
| Ruta 3 mean | 388 t | 353 t | B3 mean is 9.0% lower. |
| Ruta 3 P10–P90 | 214–468 t | 310–393 t | Simulated P10 is 44.9% higher and P90 16.0% lower; span is 83 t vs 254 t (67.3% narrower). |
| Ruta 3 CV | 0.23 | 0.0890 | 61.3% lower. |

Observed P10/P90 and means are registry summaries; raw data are missing, so the above is a comparison of reported summaries to the reproduced B3 distribution—not an independent re-estimation of observed quantiles.

## Mechanism attribution experiments

Three controlled diagnostic runs held the scenario, line definitions, seed, annual route totals and simulator fixed. They varied only the daily demand profile and/or registered departure jitter. The “flat daily rate” counterfactual set daily tonnage constant over 365 days while preserving each island’s annual total. This is a diagnostic ablation, not a proposed calibration.

| Input profile / jitter | Principal mean within-run CV | Ruta 3 mean within-run CV |
|---|---:|---:|
| Registered 2025 monthly seasonality + ±1 d jitter | 0.0980 | 0.0890 |
| Flat daily rate + ±1 d jitter | 0.0636 | 0.0478 |
| Registered 2025 monthly seasonality + no jitter | 0.0737 | 0.0757 |
| Flat daily rate + no jitter | 0.0000 | 0.0000 |

Interpretation:

- With no monthly peaks and no departure jitter, fixed intervals integrate a constant rate into identical call loads: **CV is exactly zero**. This confirms that B3’s within-run cargo dispersion is generated by exposure-window variation, not latent shipment randomness.
- With the registered monthly shape retained, turning jitter off reduces the CV by 0.0243 principal and 0.0133 Ruta 3. Jitter is a contributor, not enough to explain the target gap.
- Replacing the actual monthly profile by a flat daily rate at the same jitter reduces CV by 0.0344 principal (35.1% of the model CV) and 0.0412 Ruta 3 (46.3%). The monthly pattern is a substantial modeled contributor, but it still does not produce the target spread.
- These CV differences are ablation effects and are not additive variance components. Both seasonality and jitter interact through the length and location of the interval integrated between departures.
- In these comparator runs, capacity does not bind and the pattern count is one. Thus capacity clipping, random route-pattern selection and mean-based B2 line derivation do not explain the reproduced discrepancy.

## Is the target comparable to the simulation?

Only partially.

| Dimension | Observed target builder | B3 comparator | Consequence |
|---|---|---|---|
| Observation | Vessel-month `t/call`, duplicated by calls | Individual simulated voyage tonnage | Not the same unit-level empirical distribution. |
| Period | Registry says 2024–2025 | Evaluation year 2025 | Different periods and operating regimes. |
| Sample size | 59 principal / 31 Ruta 3 calls across two years | 28 / 20 voyages per run, replicated 40 times for test | Replications reuse the same deterministic 2025 monthly demand; they are not 40 independent historical years. |
| Route grouping | Manual vessel mapping; heterogeneous ships are pooled | One route-level line/plan per role | Ship-specific capacity, operating behavior and possible route-assignment ambiguity are collapsed. |
| Aggregation | One weighted CV over pseudo-call records | CV per simulation, then mean CV across simulations | Similar formula but different estimator/population. |
| Within-month variation | Not observed by source series; monthly mean/call used | Flat daily allocation within month | Neither side observes actual date-specific shipment variation; B3 imposes a smoother within-month process. |

Because each vessel-month’s repeated observations are identical, the observed computation necessarily omits within-vessel-month dispersion. Given accurate monthly totals and call counts, its CV is a between-vessel-month lower-bound component of the true call-level variance (within-group variance is missing). This does not prove the registered 0.19/0.23 values are correct targets; the source workbook and route mapping still need verification.

The stored target windows also differ from B3’s 2025-only evaluation. Route frequencies differ: B3 produces 28 principal and 20 Ruta 3 calls/year in the test; registry summaries imply 59 and 31 calls over 24 months. In particular, 20 Ruta 3 calls/year is higher than the 15.5/year average implied by 31 calls over two years. CV does not depend directly on call count, but frequency and year/route composition affect which exposure intervals and vessel-month groups enter each distribution.

## Root-cause findings and confidence

### Finding A — Demand arrival model is structurally smooth

- **Classification:** Modeling assumption / missing mechanism (not a numerical coding defect in the accumulation integral).
- **Affected:** [`block._daily`](../../src/gls/operations/block.py), [`sim.arrived`](../../src/gls/operations/sim.py), `dispatcher`.
- **Evidence:** Monthly total is divided evenly by month days; cumulative arrivals integrate that piecewise-constant rate. Flat daily/no-jitter ablation gives CV 0; base-year B1 monthly values are deterministic across the test replications. Monthly seasonality plus jitter explains all measured model CV.
- **Contribution:** Base profile CV: 0.098 principal / 0.089 Ruta 3. Flat daily with same jitter: 0.064 / 0.048. The seasonal shape contributes ablation differences of 0.034 / 0.041 CV points under current jitter.
- **Confidence:** High that the current input process smooths cargo timing; medium that this is the largest cause of the gap to true calls, because actual call-level observations are unavailable.

### Finding B — Calibration target is a pseudo-call statistic, not actual call-level CV

- **Classification:** Calibration-data limitation / metric-definition mismatch.
- **Affected:** [`sptmf_calls.calls_table`](../../src/gls/checks/sptmf_calls.py), `stats`; registry inputs `ops.sptmf.r12.payload_cv`, `ops.sptmf.r3.payload_cv`.
- **Evidence:** Code computes vessel-month `t/call` then repeats the monthly average `call` times before its CV and P10/P90. Workbook required for recalculation is absent. The registry labels 59/31 as calls, but its method is a weighted monthly-average proxy.
- **Contribution:** Cannot determine true individual-call CV from aggregates. Reported proxy CVs 0.19/0.23 omit within-month variance and are not a like-for-like validation target. The quantile comparisons show substantially thinner B3 distributions at both tails, especially Ruta 3.
- **Confidence:** High on the computation mismatch by code inspection; low on the true observed individual-call distribution until raw manifests are available.

### Finding C — Fixed schedules, fixed base-year demand and minimal stochastic operations limit variability

- **Classification:** Modeling assumptions / missing operational mechanisms.
- **Affected:** `patterns.build_lines`, `sim.dispatcher`, `block.run`; `data/inputs/input_registry.csv` schedule settings.
- **Evidence:** Headways, fleet and monthly demand profile are fixed in 2025. Jitter is only ±1 day. The run has one pattern per route and the capacity ceiling is inactive. The route annual mean used by `build_lines` is only used to derive headway when absent; in this comparator the registry provides fixed headways, so mean-based route sizing is not the direct cause.
- **Contribution:** Removing jitter lowers CV to 0.074 principal / 0.076 Ruta 3; with flat daily inflow and no jitter, CV is 0. This isolates schedule/window randomness and monthly shape as the only active sources here.
- **Confidence:** High for comparator setup; medium for other routes/configurations where missing headway or capacity values can activate different branches.

### Finding D — No active capacity/backlog threshold or call-level operational heterogeneity

- **Classification:** Missing mechanism; not an active capacity-code defect in this test.
- **Affected:** `sim.dispatcher` capacity/backlog branch; `patterns.Line`; route grouping and vessel input tables.
- **Evidence:** Fusión capacity is 4,924 t vs simulated P90 3,233 t; Ruta 3 capacity is NaN. Within this comparator, no capacity rejection generates delayed or residual load. The line model also aggregates ships of a role into one route-level process and does not model consignment sizes.
- **Contribution:** No cap/backlog effect contributes to the measured low CV in this run. Heterogeneous vessel/ship-specific handling could affect observed pooled dispersion, but its magnitude cannot be isolated without source call data.
- **Confidence:** High for capacity non-binding; medium for heterogeneity’s quantitative importance.

### Finding E — Metric aggregation and period are inconsistent

- **Classification:** Calibration design limitation; small estimator difference; not an arithmetic defect.
- **Affected:** [`operations.block.run`](../../src/gls/operations/block.py), `calibration_table`; `sptmf_calls.stats`; test fixture.
- **Evidence:** B3 computes `ddof=1` per run and the check averages run-level CVs; target calculates one CV over duplicated 2024–2025 vessel-month averages. Independent pooled B3 CVs are 0.0965 and 0.0870 vs within-run averages 0.0980 and 0.0890, so this estimator choice changes the result by only 0.0015 and 0.0020. The bigger comparability issue is period and record definition.
- **Contribution:** Averaging-vs-pooling is negligible relative to the target gaps. Different unit population and two-year vs one-year window are unquantified without raw data.
- **Confidence:** High.

### Finding F — The CV computation itself is internally consistent

- **Classification:** No defect found in the sample CV formula.
- **Affected:** `block.run` CV field and `sptmf_calls.stats` CV calculation.
- **Evidence:** Both use sample standard deviation (`ddof=1` via pandas `.std()` / NumPy `std(ddof=1)`) divided by the arithmetic mean. Independent raw-voyage recomputation matches the stored check to rounding.
- **Confidence:** High for current calculations, while noting the observation series is a pseudo-call proxy.

## Diagnostic answers to the requested questions

- **Monthly averaging?** Yes, a major smoothing assumption: each monthly total becomes a constant daily flow. It removes intra-month shipment timing. The registered monthly seasonal profile still creates exposure-window variation; flattening it reduces current CV by about 35% (principal) and 46% (Ruta 3).
- **Daily allocation?** Yes. Daily rates are deterministic and fractional arrivals are linearly interpolated. This suppresses batch arrival variation.
- **Mean-based route sizing?** Not the direct cause for this comparator: explicit headways and fleets are in the registry. Elsewhere, `build_lines` derives missing headway from average annual demand and payload, which can smooth demand-service relationships but is not the branch that produced this CV.
- **Capacity/residuals?** Not active in this test because the principal cap is above modeled calls and Ruta 3 cap is missing. The fallback cap branch uses proportional allocation, which would also smooth cargo by island if activated; it retains residual backlog.
- **Departure jitter?** It contributes some variability, but only ±1 day. Removing it lowers the CV to 0.074/0.076, still far below the stored targets. It is not a defensible tuning knob for closing the gap.
- **Is target correct?** Not established. Its source series is missing and its calculation produces weighted monthly-average per-call proxies, not actual individual-call loads. Raw data review is mandatory before calling 0.19/0.23 the truth.
- **Which arrival representation?** For containerized/palletized cargo dispatched on vessel schedules, a shipment/booking arrival process is likely the most faithful if manifest-level records exist. Continuous flow remains a useful deterministic benchmark for bulk or genuinely smooth demand. An empirically calibrated hybrid can preserve monthly mass while allocating consignment dates and sizes from observed records.

## Reproduction notes

The independent calculation used a temporary script outside the repository, rebuilt the test’s 40-run comparator and extracted individual `simulate()` voyage `t` values. It printed pooled means, sample SD, P10/P25/P50/P75/P90, pooled CV and mean within-run CV. The monthly-profile ablation replaced monthly totals with a constant daily rate preserving each island’s annual amount; the no-jitter ablation set jitter to zero. No source or test file was edited. Exact rerun requires the repository `.venv` plus versioned `data/inputs`; the missing client workbook is not needed to reproduce B3, but is needed to reproduce the observed target.
