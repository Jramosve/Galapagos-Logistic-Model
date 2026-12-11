"""Orquestador (spec v0.2 §4).

Reglas:
1. Ningún bloque importa ni llama a otro: solo este módulo encadena.
2. Índice de simulación común: la simulación i de cada bloque consume la i del anterior.
3. Dimensionamiento en dos fases: la capacidad de diseño se fija una vez
   (`size_design`, única excepción declarada a la regla 4) y después se evalúa
   cada simulación con esa infraestructura fija.
4. Los percentiles de resultados solo se calculan en B7.
5. Iteración de flota B2 ↔ B3 hasta cumplir el contorno al menor coste: **todavía no implementada**. Hoy el bucle
   repite B2 → B3 con el mismo diseño `net.fleet.max_iterations` veces, sin criterio de parada ni coste (hace falta B4),
   y lo deja escrito en `RunResult.log`. La flota se dimensiona en B3 (`operations.fleet_opt`), no aquí.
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

SIZING_FUNCTIONS = frozenset({"size_design"})  # excepción declarada a la regla 4 (leída por el check 3)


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


def run(sc: Scenario) -> RunResult:
    reg = sc.resolved_registry()
    n = sc.simulation.n_sims

    dem = run_demand(sc, reg)
    res = RunResult(scenario=sc.name, n_sims=n, demand=dem)
    _check(res, "B1→", dem)
    base_year_t = dict(zip(dem.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(dem)[:, 0, :], axis=0)))

    from gls.config.network_tables import load_network_tables

    tables = load_network_tables(sc.network_tables_path())
    max_iter = int(reg.get("net.fleet.max_iterations"))
    for alt in sc.alternatives:
        design = size_design(reg, dem, alt, sc.percentiles.capacity)
        _check(res, f"dimensionamiento[{alt}]→", design)
        plan = ops = None
        for it in range(max_iter):
            plan = network.run(reg, alt, it, base_year_t, design.design_demand_t_year,
                               config=sc.network_config(alt, tables), tables=tables)
            _check(res, f"B2[{alt}]→", plan)
            ops = operations.run(reg, plan, design, dem)
            _check(res, f"B3[{alt}]→", ops)
            # Sin criterio de parada ni coste (B4): repite con el mismo diseño. No es una optimización.
        cf = costs.run(reg, plan, design, ops, dem, tables=tables)
        _check(res, f"B4[{alt}]→", cf)
        fr = finance.run(reg, cf, dem, ops, sc.perimeter)
        _check(res, f"B5[{alt}]→", fr)
        er = environment.run(reg, plan, ops)
        _check(res, f"B6[{alt}]→", er)
        res.plans[alt], res.designs[alt], res.ops[alt], res.costs[alt], res.fin[alt], res.env[alt] = plan, design, ops, cf, fr, er
        res.log.append(f"{alt}: {max_iter} pasada(s) B2 → B3 con el mismo diseño (sin optimización de flota todavía)")

    pcts = sorted({sc.percentiles.lenders, sc.percentiles.base_case, sc.percentiles.capacity})
    res.decision = evaluation.run(reg, {a: [res.ops[a], res.fin[a], res.env[a]] for a in sc.alternatives}, pcts)
    _check(res, "B7→", res.decision)
    return res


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
