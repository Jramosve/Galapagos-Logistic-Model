"""Forecast de demanda: `python -m gls.reports [escenario]` (o `gls-forecast`).

Ejecuta B1 con el escenario y escribe outputs/demanda_<escenario>.xlsx con
abanicos (percentiles del gobierno: financiadores, base y capacidad) por año,
categoría e isla. Los percentiles se calculan en B7 (gls.evaluation).
"""
from __future__ import annotations

import sys
from datetime import datetime

import numpy as np

from gls.config.paths import PROJECT_ROOT
from gls.config.scenario import load_scenario
from gls.evaluation.demand_report import fans, write
from gls.orchestrator import run_demand

OUTPUTS = PROJECT_ROOT / "outputs"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    name = argv[0] if argv else "base"
    sc = load_scenario(name)
    d = run_demand(sc)
    pc = sc.percentiles
    pcts = sorted({pc.lenders, pc.base_case, pc.capacity})
    OUTPUTS.mkdir(exist_ok=True)
    path = OUTPUTS / f"demanda_{sc.name}.xlsx"
    meta = {"escenario": sc.name, "simulaciones": str(sc.simulation.n_sims), "semilla": str(sc.simulation.seed),
            "régimen": sc.policy_regime, "percentiles": ", ".join(f"P{p:g}" for p in pcts),
            "históricos": sc.demand_history or "ninguno", "generado": f"{datetime.now():%Y-%m-%d %H:%M}"}
    write(d, pcts, path, meta)
    tot = fans(d, pcts)["entradas_total"]
    yrs = tot.index
    show = [yrs[0], yrs[min(2, len(yrs) - 1)], *[y for y in yrs if y % 10 == 0], yrs[-1]]
    print(f"Escenario {sc.name}: {sc.simulation.n_sims} simulaciones, régimen {sc.policy_regime}")
    print("Entradas totales (t/año):")
    print(tot.loc[sorted(set(show))].round(0).to_string())
    f = fans(d, pcts)
    if "turistas" in f:
        print("Turistas (llegadas/año):")
        print(f["turistas"].loc[sorted(set(show))].round(0).to_string())
    for n in d.notes:
        print("  ·", n)
    print(f"Resultados: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
