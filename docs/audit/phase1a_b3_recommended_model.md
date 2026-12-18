# Phase 1A — recommended B3 demand-to-departure model

This is a proposed technical design, not an implementation. It follows the root-cause evidence in [`phase1a_b3_root_cause.md`](./phase1a_b3_root_cause.md). No changes were made.

## Recommendation

Use an **empirically calibrated hybrid shipment-arrival model** for packaged/containerized and palletized cargo, with the current continuous-rate model retained as a deterministic benchmark and as a valid mode for flows shown to be genuinely smooth. Do not add free random noise to departure loads or calibrate a stochastic parameter solely to force CV = 0.19/0.23.

The primary route-level stochastic object should be dated consignments (or dated booking/receiving lots), each with weight, destination, category, ready date, and any applicable cutoff/priority. The vessel dispatcher accumulates eligible consignments and loads them subject to vessel capacity. A missed capacity/cutoff leaves whole consignments or an explicitly modeled partial consignment in FIFO/priority backlog. This creates cargo-per-call variability from observable mechanisms and preserves mass balance.

The model should be fit to more than a single CV: monthly total tonnage and call counts, call-level tonnage distribution, interarrival times, route share, seasonal shape, and capacity/backlog indicators. Validation should use held-out periods and compare distributions and serial dependence as well as aggregate moments.

## Data required before choosing arrival parameters

Request a source extract with, where available:

- one record per consignment/booking or per vessel departure × destination × commodity;
- actual vessel and route, departure date, island/port, cargo weight, unit/container count, and source system;
- received/ready date, acceptance cutoff, loading start and departure time;
- whether the source’s monthly `call` count is an actual vessel call count and whether monthly tonnage can be assigned to each call;
- handling of canceled trips, partial loads, transshipment, return cargo, revised weights and duplicate manifests;
- enough contiguous history to separate seasonality, operational regime and unusual disruption periods.

Reconcile the route mapping and definitions with SPTMF/OPG before fitting. Preserve data provenance and a reproducible transformation from source rows to model rows. The current `data/raw/Demand_Forecast.xlsx` is absent, so the source-level target cannot currently be audited.

## Candidate approaches and trade-offs

| Approach | Description | Strengths | Limitations / suitable use |
|---|---|---|---|
| 1. Continuous deterministic rate (current baseline) | Keep B1 monthly totals, spread uniformly by day, integrate between departures. | Simple, mass-conserving, stable, transparent; useful lower-variability benchmark for bulk flows. | Cannot represent shipment batches, variable ready dates, missed cutoffs or within-month demand bursts. Not suitable as the sole model for call-level load variability. |
| 2. Stochastic monthly totals + smooth within-month rate | Resample seasonal route-level monthly totals or residuals, then spread each selected month evenly over days. | Can represent month-to-month dispersion with aggregate history; easy transition from current B1. | Still erases date/cargo clustering within a month; 24 months is a short calibration sample; block bootstrap cannot create unobserved call-level structure. Use as interim scenario sensitivity only, not as proof of call-level fit. |
| 3. Shipment/booking-level empirical replay or bootstrap | Sample dated consignment records (possibly seasonal blocks) from manifest data and feed them to dispatch. | Direct operational interpretation; preserves empirical batch-size and timing distributions; handles cutoffs, backlog and capacity naturally. | Requires detailed reliable manifests and careful de-duplication; replay can overfit limited years and requires policies for unseen conditions. Preferred when enough data exist. |
| 4. Marked point process / compound arrival model | Model consignment arrivals as seasonal NHPP or renewal process, with empirical/parametric marks for tonnage, destination and category; enforce annual/monthly totals or fit a hierarchical model. | Generates new paths beyond observed dates; separates arrival frequency and shipment sizes; supports seasonality and dependence. | More assumptions and estimation burden; independent Poisson assumptions can overdisperse or understate bursts if cargo arrivals cluster; requires diagnostics and sufficient data. |
| 5. Hybrid aggregate-constrained event arrivals (recommended fallback) | Generate consignment events from an empirically fitted seasonal process, conditioned/reconciled to B1 monthly totals, then dispatch each event. Use historical event sizes and within-month timing; preserve exact monthly mass. | Retains B1 annual/monthly demand forecasts while adding empirically grounded timing/batch variability; connects forecast uncertainty to operations without arbitrary noise. | Requires an explicit conditioning method; event-size distributions must be corrected for truncation/reconciliation; only defensible if event-level or usable call-level data are available. |

