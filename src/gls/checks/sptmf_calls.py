"""Variabilidad de las escalas a partir de la serie SPTMF por buque y mes (data/raw, no versionado).

Asigna cada buque a su ruta (data/inputs/operations/vessel_routes.csv) y calcula, por ruta y periodo:
carga por escala (media, desviación, CV, P10–P90), escalas por mes y variabilidad de la carga mensual.
Son objetivos de calibración de B3 (la serie no tiene fechas dentro del mes).
Uso: python -m gls.checks.sptmf_calls [año_desde año_hasta]
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from gls.config.paths import DATA_DIR, PROJECT_ROOT

ROUTES = DATA_DIR / "inputs" / "operations" / "vessel_routes.csv"
RAW = PROJECT_ROOT / "data" / "raw" / "Demand_Forecast.xlsx"


def calls_table(path=RAW) -> pd.DataFrame:
    from gls.config.sources.sptmf_workbook import read

    d = read(path)
    c = pd.DataFrame({k: d.calls[k] for k in ("year", "vessel", "month", "t", "call")})
    c["vessel"] = c["vessel"].str.upper().str.strip()
    routes = pd.read_csv(ROUTES).set_index("vessel")["route"]
    c["route"] = c["vessel"].map(routes).fillna("otros")
    c["t_per_call"] = c["t"] / c["call"]
    return c


def stats(c: pd.DataFrame, y0: int, y1: int) -> pd.DataFrame:
    x = c[(c["year"] >= y0) & (c["year"] <= y1)]
    out = []
    for r, g in x.groupby("route"):
        if r == "otros":
            continue
        calls = g.loc[g.index.repeat(g["call"])]                     # una fila por escala
        m = g.groupby(["year", "month"]).agg(calls=("call", "sum"), t=("t", "sum"))
        full = pd.MultiIndex.from_product([range(y0, y1 + 1), range(1, 13)], names=["year", "month"])
        m = m.reindex(full, fill_value=0)
        m = m[~((m.index.get_level_values(0) == c["year"].max()) & (m["calls"] == 0))]   # meses aún sin dato
        out.append({"ruta": r, "periodo": f"{y0}–{y1}", "escalas": int(g["call"].sum()),
                    "t/escala media": calls["t_per_call"].mean(), "t/escala desv.": calls["t_per_call"].std(),
                    "CV t/escala": calls["t_per_call"].std() / calls["t_per_call"].mean(),
                    "P10 t/escala": np.percentile(calls["t_per_call"], 10), "P90 t/escala": np.percentile(calls["t_per_call"], 90),
                    "escalas/mes media": m["calls"].mean(), "meses sin escala": int((m["calls"] == 0).sum()),
                    "máx. escalas/mes": int(m["calls"].max()), "CV t/mes": m["t"].std() / m["t"].mean()})
    return pd.DataFrame(out)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    y0, y1 = (int(argv[0]), int(argv[1])) if len(argv) == 2 else (2023, 2025)
    pd.set_option("display.width", 200)
    print(stats(calls_table(), y0, y1).round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
