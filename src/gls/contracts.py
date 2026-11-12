"""Contratos de datos entre bloques (spec v0.2 §3).

Cada contrato declara qué campos lleva y con qué dimensiones. `validate()`
devuelve la lista de incumplimientos (vacía si cumple); el orquestador la
ejecuta en cada interfaz (check 1). Todas las salidas por simulación llevan la
dimensión `sim` (check 2).

Un valor NaN significa "aún no calculado" (bloque en stub o input pendiente),
nunca cero. Los stubs marcan `stub=True`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

import numpy as np
import pandas as pd

from gls.config.vocab import ALTERNATIVES


# --------------------------------------------------------------------------- base
@dataclass
class Cube:
    """Array con dimensiones y coordenadas con nombre."""

    dims: tuple[str, ...]
    coords: dict[str, list]
    values: np.ndarray
    unit: str

    def validate(self, name: str) -> list[str]:
        issues = []
        if set(self.coords) != set(self.dims):
            issues.append(f"{name}: coords {sorted(self.coords)} ≠ dims {list(self.dims)}")
            return issues
        expected = tuple(len(self.coords[d]) for d in self.dims)
        if self.values.shape != expected:
            issues.append(f"{name}: forma {self.values.shape} ≠ {expected} {self.dims}")
        if not self.unit:
            issues.append(f"{name}: sin unidad")
        return issues

    @property
    def n_sims(self) -> int | None:
        return len(self.coords["sim"]) if "sim" in self.coords else None

    def sel(self, **kw) -> np.ndarray:
        idx = tuple(self.coords[d].index(kw[d]) if d in kw else slice(None) for d in self.dims)
        return self.values[idx]


def new_cube(dims, coords, unit, fill=np.nan, values=None) -> Cube:
    shape = tuple(len(coords[d]) for d in dims)
    if values is None:
        values = np.broadcast_to(np.float32(fill), shape)  # vista sin memoria para stubs
    return Cube(tuple(dims), {d: list(coords[d]) for d in dims}, values, unit)


@dataclass
class CubeBundle:
    """Contrato formado por varios Cubes con nombre y dimensiones fijadas por la spec."""

    SPEC: ClassVar[dict[str, tuple[tuple[str, ...], str]]] = {}
    fields: dict[str, Cube] = field(default_factory=dict)
    stub: bool = True

    def validate(self) -> list[str]:
        cls = type(self).__name__
        issues = []
        for name, (dims, unit) in self.SPEC.items():
            c = self.fields.get(name)
            if c is None:
                issues.append(f"{cls}.{name}: falta")
                continue
            if c.dims != dims:
                issues.append(f"{cls}.{name}: dims {c.dims} ≠ {dims}")
            if c.unit != unit:
                issues.append(f"{cls}.{name}: unidad '{c.unit}' ≠ '{unit}'")
            issues += c.validate(f"{cls}.{name}")
        extra = set(self.fields) - set(self.SPEC)
        issues += [f"{cls}.{x}: campo no previsto en el contrato" for x in sorted(extra)]
        return issues

    def cubes(self) -> dict[str, Cube]:
        return dict(self.fields)

    @classmethod
    def empty(cls, coords: dict[str, list], **extra) -> "CubeBundle":
        return cls(fields={n: new_cube(d, coords, u) for n, (d, u) in cls.SPEC.items()}, **extra)


# --------------------------------------------------------------------------- B1
@dataclass
class DemandCube(CubeBundle):
    """B1 → [sim, año, mes, isla, categoría ABG, sentido] en t y m³; PopEq [sim, año, mes, isla, segmento].

    La dimensión `mes` de la spec se desdobla en (año, mes del año) para mantener
    explícita la estacionalidad; es equivalente a un índice mensual del horizonte.
    """

    D = ("sim", "year", "month", "island", "category", "direction")
    SPEC: ClassVar = {
        "t": (D, "t/month"),
        "m3": (D, "m3/month"),
        "pop_eq": (("sim", "year", "month", "island", "segment"), "persons"),
        "residents": (("sim", "year"), "persons"),
        "visitors": (("sim", "year"), "visitors/year"),
    }
    notes: list[str] = field(default_factory=list)
    regimes: list[str] = field(default_factory=list)  # régimen de política de cada simulación
    draws: dict = field(default_factory=dict)          # sorteos por simulación (trazabilidad y auditoría)


# --------------------------------------------------------------------------- B2
@dataclass
class ServicePlan:
    """B2 → plan de servicio por alternativa e iteración de flota."""

    alternative: str
    iteration: int
    legs: list[dict] = field(default_factory=list)          # {origin, destination, calls}
    vessels: list[dict] = field(default_factory=list)       # {vessel_id, n}
    frequency_per_month: float = float("nan")
    cargo_unit: str | None = None                           # Lo-Lo | Ro-Ro | paletizada
    conversion: dict[str, float] = field(default_factory=dict)  # t/m³ → unidades
    intra_island: list[dict] = field(default_factory=list)
    stub: bool = True

    def validate(self) -> list[str]:
        issues = []
        if self.alternative not in ALTERNATIVES:
            issues.append(f"ServicePlan: alternativa '{self.alternative}' no válida")
        if self.iteration < 0:
            issues.append("ServicePlan: iteración negativa")
        if not self.stub and not self.legs:
            issues.append("ServicePlan: plan sin tramos")
        return issues


# ------------------------------------------------------------ fase de dimensionamiento
@dataclass
class Design:
    """Capacidad de diseño fijada una sola vez (spec §4.3). Excepción declarada a la regla 4."""

    alternative: str
    design_percentile: float
    design_demand_t_year: dict[str, float]                  # por isla
    yard_area_m2: dict[str, float] = field(default_factory=dict)
    berth_length_m: dict[str, float] = field(default_factory=dict)
    n_berths: dict[str, float] = field(default_factory=dict)
    fleet: list[dict] = field(default_factory=list)
    stub: bool = True

    def validate(self) -> list[str]:
        issues = []
        if not (0 < self.design_percentile < 100):
            issues.append("Design: percentil de diseño fuera de (0, 100)")
        if not self.design_demand_t_year:
            issues.append("Design: sin demanda de diseño por isla")
        return issues


# --------------------------------------------------------------------------- B3
@dataclass
class OpsResults(CubeBundle):
    """B3 → [sim, alternativa]. Intermedios (cantidades) y operativos."""

    SPEC: ClassVar = {
        # intermedios
        "sailing_hours": (("sim",), "hours"),
        "port_hours": (("sim", "island"), "hours"),
        "fuel_t": (("sim",), "t/year"),
        "moves": (("sim", "island"), "count"),
        "transshipments": (("sim",), "count"),
        "yard_inventory_peak_t": (("sim", "island"), "t"),
        "dwell_days": (("sim", "island"), "days"),
        "berth_occupancy": (("sim", "island"), "fraction"),
        # operativos
        "e2e_days": (("sim", "island"), "days"),
        "frequency_per_month": (("sim", "island"), "count"),
        "vessel_occupancy": (("sim",), "fraction"),
        "abg_queue_hours": (("sim", "island"), "hours"),
        "contour_compliance": (("sim",), "fraction"),
        "p_gap_gt_autonomy": (("sim",), "fraction"),
    }
    alternative: str = ""


# --------------------------------------------------------------------------- B4
COSTFRAME_COLUMNS = ("sim", "year", "item", "actor", "kind", "capex_method", "value_usd")
ACTORS = ("concesionario", "armador", "Estado", "OPG", "ABG")


@dataclass
class CostFrame:
    """B4 → [sim, año, partida, actor, CapEx/OpEx, capex_method]."""

    alternative: str
    df: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=list(COSTFRAME_COLUMNS)))
    stub: bool = True

    def validate(self) -> list[str]:
        issues = []
        missing = [c for c in COSTFRAME_COLUMNS if c not in self.df.columns]
        if missing:
            return [f"CostFrame: faltan columnas {missing}"]
        bad_actor = set(self.df["actor"]) - set(ACTORS)
        bad_kind = set(self.df["kind"]) - {"capex", "opex"}
        bad_method = set(self.df["capex_method"]) - {"paramétrico", "fijo", "na"}
        if bad_actor:
            issues.append(f"CostFrame: actores no válidos {sorted(bad_actor)}")
        if bad_kind:
            issues.append(f"CostFrame: tipos no válidos {sorted(bad_kind)}")
        if bad_method:
            issues.append(f"CostFrame: capex_method no válido {sorted(bad_method)}")
        return issues


# --------------------------------------------------------------------------- B5
@dataclass
class FinResults(CubeBundle):
    """B5 → [sim, alternativa, perímetro]. Lente sistema y lente APP."""

    SPEC: ClassVar = {
        "system_cost_usd_per_t": (("sim", "island"), "USD/t"),
        "npv_system_usd": (("sim",), "USD"),
        "revenue_usd": (("sim", "year"), "USD/year"),
        "npv_app_usd": (("sim",), "USD"),
        "irr_project": (("sim",), "1/year"),
        "irr_equity": (("sim",), "1/year"),
        "dscr_min": (("sim",), "ratio"),
        "breakeven_tariff_usd_per_t": (("sim",), "USD/t"),
        "tariff_gap_usd_per_t": (("sim",), "USD/t"),
        "vfm_usd": (("sim",), "USD"),
        "sources_usd": (("sim",), "USD"),
        "uses_usd": (("sim",), "USD"),
    }
    alternative: str = ""
    perimeter: str | None = None


# --------------------------------------------------------------------------- B6
@dataclass
class EnvResults(CubeBundle):
    """B6 → [sim, alternativa]."""

    SPEC: ClassVar = {
        "ghg_tco2e": (("sim",), "t/year"),
        "local_pollutants_t": (("sim",), "t/year"),
        "spill_index": (("sim",), "ratio"),
        "invasive_index": (("sim",), "ratio"),
        "footprint_m2": (("sim",), "m2"),
        "dredging_m3": (("sim",), "m3"),
        "waste_exported_t": (("sim",), "t/year"),
        "exclusion_flag": (("sim",), "fraction"),
    }
    alternative: str = ""


# --------------------------------------------------------------------------- B7
@dataclass
class Decision:
    """B7 → percentiles por resultado, ranking, robustez e inputs para la Matriz de Riesgos."""

    percentiles: dict[str, dict[str, dict[float, float]]] = field(default_factory=dict)  # alt → resultado → {p: v}
    ranking: list[str] | None = None
    robustness: dict[str, float] | None = None
    risk_inputs: list[dict] = field(default_factory=list)
    stub: bool = True

    def validate(self) -> list[str]:
        issues = []
        if self.ranking is not None and len(set(self.ranking)) != len(self.ranking):
            issues.append("Decision: ranking con alternativas repetidas")
        return issues