### Recommended selection rule

1. If timestamped consignment or per-call weights are available and cover enough regimes, start with empirical replay/bootstrap. Compare it with a seasonal marked renewal/NHPP model; select using held-out distributional fit and operational interpretability.
2. If only monthly totals plus monthly call counts are available, do not claim identification of individual-call distribution. Use a seasonal monthly aggregate stochastic model as a sensitivity envelope and mark within-month call variability as uncalibrated. Do not infer actual individual-call weights by repeating `monthly_t / calls` as if independently observed.
3. If there is no reliable history, keep the deterministic flow as baseline, expose explicit low/base/high operational scenarios based on documented external evidence or expert elicitation, and state that call-level uncertainty is uncalibrated. Do not manufacture noise to target the registered CV.

## Proposed event and dispatch mechanics

1. **Forecast constraint:** B1 continues to supply annual/monthly volume by destination/category. Draw annual/monthly totals only from supported uncertainty distributions. Keep those forecast-level draws distinct from operational arrival timing.
2. **Event generation:** For each island/category/month, create ready events using a seasonal empirical/hierarchical arrival process. Each event has a tonnage mark and ready timestamp. Condition or rescale the marks to reconcile exactly to that month’s B1 tonnage, and test that reconciliation does not distort the fitted tails.
3. **Operational acceptance:** Define source-specific receiving windows, lead time, cutoff, commodity handling and whether cargo can be split. Cargo ready after a cutoff waits for the next eligible sailing. These are model inputs with sources, not random tuning knobs.
4. **Vessel dispatch:** Departures follow a calibrated calendar with separately estimated operational delays. At loading close, load available cargo by documented order/priority up to usable payload; record rejected/deferred consignment mass and backlog age. Capacity should use usable cargo payload, not DWT unless reconciled.
5. **Backlog:** Carry residual lots forward unchanged (except documented spoilage/cancellation/partial-load rules). Maintain mass balance by commodity and island: previous backlog + ready cargo = loaded + current backlog + explicitly modeled loss.
6. **Route/call definition:** Specify whether one route departure is one call, whether a multistop voyage counts once or once per port, and how divided cargo is attributed. Match that definition in observed-data processing and B3 aggregation.
7. **Replications:** Use explicit independent random streams for demand, arrival timing, vessel delay and disruptions. Preserve common random numbers across alternatives where comparisons require paired scenarios. Run enough replications to estimate tails with confidence intervals.

## Observed-data validation protocol

Before comparing model CV to an observed target:

1. Produce an auditable dataset at the same analytical unit on both sides: individual vessel-departure route load, same route assignment and same handling of multi-island voyages.
2. Reproduce the source summary from raw data: sample size, mean, sample SD, CV, P10/P25/P50/P75/P90, per-year and per-vessel counts, zero-call months, and monthly totals.
3. Compare same years where possible. If B3 simulates 2025, calculate observed 2025 distributions separately; report 2024–2025 only as a pooled regime comparison.
4. Report both route-pooled and vessel-stratified results. Heterogeneous vessels should be modeled or standardized explicitly, not hidden by an undocumented pooled CV.
5. Test if CV differences are statistically meaningful with bootstrap confidence intervals by month/year (clustered resampling; calls within one month are not independent evidence if only monthly aggregates are available).
6. Validate joint behavior: call interval vs load, season vs load, vessel type vs load, capacity utilization, backlog/carryover and autocorrelation. CV alone cannot distinguish smooth monthly peaks from bursty consignments.
7. Hold out one or more complete time blocks/years. Do not tune on and report fit to the same calls.

