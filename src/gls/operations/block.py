"""B3 Simulación operativa — STUB. Resultados con la forma del contrato y en NaN."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.contracts import DemandCube, Design, OpsResults, ServicePlan


def run(reg: Registry, plan: ServicePlan, design: Design, demand: DemandCube) -> OpsResults:
    t = demand.fields["t"]
    coords = {"sim": t.coords["sim"], "island": t.coords["island"]}
    return OpsResults.empty(coords, alternative=plan.alternative, stub=True)
