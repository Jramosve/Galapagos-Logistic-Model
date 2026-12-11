"""B5 Financiero — STUB. Lente sistema y lente APP en NaN."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.contracts import CostFrame, DemandCube, FinResults, OpsResults


def run(reg: Registry, costs: CostFrame, demand: DemandCube, ops: OpsResults, perimeter: str | None) -> FinResults:
    t = demand.fields["t"]
    coords = {"sim": t.coords["sim"], "island": t.coords["island"], "year": t.coords["year"]}
    return FinResults.empty(coords, alternative=costs.alternative, perimeter=perimeter, stub=True)
