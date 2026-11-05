"""Escenario = registro base + overrides + alternativas + perímetro + gobierno de percentiles."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .paths import PROJECT_ROOT, SCENARIOS_DIR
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
    overrides: dict[str, float] = Field(default_factory=dict)

    def registry_path(self) -> Path:
        p = Path(self.registry)
        return p if p.is_absolute() else PROJECT_ROOT / p

    def base_registry(self) -> Registry:
        return load_registry(self.registry_path())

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
