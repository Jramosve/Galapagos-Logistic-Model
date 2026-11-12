"""Escenario = registro base + overrides + alternativas + perímetro + gobierno de percentiles."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from .paths import PROJECT_ROOT, SCENARIOS_DIR
from .demand_workbook import load_demand_workbook
from .registry import Registry, load_registry
from .vocab import ALTERNATIVES


class Simulation(BaseModel):
    n_sims: int = Field(gt=0)
    seed: int


class Percentiles(BaseModel):
    base_case: float
    lenders: float
    capacity: float


class Scenario(BaseModel):
    name: str
    description: str = ""
    registry: str
    simulation: Simulation
    policy_regime: str
    perimeter: str | None = None
    alternatives: list[str] = Field(default_factory=lambda: list(ALTERNATIVES))
    percentiles: Percentiles
    demand_workbook: str | None = "data/inputs/demand_parameters.xlsx"
    demand_history: str | None = None      # data/raw/... (no versionado); None = sin bootstrap
    intensity_driver: Literal["fixed", "gdp"] = "fixed"  # tendencia de la intensidad: tasa fija o ligada al PIB
    tourism_scenario: str = "organico"                     # escenario de turistas (dem.vis.<escenario>.*)
    driver_mode: Literal["total", "por_categoria"] = "por_categoria"  # total: todas las categorías con el consumo
    overrides: dict[str, float] = Field(default_factory=dict)

    @staticmethod
    def _abs(p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else PROJECT_ROOT / q

    def registry_path(self) -> Path:
        return self._abs(self.registry)

    def history_path(self) -> Path | None:
        return self._abs(self.demand_history) if self.demand_history else None

    def base_registry(self) -> Registry:
        """Registro CSV + libro de parámetros de demanda, fusionados en un único registro."""
        reg = load_registry(self.registry_path())
        if self.demand_workbook:
            wb = self._abs(self.demand_workbook)
            if not wb.exists():
                reg.load_issues.append(f"No existe el libro de demanda {wb}")
                return reg
            params, issues = load_demand_workbook(wb)
            reg = Registry(reg.params + params, reg.path, reg.columns)
            reg.load_issues += issues
            reg.sources.append(wb)
        return reg

    def resolved_registry(self) -> Registry:
        return self.base_registry().with_overrides(self.overrides)


PERCENTILE_PARAMS = {"base_case": "gov.pct.base_case", "lenders": "gov.pct.lenders", "capacity": "gov.pct.capacity"}


def load_scenario(path: Path | str) -> Scenario:
    path = Path(path)
    if not path.exists() and not path.is_absolute():
        path = SCENARIOS_DIR / path
    if path.suffix == "":
        path = path.with_suffix(".yaml")
    with path.open(encoding="utf-8") as f:
        return Scenario.model_validate(yaml.safe_load(f))
