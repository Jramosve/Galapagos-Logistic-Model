"""B4 Costes — STUB. CostFrame vacío: faltan costes unitarios ALG y partidas fijas por alternativa."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.contracts import CostFrame, Design, OpsResults, ServicePlan


def run(reg: Registry, plan: ServicePlan, design: Design, ops: OpsResults) -> CostFrame:
    return CostFrame(alternative=plan.alternative, stub=True)
