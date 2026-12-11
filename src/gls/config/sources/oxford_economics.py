"""Lector de descargas CSV de Oxford Economics (Global Economic Databank).

Uso: python -m gls.config.sources.oxford_economics data/raw/<descarga>.csv [--write]
Con --write actualiza la columna `gdp_growth` de la hoja `sendas` del libro de
demanda (crecimiento real del PIB, % → fracción) y su fila en `sendas_meta`.
Los años del horizonte posteriores al último de la descarga se extienden con la
última tasa (se anota en el método).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pandas as pd

from ..demand_workbook import WORKBOOK_PATH


def read_growth(path: Path | str, location: str = "Ecuador") -> tuple[pd.Series, dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    years = {i: int(h) for i, h in enumerate(head) if h.isdigit()}
    col = {h: i for i, h in enumerate(head)}
    for r in rows[1:]:
        if r and r[col["Location"]] == location and r[col["Measurement"]].startswith("% change"):
            s = pd.Series({y: float(r[i]) / 100 for i, y in years.items() if r[i] != ""})
            meta = {k: r[col[k]] for k in ("Indicator", "Source", "Base year price", "Historical end", "Date of last update")
                    if k in col}
            return s, meta
    raise ValueError(f"No hay serie '% change y/y' para {location} en {path}")


def write_to_workbook(s: pd.Series, meta: dict, wb: Path = WORKBOOK_PATH, file_name: str = "") -> list[int]:
    sh = pd.read_excel(wb, sheet_name=None, dtype=object)
    sd = sh["sendas"]
    years = [int(y) for y in sd["year"]]
    hist_end = int(str(meta.get("Historical end", "0"))[:4] or 0)
    ext = [y for y in years if y > s.index.max()]
    vals = {y: (s[y] if y in s.index else s.iloc[-1]) for y in years}
    sd["gdp_growth"] = [None if y <= min(years) else round(float(vals[y]), 6) for y in years]  # año base sin tasa
    sh["sendas"] = sd
    m = sh["sendas_meta"]
    m = m[m["driver"] != "gdp_growth"]
    row = {"driver": "gdp_growth", "unit": "1/year",
           "source": f"Oxford Economics, {meta.get('Indicator', 'GDP')} ({meta.get('Source', '')}; actualización {meta.get('Date of last update', '')}){' — ' + file_name if file_name else ''}",
           "year": 2026, "status": "estimado",
           "method": f"Proyección Oxford Economics (histórico hasta {hist_end}); precios encadenados {meta.get('Base year price', '')}"
                     + (f"; {ext[0]}–{ext[-1]} extendido con la última tasa ({s.iloc[-1]:.2%})" if ext else ""),
           "editable_by": "cliente", "notes": "Licencia Oxford Economics de ALG: uso interno del proyecto"}
    sh["sendas_meta"] = pd.concat([m, pd.DataFrame([row])], ignore_index=True)
    with pd.ExcelWriter(wb, engine="openpyxl") as xw:
        for n, df in sh.items():
            df.to_excel(xw, sheet_name=n, index=False)
        for ws in xw.book.worksheets:
            for c in ws.columns:
                w = max(len(str(x.value)) if x.value is not None else 0 for x in c)
                ws.column_dimensions[c[0].column_letter].width = min(max(10, w + 2), 70)
            if ws.title != "LEEME":
                ws.freeze_panes = "B2"
    return ext


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    s, meta = read_growth(argv[0])
    print(meta)
    print(s.loc[2024:2035].map(lambda v: f"{v:.2%}").to_string())
    if "--write" in argv:
        ext = write_to_workbook(s, meta, file_name=Path(argv[0]).name)
        print(f"Escrito en {WORKBOOK_PATH} (gdp_growth); extendidos: {ext}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
