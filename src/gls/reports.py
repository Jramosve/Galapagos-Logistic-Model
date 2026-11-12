"""Forecast de demanda: `python -m gls.reports [escenario]` (o `gls-forecast`).

`python -m gls.reports --comparar base turistas_bajo turistas_limitado` escribe
outputs/forecast_demanda_escenarios.xlsx con el forecast año a año de varios escenarios.

Ejecuta B1 con el escenario y escribe outputs/demanda_<escenario>.xlsx con
abanicos (percentiles del gobierno: financiadores, base y capacidad) por año,
categoría e isla. Los percentiles se calculan en B7 (gls.evaluation).
"""
from __future__ import annotations

import sys
from datetime import datetime

import numpy as np

from gls.config.paths import PROJECT_ROOT
from gls.config.scenario import load_scenario
from gls.evaluation.demand_report import fans, write
from gls.orchestrator import run_demand

OUTPUTS = PROJECT_ROOT / "outputs"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "--comparar":
        path, _ = compare(argv[1:] or ["base"])
        print(f"Resultados: {path}")
        return 0
    name = argv[0] if argv else "base"
    sc = load_scenario(name)
    d = run_demand(sc)
    pc = sc.percentiles
    pcts = sorted({pc.lenders, pc.base_case, pc.capacity})
    OUTPUTS.mkdir(exist_ok=True)
    path = OUTPUTS / f"demanda_{sc.name}.xlsx"
    meta = {"escenario": sc.name, "simulaciones": str(sc.simulation.n_sims), "semilla": str(sc.simulation.seed),
            "régimen": sc.policy_regime, "percentiles": ", ".join(f"P{p:g}" for p in pcts),
            "históricos": sc.demand_history or "ninguno", "generado": f"{datetime.now():%Y-%m-%d %H:%M}"}
    write(d, pcts, path, meta)
    tot = fans(d, pcts)["entradas_total"]
    yrs = tot.index
    show = [yrs[0], yrs[min(2, len(yrs) - 1)], *[y for y in yrs if y % 10 == 0], yrs[-1]]
    print(f"Escenario {sc.name}: {sc.simulation.n_sims} simulaciones, régimen {sc.policy_regime}")
    print("Entradas totales (t/año):")
    print(tot.loc[sorted(set(show))].round(0).to_string())
    f = fans(d, pcts)
    if "turistas" in f:
        print("Turistas (llegadas/año):")
        print(f["turistas"].loc[sorted(set(show))].round(0).to_string())
    for n in d.notes:
        print("  ·", n)
    print(f"Resultados: {path}")
    return 0



def compare(names: list[str], path=None):
    """Forecast año a año de varios escenarios (P10/P50/P90 de carga, turistas y residentes) en un Excel."""
    import openpyxl
    from openpyxl.chart import LineChart, Reference
    from openpyxl.styles import Font, PatternFill

    pcts = [10, 50, 90]
    res = {}
    for nm in names:
        sc = load_scenario(nm)
        d = run_demand(sc)
        f = fans(d, pcts)
        res[sc.name] = dict(sc=sc, t=f["entradas_total"], tur=f.get("turistas"), res=f.get("residentes"), notes=d.notes)
    labs = list(res)
    years = list(res[labs[0]]["t"].index)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "carga"
    bold, wf, hd = Font(bold=True), Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79")
    sims = ", ".join(f"{k}: {v['sc'].simulation.n_sims}" for k, v in res.items())
    ws.append([f"Carga de entrada (t/año), P10 / P50 / P90 — simulaciones por escenario: {sims}"])
    ws["A1"].font = bold
    ws.append(["Año"] + [f"{k} P{p}" for k in labs for p in pcts])
    for c in ws[2]:
        c.font, c.fill = wf, hd
    for y in years:
        ws.append([y] + [round(float(res[k]["t"].loc[y, f"P{p}"])) for k in labs for p in pcts])
    for row in ws.iter_rows(min_row=3, min_col=2):
        for c in row:
            c.number_format = "#,##0"
    for i in range(2, 2 + 3 * len(labs)):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 16
    last = len(years) + 2
    ch = LineChart()
    ch.title, ch.height, ch.width = "Carga de entrada P50 por escenario (t/año)", 9, 18
    for j in range(len(labs)):
        ch.add_data(Reference(ws, min_col=3 + 3 * j, min_row=2, max_row=last), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last))
    ws.add_chart(ch, f"{openpyxl.utils.get_column_letter(3 + 3 * len(labs))}2")
    ch2 = LineChart()
    ch2.title, ch2.height, ch2.width = f"{labs[0]}: abanico P10–P90 (t/año)", 9, 18
    for col in (2, 3, 4):
        ch2.add_data(Reference(ws, min_col=col, min_row=2, max_row=last), titles_from_data=True)
    ch2.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last))
    ws.add_chart(ch2, f"{openpyxl.utils.get_column_letter(3 + 3 * len(labs))}22")
    w2 = wb.create_sheet("turistas_poblacion")
    w2.append(["Año", "Residentes"] + [f"Turistas {k} P{p}" for k in labs for p in pcts])
    for c in w2[1]:
        c.font, c.fill = wf, hd
    for y in years:
        w2.append([y, round(float(res[labs[0]]["res"].loc[y, "P50"]))]
                  + [round(float(res[k]["tur"].loc[y, f"P{p}"])) for k in labs for p in pcts])
    for row in w2.iter_rows(min_row=2, min_col=2):
        for c in row:
            c.number_format = "#,##0"
    w3 = wb.create_sheet("escenarios")
    w3.append(["Escenario", "Descripción", "Simulaciones", "Semilla", "Notas del modelo"])
    for c in w3[1]:
        c.font = bold
    for k, v in res.items():
        w3.append([k, v["sc"].description, v["sc"].simulation.n_sims, v["sc"].simulation.seed, " | ".join(v["notes"])])
    w3.column_dimensions["B"].width, w3.column_dimensions["E"].width = 70, 120
    OUTPUTS.mkdir(exist_ok=True)
    path = path or OUTPUTS / "forecast_demanda_escenarios.xlsx"
    wb.save(path)
    return path, res


if __name__ == "__main__":
    raise SystemExit(main())