## Integration with current architecture

- Keep B1 as the forecast source for monthly mass and B3 as the operational event process; do not make B3 silently alter B1 annual/monthly totals.
- Introduce an explicit arrival-event contract or a named arrival-process input consumed by B3. Include route, island, category, ready time, weight, trace/source and event ID; validate mass and uniqueness.
- Keep the continuous-flow option selectable for bulk or when event data are unavailable. Label result mode in outputs so CVs from different modes are not mixed.
- Separate fitted arrival parameters and operational parameters from scenario choices, with source, period, estimation method and uncertainty documented in the registry/governance process.
- Ensure `OpsResults.calibration` reports observation unit, period, grouping, CV estimator, denominator, sample count, quantiles, and confidence interval alongside the model statistic.
- Preserve NaN/unknown semantics. Missing per-call payload or arrival history must produce a clear pending/uncalibrated state rather than a fabricated value.

## Exact implementation plan

No implementation is included in this Phase 1A diagnostic. The following sequence is recommended for a later approved implementation:

1. **Data contract and audit dataset:** obtain the raw SPTMF workbook/manifests; implement a read-only reproducible analysis that outputs per-departure route records and reconciles them to source monthly tonnage/call counts. Resolve route mapping and call definition with ALG/SPTMF.
2. **Baseline and metric correction:** calculate observed 2025 and 2024–2025 summaries at true call level if possible; otherwise rename the existing metric to weighted vessel-month average-load proxy and publish its limitations. Retain the existing CV test until a reviewed target is established; do not edit expected values as a shortcut.
3. **Arrival mechanism prototype:** implement a separate B3 arrival mode behind an explicit configuration choice: deterministic continuous flow, monthly stochastic flow, or shipment events. Add event-level backlog and payload mass balance. Do not add an unexplained noise multiplier.
4. **Calibration harness:** compare mean, SD, CV, quantiles, zero/overflow frequencies, interarrival/load relationship and monthly totals with clustered bootstrap intervals. Split training and validation periods.
5. **Mechanism attribution:** run controlled counterfactuals for monthly seasonality, event-size dispersion, event timing, cutoffs, capacity and schedule variability; record changes in the full load distribution, not only CV.
6. **Operational integration:** verify schedule generation, vessel capacity/payload, loading time, route attribution, backlog carryover and edge cases (zero demand, late cargo, excess capacity, partial loads, multi-island calls, year boundary).
7. **Acceptance review:** compare deterministic and event modes on held-out data; document unresolved data limitations; then seek ALG model-owner review before making the event mode the default.

## Acceptance criteria for a future implementation

- Observed calibration rows can be regenerated from a versioned/source-controlled transformation of supplied input, with counts and route mapping reconciled to the original source.
- The calibration target and model outputs use the same event definition, route grouping, period, mass basis and estimator; if not, the mismatch is prominently reported and no pass/fail CV comparison is made.
- Generated/loaded events reconcile exactly to B1 monthly mass within a declared numeric tolerance (recommended ≤1e-6 relative before floating-point export); dispatched + backlogged + explicitly lost mass reconciles for each route/island/category.
- Capacity and cutoff logic are independently tested, including overload carryover, partial cargo policy and no-negative-backlog invariants.
- Repeated runs with the same named seeds reproduce event streams and outputs; different seeds change only the declared stochastic streams; alternative comparisons use intentional common random numbers.
- Held-out distributions are assessed with sample counts, quantile errors and bootstrap confidence intervals. No acceptance is based solely on matching a single CV; fit must be credible across mean, quantiles and operational relationships.
- If per-call data are unavailable, the system labels the call-load distribution **uncalibrated**, leaves the target statistic explicitly as an aggregate proxy, and does not claim that individual-call variability is reproduced.
- Existing tests are not weakened. Any changed benchmark is justified by source-data audit and approved model-definition changes, with regression tests covering both the old arithmetic and the validated new contract.
