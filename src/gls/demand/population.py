"""Población equivalente = residentes + pernoctaciones/365 + residentes temporales (CLAUDE.md).

Pernoctaciones desglosadas por tipo de alojamiento (`dem.visitors.lodging.share.*`).
Con la misma estancia en todos los segmentos el total no cambia; el desglose
permite un consumo propio por segmento. Los residentes temporales aún no están
en el registro: se excluyen con advertencia en lugar de suponer un valor.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from gls.config.registry import Registry

DAYS_PER_YEAR = 365  # constante de calendario
LODGING_PREFIX = "dem.visitors.lodging.share."
MIX_PREFIX = "dem.cargo.mix2019.share."


@dataclass
class EquivalentPopulation:
    residents: float
    visitor_equivalent_by_segment: dict[str, float]
    temporary_residents: float | None
    warnings: list[str] = field(default_factory=list)

    @property
    def visitor_equivalent(self) -> float:
        return sum(self.visitor_equivalent_by_segment.values())

    @property
    def total(self) -> float:
        return self.residents + self.visitor_equivalent + (self.temporary_residents or 0.0)


def equivalent_population(reg: Registry) -> EquivalentPopulation:
    warnings = []
    residents = reg.get("dem.pop.res.total")
    nights = reg.get("dem.visitors.total.2025") * reg.get("dem.visitors.stay_nights")
    shares = {p.id[len(LODGING_PREFIX):]: p.base for p in reg.select(LODGING_PREFIX)}
    if not shares:
        warnings.append("Sin reparto por tipo de alojamiento: visitantes en un único segmento")
        shares = {"all": 1.0}
    by_segment = {k: nights * s / DAYS_PER_YEAR for k, s in shares.items()}
    temp = reg.get("dem.pop.temp.total") if "dem.pop.temp.total" in reg else None
    if temp is None:
        warnings.append("Residentes temporales sin dato en el registro (dem.pop.temp.total): excluidos")
    return EquivalentPopulation(residents, by_segment, temp, warnings)


def residents_by_island(reg: Registry) -> dict[str, float]:
    """Floreana en valor absoluto; el resto reparte (total − Floreana) con 60/29/11.

    Supuesto: las ~30.000 incluyen Floreana (pendiente de confirmar; efecto < 0,5%).
    """
    flo = reg.get("dem.pop.res.floreana")
    rest = reg.get("dem.pop.res.total") - flo
    out = {p.island: rest * p.base for p in reg.select("dem.pop.res.share.")}
    out["floreana"] = flo
    return out


def intensity_per_equivalent_resident(reg: Registry) -> float:
    """t de entrada por habitante equivalente y año (agregado; solo referencia)."""
    return reg.get("dem.cargo.in.2025.total") / equivalent_population(reg).total


def intensity_by_driver(reg: Registry, categories: dict[str, dict]) -> dict[str, float]:
    """Toneladas del año base por driver y, para consumo, t por habitante equivalente.

    Usa la composición 2019 (peso bruto) sobre las 87.000 t: hereda el problema
    pendiente de la base de pesaje.
    """
    total = reg.get("dem.cargo.in.2025.total")
    by_driver: dict[str, float] = {}
    for p in reg.select(MIX_PREFIX):
        drv = categories[p.category]["driver"]
        by_driver[drv] = by_driver.get(drv, 0.0) + total * p.base
    out = {f"t.{k}": v for k, v in by_driver.items()}
    out["consumo_t_per_popeq"] = by_driver.get("consumo", 0.0) / equivalent_population(reg).total
    return out
