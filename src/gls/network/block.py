"""B2 Alternativas y red — STUB.

Devuelve un plan vacío por alternativa: falta el catálogo de buques, las
distancias y calados por isla (inputs de Javi) y la definición de A–D.
"""
from __future__ import annotations

from gls.config.registry import Registry
from gls.contracts import ServicePlan


def run(reg: Registry, alternative: str, iteration: int, annual_demand_t: dict[str, float]) -> ServicePlan:
    return ServicePlan(alternative=alternative, iteration=iteration, stub=True)
