"""Población equivalente = residentes + pernoctaciones/365 + residentes temporales (CLAUDE.md).

Las pernoctaciones de visitantes se desglosan por tipo de alojamiento
(`dem.visitors.lodging.share.*`): tierra, a bordo y casas de familiares o amigos.
Con la misma estancia en todos los segmentos el total no cambia; el desglose
permite asignar a cada segmento su propia intensidad de consumo (cruceros como
segmento propio) y aplicar regímenes de política por separado.

Los residentes temporales todavía no están en el registro: si falta el parámetro
se excluyen y se devuelve una advertencia en lugar de suponer un valor.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from gls.config.registry import Registry

DAYS_PER_YEAR = 365  # constante de calendario, no parámetro del modelo
LODGING_PREFIX = "dem.visitors.lodging.share."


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


def intensity_per_equivalent_resident(reg: Registry) -> float:
    """t de entrada por habitante equivalente y año en el año base."""
    return reg.get("dem.cargo.in.2025.total") / equivalent_population(reg).total
