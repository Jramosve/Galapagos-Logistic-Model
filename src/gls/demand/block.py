"""B1 Demanda — STUB.

Reparte la base anual por isla (cifras 2025 de la propuesta) y por categoría
(composición ABG 2019), plana por mes y año y sin incertidumbre. Lo que aún no
tiene dato queda en NaN: salidas, m³, visitantes por isla, residentes temporales.
Sustituir por el modelo de drivers y el Monte Carlo de tres capas.
"""
from __future__ import annotations

import numpy as np

from gls.config.registry import Registry
from gls.config.vocab import DESTINATION_ISLANDS, DIRECTIONS, VISITOR_SEGMENTS
from gls.contracts import DemandCube, new_cube

from .population import MIX_PREFIX, equivalent_population, residents_by_island

MONTHS = list(range(1, 13))
SEGMENTS = ("residents", *VISITOR_SEGMENTS, "temporary")


def horizon_years(reg: Registry) -> list[int]:
    base = int(reg.get("dem.base_year"))
    end = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
    return list(range(base, end + 1))


def run(reg: Registry, n_sims: int, seed: int) -> DemandCube:
    years = horizon_years(reg)
    cats = [p.category for p in reg.select(MIX_PREFIX)]
    mix = np.array([p.base for p in reg.select(MIX_PREFIX)])
    isl = np.array([reg.get(f"dem.cargo.in.2025.{i}") for i in DESTINATION_ISLANDS])

    t = np.full((len(years), 12, len(DESTINATION_ISLANDS), len(cats), len(DIRECTIONS)), np.nan, dtype=np.float32)
    t[..., 0] = (isl[:, None] * mix[None, :] / 12.0)[None, None]
    coords = {"sim": list(range(n_sims)), "year": years, "month": MONTHS, "island": list(DESTINATION_ISLANDS),
              "category": cats, "direction": list(DIRECTIONS)}
    dims = DemandCube.D
    t_cube = new_cube(dims, coords, "t/month", values=np.broadcast_to(t, (n_sims, *t.shape)))
    m3_cube = new_cube(dims, coords, "m3/month")  # densidades pendientes

    res = residents_by_island(reg)
    pe = np.full((len(years), 12, len(DESTINATION_ISLANDS), len(SEGMENTS)), np.nan, dtype=np.float32)
    pe[..., 0] = np.array([res[i] for i in DESTINATION_ISLANDS])
    pcoords = {"sim": coords["sim"], "year": years, "month": MONTHS, "island": list(DESTINATION_ISLANDS),
               "segment": list(SEGMENTS)}
    pop_cube = new_cube(("sim", "year", "month", "island", "segment"), pcoords, "persons",
                        values=np.broadcast_to(pe, (n_sims, *pe.shape)))

    ep = equivalent_population(reg)
    notes = [
        "STUB: base 2025 constante en todo el horizonte (hipótesis de crecimiento pendiente)",
        "STUB: perfil mensual plano (solo hay factor punta 2019, no la serie)",
        "STUB: misma composición 2019 en todas las islas",
        "Salidas y m³ en NaN (coeficientes y densidades pendientes)",
        "Visitantes por isla en NaN (falta pernoctación por isla; total archipiélago "
        f"{ep.visitor_equivalent:,.0f} hab. eq.)",
        *ep.warnings,
    ]
    return DemandCube(fields={"t": t_cube, "m3": m3_cube, "pop_eq": pop_cube}, stub=True, notes=notes)
