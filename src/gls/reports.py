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
    if argv and argv[0] == "--simulaciones":
        path, err = export_simulations(argv[1] if len(argv) > 1 else "base")
        print(f"Simulaciones: {path} (máx. diferencia modelo vs fórmula: {err:.2e})")
        return 0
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



def export_simulations(name: str, path=None):
    """Exporta cada simulación de un escenario con una hoja que recalcula el total anual con fórmulas.

    Total(s, y) = T0 · (r_comp · R(y)/R0 + v_comp · V(s, y)/V0) / E0 · f(s, y)
    con R = residentes, V = turistas de la simulación s y f = factor del consumo por habitante.
    Válido en modo total sin Dirichlet ni eventos (el reparto por mes, isla y categoría no cambia el total anual).
    """
    import numpy as np
    import openpyxl
    from openpyxl.styles import Font

    from gls.orchestrator import annual_inbound_by_island

    sc = load_scenario(name)
    d = run_demand(sc)
    dr = d.draws
    years = d.fields["t"].coords["year"]
    n = sc.simulation.n_sims
    tot = annual_inbound_by_island(d).sum(axis=2)                     # [sim, year]
    V = np.asarray(d.fields["visitors"].values, float)
    R = np.asarray(d.fields["residents"].values, float)[0]
    f = np.asarray(dr["factor_consumo_por_habitante"], float)
    wb = openpyxl.Workbook()
    bold = Font(bold=True)
    ws = wb.active
    ws.title = "parametros"
    rows = [("T0 (t, año base)", dr["base_t"]), ("R0 (residentes base)", dr["R0"]), ("V0 (turistas base)", dr["V0"]),
            ("r_comp = R0 × 1", dr["r_comp"]), ("v_comp = V0 × 8 / 365 × 1,1", dr["v_comp"]), ("E0 = r_comp + v_comp", dr["E0"])]
    for i, (k, v) in enumerate(rows, start=1):
        ws.cell(i, 1, k).font = bold
        ws.cell(i, 2, float(v))
    ws.cell(8, 1, "Escenario").font = bold
    ws.cell(8, 2, sc.name)
    ws.cell(9, 1, "Simulaciones").font = bold
    ws.cell(9, 2, n)
    ws.cell(10, 1, "Semilla").font = bold
    ws.cell(10, 2, sc.simulation.seed)
    ws.cell(12, 1, "Máx. diferencia relativa modelo vs fórmula").font = bold
    ws.column_dimensions["A"].width = 44

    def grid(title, arr, fmt):
        g = wb.create_sheet(title)
        g.append(["sim"] + years)
        for s in range(n):
            g.append([s] + [round(float(x), 6) for x in arr[s]])
        for row in g.iter_rows(min_row=2, min_col=2):
            for c in row:
                c.number_format = fmt
        return g

    gr = wb.create_sheet("residentes")
    gr.append(["año"] + years)
    gr.append(["residentes"] + [float(x) for x in R])
    grid("turistas", V, "#,##0")
    grid("factor_consumo", f, "0.0000")
    grid("modelo_t", tot, "#,##0")
    gv = wb.create_sheet("verificacion")
    gv.append(["sim"] + years)
    L = openpyxl.utils.get_column_letter
    for s in range(n):
        r = s + 2
        row = [s]
        for j in range(len(years)):
            c = L(j + 2)
            row.append(f"=parametros!$B$1*(parametros!$B$4*residentes!{c}$2/parametros!$B$2"
                       f"+parametros!$B$5*turistas!{c}{r}/parametros!$B$3)/parametros!$B$6*factor_consumo!{c}{r}")
        gv.append(row)
    gd = wb.create_sheet("diferencia")
    gd.append(["sim"] + years)
    for s in range(n):
        r = s + 2
        gd.append([s] + [f"=verificacion!{L(j + 2)}{r}/modelo_t!{L(j + 2)}{r}-1" for j in range(len(years))])
    last = L(len(years) + 1)
    ws.cell(12, 2, f"=MAX(MAX(diferencia!B2:{last}{n + 1}),-MIN(diferencia!B2:{last}{n + 1}))").number_format = "0.000000%"
    OUTPUTS.mkdir(exist_ok=True)
    path = path or OUTPUTS / f"simulaciones_{sc.name}.xlsx"
    wb.save(path)
    check = tot / (dr["base_t"] * (dr["r_comp"] * R[None, :] / dr["R0"] + dr["v_comp"] * V / dr["V0"]) / dr["E0"] * f)
    return path, float(np.max(np.abs(check - 1)))


if __name__ == "__main__":
    raise SystemExit(main())
