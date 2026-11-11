"""Lector del libro `Demand_Forecast.xlsx` (ALG, con estadísticas SPTMF-MTOP).

Hojas:
- `Traffic Historic`: carga ingresada por buque y mes (bloques anuales) y un
  bloque "Estadísticas Resumen" con el total mensual por año.
- `Sheet1`: población (INEC), turistas, días de estancia, tráfico anual, PIB.

Uso: python -m gls.config.sources.sptmf_workbook data/raw/Demand_Forecast.xlsx
Escribe en data/raw/ (no versionado): historicos_sptmf.xlsx (formato de
gls.config.history, agregado) y escalas_sptmf.xlsx (carga por buque y mes).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import pandas as pd

from ..paths import PROJECT_ROOT

MONTH_COLS = range(5, 17)  # E..P
SOURCE = "SPTMF-MTOP, estadísticas de carga ingresada (Demand_Forecast.xlsx, hoja Traffic Historic)"


@dataclass
class SptmfData:
    monthly: pd.DataFrame                 # year, month, t (resumen; meses no observados excluidos)
    calls: pd.DataFrame                   # year, vessel, month, t, call, flags
    text_cells: list[str]                 # celdas de texto en meses (p. ej. "3011 GLP"), no sumadas
    discrepancies: list[str]              # resumen frente a bloques por buque
    population: pd.Series                 # año → residentes (INEC)
    tourists: pd.Series                   # año → llegadas
    stay_days: float | None
    warnings: list[str] = field(default_factory=list)


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _parse_blocks(ws) -> tuple[pd.DataFrame, dict, list[str]]:
    rows, totals, texts = [], {}, []
    year, vessel, stop = None, None, False
    for r in range(1, ws.max_row + 1):
        c = ws.cell(r, 3).value
        if isinstance(c, str) and c.strip().startswith("Estadísticas Resumen"):
            break
        if isinstance(c, int) and 2000 < c < 2100:
            year, vessel = c, None
            continue
        if year is None:
            continue
        vals = {m: ws.cell(r, col).value for m, col in zip(range(1, 13), MONTH_COLS)}
        if isinstance(c, str) and c.strip().lower() == "total":
            totals[year] = {m: _num(v) for m, v in vals.items()}
            vessel = None
            continue
        if isinstance(c, str) and (c.strip().startswith("*") or c.strip() in ("Buque", "Carga Suelta", "Carga Contenerizada")):
            continue
        if isinstance(c, str) and c.strip():
            vessel, call = c.strip(), 1
        elif c is None and vessel and any(_num(v) for v in vals.values()):
            call = 2  # fila de continuación: segunda escala del mismo buque en el mes
        else:
            continue
        flags = re.findall(r"\*+", vessel)
        name = vessel.replace("*", "").strip()
        for m, v in vals.items():
            if isinstance(v, str) and v.strip() not in ("-", ""):
                texts.append(f"{year}-{m:02d} {name}: '{v.strip()}' (texto, no sumado)")
            t = _num(v)
            if t:
                rows.append(dict(year=year, vessel=name, month=m, t=t, call=call, flags="".join(flags)))
    return pd.DataFrame(rows), totals, texts


def _parse_summary(ws) -> pd.DataFrame:
    start = next(r for r in range(1, ws.max_row + 1)
                 if isinstance(ws.cell(r, 3).value, str) and ws.cell(r, 3).value.startswith("Estadísticas Resumen"))
    rows = []
    for r in range(start + 1, ws.max_row + 1):
        y = ws.cell(r, 3).value
        if isinstance(y, str) and y.startswith("Promedio"):
            break
        if isinstance(y, int):
            for m, col in zip(range(1, 13), MONTH_COLS):
                rows.append(dict(year=y, month=m, t=_num(ws.cell(r, col).value)))
    return pd.DataFrame(rows)


def _row_series(ws, label: str) -> pd.Series:
    years = {c: ws.cell(5, c).value for c in range(1, ws.max_column + 1) if isinstance(ws.cell(5, c).value, int)}
    for r in range(1, 40):
        v = ws.cell(r, 4).value
        if isinstance(v, str) and v.strip().lower() == label.lower():
            return pd.Series({y: _num(ws.cell(r, c).value) for c, y in years.items()}).dropna()
    return pd.Series(dtype=float)


def read(path: Path | str) -> SptmfData:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Traffic Historic"]
    calls, totals, texts = _parse_blocks(ws)
    summ = _parse_summary(ws)
    warns, disc = [], []
    # Meses observados: el total por bloque es > 0. En el año en curso, el resumen
    # extrapola los meses que faltan: se excluyen.
    observed = {(y, m) for y, d in totals.items() for m, v in d.items() if v}
    last = max(totals)
    extrap = [(y, m) for y, m in zip(summ["year"], summ["month"]) if y == last and (y, m) not in observed]
    if extrap:
        warns.append(f"{last}: meses {[m for _, m in extrap]} extrapolados en el resumen; excluidos")
    summ = summ[[(y, m) not in extrap for y, m in zip(summ["year"], summ["month"])]].dropna()
    for y, d in sorted(totals.items()):
        s = summ[summ["year"] == y].set_index("month")["t"]
        diff = [m for m, v in d.items() if v and m in s and abs(s[m] - v) > 0.5]
        if diff:
            disc.append(f"{y}: el resumen difiere del total por buques en los meses {diff} "
                        f"(año: resumen {s.sum():,.0f} t frente a bloques {sum(v for v in d.values() if v):,.0f} t)")
    s1 = wb["Sheet1"]
    stay = _num(s1["G9"].value) if s1["D9"].value and "days" in str(s1["D9"].value).lower() else None
    return SptmfData(monthly=summ.reset_index(drop=True), calls=calls, text_cells=texts, discrepancies=disc,
                     population=_row_series(s1, "Galápagos"), tourists=_row_series(s1, "Galapagos Tourism"),
                     stay_days=stay, warnings=warns)


def to_history(d: SptmfData) -> pd.DataFrame:
    """Formato de gls.config.history, agregado (isla y categoría 'all'); base de pesaje desconocida."""
    h = d.monthly.copy()
    h["island"], h["category"], h["weight_basis"], h["source"] = "all", "all", "desconocido", SOURCE
    return h[["year", "month", "island", "category", "t", "weight_basis", "source"]]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    d = read(argv[0])
    raw = PROJECT_ROOT / "data" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(raw / "historicos_sptmf.xlsx", engine="openpyxl") as xw:
        pd.DataFrame({"Origen": [f"Generado desde {Path(argv[0]).name} con gls.config.sources.sptmf_workbook"]}).to_excel(
            xw, sheet_name="LEEME", index=False)
        to_history(d).to_excel(xw, sheet_name="carga", index=False)
    with pd.ExcelWriter(raw / "escalas_sptmf.xlsx", engine="openpyxl") as xw:
        d.calls.to_excel(xw, sheet_name="escalas", index=False)
    ann = d.monthly.groupby("year")["t"].agg(["sum", "count"])
    print("Total anual (t) y meses observados:")
    print(ann.round(0).to_string())
    for w in d.warnings + d.discrepancies + d.text_cells:
        print("  ·", w)
    print(f"Escrito: {raw / 'historicos_sptmf.xlsx'} y {raw / 'escalas_sptmf.xlsx'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
