"""Orquestador (spec v0.2 §4).

Reglas:
1. Ningún bloque importa ni llama a otro: solo este módulo encadena.
2. Índice de simulación común: la simulación i de cada bloque consume la i del anterior.
3. Dimensionamiento en dos fases: la capacidad de diseño se fija una vez
   (`size_design`, única excepción declarada a la regla 4) y después se evalúa
   cada simulación con esa infraestructura fija.
4. Los percentiles de resultados solo se calculan en B7.
5. Flota: la operativa actual (familia 1) va con los buques y el calendario de hoy (registro). El resto de alternativas
   lleva buques nuevos que dimensiona el modelo (`operations.fleet_auto`, lo mismo que la app): todas las líneas salen
   cada `ops.contour.max_headway_days` días y cada buque se dimensiona para la carga P50 del año de diseño de la flota
   (`ops.design.fleet_year`); los buques por línea salen de la rotación. No es una optimización por coste del sistema
   (no se prueban frecuencias ni tamaños alternativos): eso queda para cuando exista B5.
6. El diseño de capacidades (`Design`: patio, muelle, atraques) sigue en stub (NaN) y figura en `RunResult.stubs`.

Semillas: B1 usa la del escenario (`simulation.seed`); B3 usa `ops.sim.seed`, independiente a propósito para que todas
las alternativas vean los mismos números aleatorios en la operación. Las dos se imprimen al ejecutar.

Uso: `python -m gls.orchestrator [escenario]`.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np

from gls import costs, demand, environment, evaluation, finance, network, operations
from gls.config.registry import Registry
from gls.config.scenario import Scenario, load_scenario
from gls.contracts import CostFrame, Decision, DemandCube, Design, EnvResults, FinResults, OpsResults, ServicePlan

SIZING_FUNCTIONS = frozenset({"size_design", "fleet_design_demand"})  # excepción declarada a la regla 4 (leída por el check 3)


@dataclass
class RunResult:
    scenario: str
    n_sims: int
    demand: DemandCube
    plans: dict[str, ServicePlan] = field(default_factory=dict)
    designs: dict[str, Design] = field(default_factory=dict)
    ops: dict[str, OpsResults] = field(default_factory=dict)
    costs: dict[str, CostFrame] = field(default_factory=dict)
    fin: dict[str, FinResults] = field(default_factory=dict)
    env: dict[str, EnvResults] = field(default_factory=dict)
    decision: Decision | None = None
    interface_issues: list[str] = field(default_factory=list)  # check 1
    log: list[str] = field(default_factory=list)

    @property
    def stubs(self) -> list[str]:
        out = []
        for name, obj in [("B1", self.demand), *[(f"Diseño[{a}]", d) for a, d in self.designs.items()],
                          *[(f"B2[{a}]", p) for a, p in self.plans.items()],
                          *[(f"B3[{a}]", o) for a, o in self.ops.items()], *[(f"B4[{a}]", c) for a, c in self.costs.items()],
                          *[(f"B5[{a}]", f) for a, f in self.fin.items()], *[(f"B6[{a}]", e) for a, e in self.env.items()],
                          ("B7", self.decision)]:
            if obj is not None and getattr(obj, "stub", False):
                out.append(name)
        return out


def annual_inbound_by_island(d: DemandCube) -> np.ndarray:
    """[sim, año, isla] en t/año de entrada."""
    t = d.fields["t"]
    v = t.sel(direction="in")  # [sim, year, month, island, category]
    return np.sum(v, axis=(2, 4))     # un dato de entrada desconocido (NaN) deja el total en NaN: nunca cuenta como cero


def size_design(reg: Registry, d: DemandCube, alternative: str, pct: float) -> Design:
    """Fase de dimensionamiento: demanda de diseño por isla al percentil de capacidad, año punta."""
    ann = annual_inbound_by_island(d)                     # [sim, year, island]
    peak_year = ann.max(axis=1)                           # [sim, island]
    design_t = np.percentile(peak_year, pct, axis=0)      # excepción declarada
    islands = d.fields["t"].coords["island"]
    nan = {i: float("nan") for i in islands}
    return Design(alternative=alternative, design_percentile=pct,
                  design_demand_t_year={i: float(v) for i, v in zip(islands, design_t)},
                  yard_area_m2=dict(nan), berth_length_m=dict(nan), n_berths=dict(nan), stub=True)


def _check(res: RunResult, where: str, obj) -> None:
    issues = obj.validate()
    res.interface_issues += [f"{where}: {i}" for i in issues]


def run_demand(sc: Scenario, reg: Registry | None = None) -> DemandCube:
    """Solo B1 (con los históricos del escenario si los hay)."""
    reg = reg or sc.resolved_registry()
    history, note = None, None
    hp = sc.history_path()
    if hp is not None and not hp.exists():
        note = f"Históricos no disponibles en esta máquina ({sc.demand_history}; data/raw no se versiona): bootstrap desactivado"
    elif hp is not None:
        from gls.config.history import load_history

        history, h_issues = load_history(hp)
        if h_issues:
            raise ValueError(f"Históricos no válidos ({hp}): {h_issues}")
    d = demand.run(reg, sc.simulation.n_sims, sc.simulation.seed, history=history, regime=sc.policy_regime,
                    intensity_driver=sc.intensity_driver,
                    tourism_scenario=sc.tourism_scenario, driver_mode=sc.driver_mode)
    if note:
        d.notes.insert(0, note)
    return d


def fleet_design_demand(d: DemandCube, year: int, q: float = 50) -> dict[str, float]:
    """Fase de dimensionamiento de la flota: t/año por isla del año de diseño (`ops.design.fleet_year`), P50 de las
    simulaciones (excepción declarada a la regla 4, como `size_design`)."""
    t = d.fields["t"]
    years = list(t.coords["year"])
    y = year if year in years else years[-1]
    ann = annual_inbound_by_island(d)[:, years.index(y), :]
    return {i: float(v) for i, v in zip(t.coords["island"], np.percentile(ann, q, axis=0))}


def _fleet(reg: Registry, tables, plan: ServicePlan, dem: DemandCube) -> tuple[Registry, str]:
    """Registro con la flota que dimensiona el modelo para las alternativas nuevas (familia distinta de 1)."""
    from gls.config.registry import Param
    from gls.operations.fleet_auto import load_catalog, size_lines
    from gls.operations.patterns import build_lines

    if plan.stub or plan.status == "inviable" or str(plan.family) == "1":
        return reg, ""
    year = int(reg.get("ops.design.fleet_year"))
    H = float(reg.get("ops.contour.max_headway_days"))
    dem_y = fleet_design_demand(dem, year)
    lines, _ = build_lines(reg, tables, plan, dem_y)
    ov, _, designs, ok = size_lines(reg, lines, dem_y, load_catalog(), "nuevos", "escalas", H, H)
    ov = {k: float(v) for k, v in ov.items() if v == v}
    known = {k: v for k, v in ov.items() if k in reg}
    out = reg.with_overrides(known)
    extra = [Param(id=k, base=v, unit="", source="Flota dimensionada por el modelo", status="estimado")
             for k, v in ov.items() if k not in reg]
    if extra:
        out = Registry(out.params + extra, out.path, out.columns)
    fleet = {k: d.get("fleet") for k, d in designs.items()}
    return out, f"buques nuevos para la carga P50 de {year}, cada {H:g} días: {fleet}"


def run(sc: Scenario) -> RunResult:
    reg = sc.resolved_registry()
    n = sc.simulation.n_sims

    dem = run_demand(sc, reg)
    res = RunResult(scenario=sc.name, n_sims=n, demand=dem)
    _check(res, "B1→", dem)
    base_year_t = dict(zip(dem.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(dem)[:, 0, :], axis=0)))

    from gls.config.network_tables import load_network_tables

    tables = load_network_tables(sc.network_tables_path())
    for alt in sc.alternatives:
        design = size_design(reg, dem, alt, sc.percentiles.capacity)
        _check(res, f"dimensionamiento[{alt}]→", design)
        plan = network.run(reg, alt, 0, base_year_t, design.design_demand_t_year, tables=tables)
        reg_a, fleet_note = _fleet(reg, tables, plan, dem)
        if fleet_note:
            plan = network.run(reg_a, alt, 0, base_year_t, design.design_demand_t_year, tables=tables)
        _check(res, f"B2[{alt}]→", plan)
        ops = operations.run(reg_a, plan, design, dem)
        _check(res, f"B3[{alt}]→", ops)
        cf = costs.run(reg_a, plan, design, ops, dem, tables=tables)
        _check(res, f"B4[{alt}]→", cf)
        fr = finance.run(reg, cf, dem, ops, sc.perimeter)
        _check(res, f"B5[{alt}]→", fr)
        er = environment.run(reg, plan, ops)
        _check(res, f"B6[{alt}]→", er)
        res.plans[alt], res.designs[alt], res.ops[alt], res.costs[alt], res.fin[alt], res.env[alt] = plan, design, ops, cf, fr, er
        res.log.append(f"{alt}: {fleet_note or 'flota y calendario de hoy (registro)'}")

    pcts = sorted({sc.percentiles.lenders, sc.percentiles.base_case, sc.percentiles.capacity})
    res.decision = evaluation.run(reg, {a: [res.ops[a], res.fin[a], res.env[a]] for a in sc.alternatives}, pcts)
    _check(res, "B7→", res.decision)
    return res


def run_horizon(reg: Registry, plan: ServicePlan, design: Design, dem: DemandCube, years=None, tables=None):
    """Simulación de toda la concesión, año a año (auditoría 17/12/2026, P8): con la flota y la infraestructura fijas, B3
    simula cada año con su demanda y B4 calcula el coste de ese año con su propia operación (no escalando un año tipo).
    Devuelve un DataFrame por año con la media de las simulaciones: carga, días hasta el patio (medio y máximo), carga
    en plazo, carga que se queda en tierra, combustible, OpEx (lente de sistema) y CapEx (inicial y reposiciones), en
    USD reales de `fin.cpi.base_year`."""
    import pandas as pd

    t = dem.fields["t"]
    if years is None:
        y0 = int(reg.get("fin.horizon.start_year"))
        years = [y for y in t.coords["year"] if y0 <= y < y0 + int(reg.get("fin.horizon.years"))]
    rows = []
    capex_path = None
    for y in years:
        o = operations.run(reg, plan, design, dem, year=y, tables=tables)
        cf = costs.run(reg, plan, design, o, dem, tables=tables)
        if cf.stub or not len(cf.lines):
            continue
        yi = cf.years.index(y)
        L = cf.lines
        real = (L["naturaleza"] != "transferencia").to_numpy()
        opx = (L["kind"] == "opex").to_numpy() & real
        cpx = (L["kind"] == "capex").to_numpy() & real
        if capex_path is None:                      # el CapEx no depende del año simulado: se toma la senda una vez
            capex_path = dict(zip(cf.years, np.nanmean(np.sum(cf.values[:, :, cpx], axis=2), axis=0)))
        e2e = o.fields["e2e_days"].values
        w = np.nansum(np.sum(t.sel(direction="in")[:, t.coords["year"].index(y)], axis=(1, 3)), axis=0)   # t por isla
        ok = np.isfinite(np.nanmean(e2e, axis=0)) & (w > 0)
        cal = pd.DataFrame(o.calibration)
        rows.append({"year": y, "demand_t": float(np.nanmean(np.sum(t.sel(direction="in")[:, t.coords["year"].index(y)], axis=(1, 2, 3)))),
                     "e2e_days": float(np.average(np.nanmean(e2e, axis=0)[ok], weights=w[ok])) if ok.any() else np.nan,
                     "e2e_max_days": float(np.nanmean(np.nanmax(o.extras["e2e_max_days"], axis=1))),
                     "compliance": float(np.nanmean(o.fields["contour_compliance"].values)),
                     "backlog_t": float(cal["backlog_t"].mean()) if len(cal) else np.nan,
                     "fuel_t": float(np.nanmean(o.fields["fuel_t"].values)),
                     "opex_usd": float(np.mean(np.sum(cf.values[:, yi, opx], axis=1))),
                     "capex_usd": float(capex_path.get(y, np.nan))})
    out = pd.DataFrame(rows)
    if capex_path is not None and len(out):      # inversión inicial (años de obra, antes del primer año de operación)
        pre = sum(v for k, v in capex_path.items() if k < min(out["year"]) and v == v)
        out.attrs["capex_initial_usd"] = float(pre)
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):          # consolas de Windows en cp1252: no romper al imprimir «σ»
        sys.stdout.reconfigure(errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    sc = load_scenario(argv[0] if argv else "base")
    r = run(sc)
    reg = sc.resolved_registry()
    ops_seed = int(reg.get("ops.sim.seed")) if "ops.sim.seed" in reg else "no fijada"
    print(f"Semillas: demanda (B1) {sc.simulation.seed}; operación (B3) {ops_seed}")
    ann = annual_inbound_by_island(r.demand)
    print(f"Escenario {r.scenario}: {r.n_sims} simulaciones, alternativas {list(r.plans)}")
    print(f"Demanda de entrada año base: {np.nanmean(ann[:, 0, :].sum(axis=1)):,.0f} t")
    print(f"Bloques en stub: {', '.join(r.stubs)}")
    print("Incumplimientos de contrato:", r.interface_issues or "ninguno")
    for n in r.demand.notes:
        print(f"  · {n}")
    return 1 if r.interface_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
