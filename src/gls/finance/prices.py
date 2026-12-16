"""Precios corrientes (nominales): índice de IPC común a costes e ingresos (Javi 16/12/2026).

B4 calcula en USD constantes del año de precios del registro (`fin.cpi.base_year`). Para pasar a USD corrientes se
multiplica cada año por el índice (1 + `fin.cpi.rate`)^(año − año base). El mismo índice indexará las tarifas e
ingresos de B5, de modo que costes e ingresos se inflactan igual y la brecha en términos reales no cambia.
"""
from __future__ import annotations

import math

import numpy as np

from gls.config.registry import Registry
from gls.contracts import CostFrame


def cpi_index(reg: Registry, years) -> np.ndarray:
    """Índice de precios por año (1 en el año base). NaN si falta la tasa o el año base (nunca se supone 0 %)."""
    y = np.asarray(list(years), float)
    try:
        r, y0 = float(reg.get("fin.cpi.rate")), float(reg.get("fin.cpi.base_year"))
    except (KeyError, TypeError, ValueError):
        return np.full(y.shape, np.nan)
    if math.isnan(r) or math.isnan(y0):
        return np.full(y.shape, np.nan)
    return (1.0 + r) ** (y - y0)


def to_nominal(values: np.ndarray, years, reg: Registry, axis: int = -1) -> np.ndarray:
    """USD constantes → USD corrientes a lo largo del eje de años `axis`."""
    idx = cpi_index(reg, years)
    shape = [1] * np.ndim(values)
    shape[axis] = len(idx)
    return np.asarray(values, float) * idx.reshape(shape)


def nominal_costs(cf: CostFrame, reg: Registry) -> np.ndarray:
    """Valores del CostFrame [sim, año, línea] en USD corrientes."""
    return to_nominal(cf.values, cf.years, reg, axis=1)
