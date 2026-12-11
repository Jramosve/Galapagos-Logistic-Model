"""B6 Ambiental — STUB. Indicadores en NaN: faltan factores de emisión y precios sombra (MEF/CAF)."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.contracts import EnvResults, OpsResults, ServicePlan


def run(reg: Registry, plan: ServicePlan, ops: OpsResults) -> EnvResults:
    return EnvResults.empty({"sim": ops.fields["fuel_t"].coords["sim"]}, alternative=plan.alternative, stub=True)
