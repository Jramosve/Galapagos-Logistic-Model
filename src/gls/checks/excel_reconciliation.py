"""Conciliación del modelo de demanda (B1) con el libro Excel del equipo (Demand_Forecast_Results_*.xlsx).

Replica la fórmula de la hoja "Forecast Model" con sus propios inputs y aplica, una a una, las
diferencias de método frente al modelo `gls`, para medir cuánto explica cada una.

Uso: python -m gls.checks.excel_reconciliation [ruta del Excel]  (por defecto data/raw/Demand_Forecast_Results_261116.xlsx)
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from gls.config.paths import PROJECT_ROOT

DEFAULT = PROJECT_ROOT / "data" / "raw" / "Demand_Forecast_Results_261116.xlsx"
FIRST_COL = 9                       # columna I = 2012
SCENARIOS = {"organico": 11, "limitado": 14, "restringido": 17}   # filas P10 de Results (en el Excel: orgánico, bajo, limitado)


@dataclass(frozen=True)
class Method:
    """Hipótesis de método. Los valores por defecto reproducen el Excel del equipo."""

    calib_with_rel: bool = False        # consumo por habitante 2025 calculado con el 1,1 de los turistas
    target_inclusive: bool = False      # objetivo nacional también en el año objetivo (≤ 2029)
    organic_gdp_elast: float = 1.0      # elasticidad al PIB del orgánico después del objetivo
    limitado_elast: float | None = None     # None = la del Excel (cociente de TCAC de turistas)
    restringido_elast: float | None = None
    sigma_t: float | None = None        # None = la del Excel
    ramp_years: float = 34.0            # años de la rampa de incertidumbre
    leap_days: bool = True              # días reales del año (366 en bisiestos)


@dataclass
class ExcelInputs:
    years: list[int]
    gdp: np.ndarray
    residents: np.ndarray
    tourists_hist: dict[int, float]
    traffic_hist: dict[int, float]
    stay: float
    rel: float
    target: float
    target_year: int
    target_elast: float
    sigma_t: float
    sigma_c: float
    limitado_elast: float
    restringido_elast: float
    results: dict[str, pd.DataFrame]   # P10/P50/P90 del Excel (valores calculados al guardar)


def read_excel(path: Path | str = DEFAULT) -> ExcelInputs:
    ws = openpyxl.load_workbook(path, data_only=True)["Forecast Model"]
    cols = []
    c = FIRST_COL
    while isinstance(ws.cell(23, c).value, (int, float)):
        cols.append(c)
        c += 1
    years = [2012 + i for i in range(len(cols))]
    row = lambda r: np.array([float(ws.cell(r, c).value) for c in cols])
    hist = lambda r: {y: float(ws.cell(r, c).value) for y, c in zip(years, cols) if isinstance(ws.cell(r, c).value, (int, float))}
    results = {}
    for sc, r0 in SCENARIOS.items():
        results[sc] = pd.DataFrame({p: [ws.cell(r0 + k, c).value for c in cols] for k, p in enumerate(("P10", "P50", "P90"))},
                                   index=years).loc[2025:]
    return ExcelInputs(years=years, gdp=row(23), residents=row(28), tourists_hist=hist(32), traffic_hist=hist(34),
                       stay=float(ws["H31"].value), rel=float(ws["G96"].value), target=float(ws["G93"].value),
                       target_year=int(ws["G94"].value), target_elast=float(ws["G95"].value), sigma_t=float(ws["G62"].value),
                       sigma_c=float(ws["G86"].value), limitado_elast=float(ws["G106"].value), restringido_elast=float(ws["G108"].value),
                       results=results)


def _days(y: int, leap: bool) -> int:
    return 366 if leap and (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 365


def tourists_path(x: ExcelInputs, scenario: str, m: Method) -> np.ndarray:
    ys = x.years
    g = np.r_[np.nan, x.gdp[1:] / x.gdp[:-1] - 1]
    t = np.full(len(ys), np.nan)
    i0 = ys.index(2025)
    t[i0] = x.tourists_hist[2025]
    for i in range(i0 + 1, len(ys)):
        y = ys[i]
        if scenario == "organico":
            early = y <= x.target_year if m.target_inclusive else y < x.target_year
            gr = x.target * x.target_elast if early else m.organic_gdp_elast * g[i]
        elif scenario == "limitado":
            gr = (m.limitado_elast if m.limitado_elast is not None else x.limitado_elast) * g[i]
        else:
            gr = (m.restringido_elast if m.restringido_elast is not None else x.restringido_elast) * g[i]
        t[i] = t[i - 1] * (1 + gr)
    return t


def simulate(x: ExcelInputs, scenario: str, m: Method, n: int = 1000, seed: int = 20261104) -> pd.DataFrame:
    """P10/P50/P90 (t/año) con la fórmula del Excel: c × fc × (residentes + turistas × ft × estancia × 1,1 / días)."""
    ys = x.years
    i0 = ys.index(2025)
    yrs = ys[i0:]
    T = tourists_path(x, scenario, m)[i0:]
    R = x.residents[i0:]
    days = np.array([_days(y, m.leap_days) for y in yrs])
    pop25 = R[0] + T[0] * x.stay * (x.rel if m.calib_with_rel else 1.0) / days[0]
    c = x.traffic_hist[2025] / pop25
    w = np.array([0 if y <= 2025 else min(1, (y - 2025) / m.ramp_years) for y in yrs])
    st = m.sigma_t if m.sigma_t is not None else x.sigma_t
    rng = np.random.default_rng(seed)
    zt, zc = rng.standard_normal((2, n, 1))
    ft = np.exp(st * zt * w - (st * w) ** 2 / 2)
    fc = np.exp(x.sigma_c * zc * w - (x.sigma_c * w) ** 2 / 2)
    v = c * fc * (R + T * ft * x.stay * x.rel / days)
    v[:, 0] = x.traffic_hist[2025]
    return pd.DataFrame({p: np.percentile(v, q, axis=0) for p, q in (("P10", 10), ("P50", 50), ("P90", 90))}, index=yrs)


def steps(model_sigma_t: float = 0.0791, model_ramp: float = 36.0, model_elast: dict | None = None) -> list[tuple[str, Method]]:
    e = model_elast or {"organico": 1.83, "limitado": 0.80, "restringido": 0.50}
    m0 = Method()
    m1 = replace(m0, calib_with_rel=True)
    m2 = replace(m1, target_inclusive=True)
    m3 = replace(m2, organic_gdp_elast=e["organico"], limitado_elast=e["limitado"], restringido_elast=e["restringido"])
    m4 = replace(m3, sigma_t=model_sigma_t)
    m5 = replace(m4, ramp_years=model_ramp, leap_days=False)
    return [
        ("0. Excel del equipo (réplica)", m0),
        ("1. Consumo por habitante 2025 calculado con el 1,1", m1),
        ("2. Objetivo nacional también en 2029", m2),
        ("3. Elasticidades del modelo (1,83 / 0,80 / 0,50)", m3),
        ("4. σ turistas sin 2022 (0,0791)", m4),
        ("5. Rampa de 36 años y 365 días", m5),
    ]


def reconcile(path: Path | str = DEFAULT, years=(2030, 2045, 2060)) -> pd.DataFrame:
    x = read_excel(path)
    rows = []
    for sc in SCENARIOS:
        ex = x.results[sc]
        rows.append({"escenario": sc, "paso": "Excel (valores guardados)", **{f"P50 {y}": ex.loc[y, "P50"] for y in years}})
        for lab, m in steps():
            r = simulate(x, sc, m)
            rows.append({"escenario": sc, "paso": lab, **{f"P50 {y}": r.loc[y, "P50"] for y in years}})
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    df = reconcile(argv[0] if argv else DEFAULT)
    pd.set_option("display.width", 200)
    print(df.round(0).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
