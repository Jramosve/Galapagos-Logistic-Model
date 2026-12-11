"""Entregables de B2.

python -m gls.network                  → outputs/b2_red_AAMMDD.xlsx, docs/b2_network.md, data/inputs/network/data_requests.csv
python -m gls.network --explorar       → añade la hoja Exploración (todas las combinaciones viables y no dominadas, ~1 min)
python -m gls.network --escenario X    → configuraciones y demanda del escenario X
"""
from __future__ import annotations

import argparse
from datetime import date

import numpy as np

from gls.config.network_tables import load_network_tables
from gls.config.paths import PROJECT_ROOT
from gls.config.scenario import load_scenario

from . import export
from .block import run


def build(scenario: str = "base", explore: bool = False, n_sims: int = 200):
    from gls.orchestrator import annual_inbound_by_island, run_demand, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = min(sc.simulation.n_sims, n_sims)
    reg = sc.resolved_registry()
    tables = load_network_tables(sc.network_tables_path())
    dem = run_demand(sc, reg)
    base = dict(zip(dem.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(dem)[:, 0, :], axis=0)))
    ids = list(dict.fromkeys(tables.preset_ids + list(sc.alternatives)))
    plans = {}
    for a in ids:
        design = size_design(reg, dem, a, sc.percentiles.capacity)
        plans[a] = run(reg, a, 0, base, design.design_demand_t_year, config=sc.network_config(a, tables), tables=tables)
    req = export.data_requests(tables, plans)
    sheets = {
        "Alternativas (D3)": export.alternatives_matrix(tables, plans),
        "Resultados": export.results_table(plans),
        "Flujos": export.flows_table(plans),
        "Compatibilidad reglas (D4)": tables.rules,
        "Compatibilidad pares (D4)": export.pairwise_matrix(tables),
        "Buques (D4)": export.vessel_matrix(tables),
        "Registro B2 (D2)": export.registry_table(reg),
        "Datos pendientes (D2)": req,
        "Nodos": tables.nodes, "Enlaces": tables.links, "Decisiones": tables.decisions, "Rutas": tables.routes,
    }
    if explore:
        sheets["Exploración"] = export.exploration_table(tables)
    out = PROJECT_ROOT / "outputs" / f"b2_red_{date.today():%y%m%d}.xlsx"
    out.parent.mkdir(exist_ok=True)
    export.write_excel(out, sheets)
    (PROJECT_ROOT / "docs" / "b2_network.md").write_text(export.network_doc(tables, reg), encoding="utf-8")
    req.to_csv(tables.path / "data_requests.csv", index=False)
    return out, plans, req


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--escenario", default="base")
    ap.add_argument("--explorar", action="store_true")
    a = ap.parse_args(argv)
    out, plans, req = build(a.escenario, a.explorar)
    for cid, p in plans.items():
        v = next((x for x in p.vessels if x["role"] == "principal"), {})
        print(f"{cid:4} {p.family}  {p.status:24} escalas principal (diseño) {v.get('calls_year', float('nan')):6.1f}  "
              f"pendientes {len(p.pending_inputs)}")
    print(f"Escrito: {out}\nDatos pendientes: {len(req)} ({(req.priority == 'alta').sum()} de prioridad alta)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
