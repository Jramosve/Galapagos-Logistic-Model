"""Auditoría de la regresión consumo por habitante – PIB.

Genera un Excel con los datos y las regresiones calculadas con fórmulas nativas
(PENDIENTE, INTERSECCION.EJE, COEFICIENTE.R2) y gráficos con línea de tendencia,
para contrastarlo con la hoja de ALG. Lee solo data/raw (no versionado) y escribe
en outputs/ (no versionado).

Uso: python -m gls.demand.intensity_regression data/raw/Demand_Forecast.xlsx data/raw/<oxford>.csv [data/raw/<pib_hoja>.csv]
Con el tercer argumento genera también outputs/hoja_alg_consumo_pib.xlsx (réplica de la hoja de ALG).
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.chart.trendline import Trendline
from openpyxl.styles import Font, PatternFill

from gls.config.paths import PROJECT_ROOT
from gls.config.sources.oxford_economics import read_growth
from gls.config.sources.sptmf_workbook import read as read_sptmf

EXCLUDED = (2018, 2023, 2024)  # selección de ALG (Javi, 12/11/2026)


def sheet_gdp(path) -> dict[int, float]:
    """PIB de la hoja de ALG: fila 'GDP' (con huecos) completada con la fila de la tabla de PIB que la alimenta."""
    ws = openpyxl.load_workbook(path, data_only=True)["Sheet1"]
    years = {c: ws.cell(5, c).value for c in range(1, ws.max_column + 1) if isinstance(ws.cell(5, c).value, int)}
    r16 = next(r for r in range(1, 40) if str(ws.cell(r, 4).value).strip() == "GDP")
    first = min(c for c, y in years.items() if isinstance(ws.cell(r16, c).value, (int, float)))
    src = next(r for r in range(r16 + 1, ws.max_row + 1) if ws.cell(r, first).value == ws.cell(r16, first).value)
    return {y: ws.cell(src, c).value for c, y in years.items() if isinstance(ws.cell(src, c).value, (int, float))}


def build(df_path, oe_path, out: Path) -> Path:
    d = read_sptmf(df_path)
    oe, meta = read_growth(oe_path)
    gs = sheet_gdp(df_path)
    tr = d.monthly[d.monthly["year"] <= 2025].groupby("year")["t"].sum()
    years = list(range(2012, 2026))

    wb = openpyxl.Workbook()
    hdr = Font(bold=True)
    inp = PatternFill("solid", fgColor="DDEBF7")
    # ---------------------------------------------------------------- supuestos
    sp = wb.active
    sp.title = "supuestos"
    sp.append(["Supuesto", "Valor", "Fuente"])
    sp.append(["Noches de estancia", 8, "ALG (Javi), 11/11/2026"])
    sp.append(["Factor de los turistas en la población estática", 1.0, "Hoja ALG 12/11/2026 (sin el 1,1)"])
    sp.append(["Años excluidos (selección ALG)", ", ".join(map(str, EXCLUDED)), "ALG (Javi), 11/11/2026"])
    for c in sp[1]:
        c.font = hdr
    # ---------------------------------------------------------------- datos
    ws = wb.create_sheet("datos")
    cols = ["Año", "Carga SPTMF (t)", "Residentes INEC", "Turistas DPNG", "Población estática", "Consumo por hab. (t)",
            "Crec. consumo por hab.", "PIB hoja ALG", "PIB Oxford/BCE", "Incluido (1/0)",
            "x sel: PIB hoja", "y sel: crec. consumo", "x sel: PIB Oxford", "1 + PIB Oxford"]
    ws.append(cols)
    for i, y in enumerate(years):
        r = i + 2
        ws.append([y, round(float(tr[y]), 2), float(d.population[y]), float(d.tourists[y]),
                   f"=C{r}+D{r}*supuestos!$B$2*supuestos!$B$3/365", f"=B{r}/E{r}",
                   "" if i == 0 else f"=F{r}/F{r - 1}-1", gs.get(y), round(float(oe[y]), 6),
                   0 if (y in EXCLUDED or i == 0) else 1,
                   f'=IF(J{r}=1,H{r},"")', f'=IF(J{r}=1,G{r},"")', f'=IF(J{r}=1,I{r},"")', f"=1+I{r}"])
        ws.cell(r, 10).fill = inp
    last = len(years) + 1
    for c in ws[1]:
        c.font = hdr
    for col, fmt in (("B", "#,##0"), ("C", "#,##0"), ("D", "#,##0"), ("E", "#,##0"), ("F", "0.000"), ("G", "0.0%"),
                     ("H", "0.0%"), ("I", "0.0%"), ("K", "0.0%"), ("L", "0.0%"), ("M", "0.0%")):
        for r in range(2, last + 1):
            ws[f"{col}{r}"].number_format = fmt
    for i, w in enumerate((6, 14, 14, 13, 16, 18, 20, 12, 14, 13, 14, 18, 16, 14), start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    # ---------------------------------------------------------------- regresiones
    rg = wb.create_sheet("regresiones")
    rg.append(["Regresión", "Y", "X", "Pendiente", "Constante", "R²", "n", "Comentario"])
    K, L, M = f"datos!K3:K{last}", f"datos!L3:L{last}", f"datos!M3:M{last}"
    G, I = f"datos!G3:G{last}", f"datos!I3:I{last}"
    rows = [
        ("1. Tu gráfico", "PIB hoja", "Crec. consumo", K, L, "Contraste con ejes invertidos (versión anterior de la hoja)"),
        ("2. Especificación ALG (x = PIB hoja, y = consumo)", "Crec. consumo", "PIB hoja", L, K, "Con la hoja actualizada (2016 = 2,13 %, 2021 = 9,8 %) da 1,8971 / −0,0541 / R² 0,9148; con el PIB del archivo en data/raw puede diferir"),
        ("3. Para proyectar, PIB oficial (modelo)", "Crec. consumo", "PIB Oxford/BCE", L, M, "Igual que la 2 con el PIB oficial (difiere en 2013, 2017 y 2021)"),
        ("4. Todos los años, PIB oficial", "Crec. consumo", "PIB Oxford/BCE", G, I, "Sin excluir años (contraste)"),
    ]
    for i, (name, yl, xl, ys, xs, note) in enumerate(rows):
        r = i + 2
        rg.append([name, yl, xl, f"=SLOPE({ys},{xs})", f"=INTERCEPT({ys},{xs})", f"=RSQ({ys},{xs})", f"=COUNT({ys})", note])
    r = len(rows) + 3
    rg.cell(r, 1, "Anclaje de la constante (modelo)").font = hdr
    rg.cell(r + 1, 1, "TCAC consumo por hab. 2012–2025")
    rg.cell(r + 1, 4, f"=(datos!F{last}/datos!F2)^(1/13)-1")
    rg.cell(r + 2, 1, "TCAC PIB Oxford/BCE 2012–2025")
    rg.cell(r + 2, 4, f"=PRODUCT(datos!N3:N{last})^(1/13)-1")
    rg.cell(r + 3, 1, "Constante anclada = TCAC consumo − pendiente (3) × TCAC PIB")
    rg.cell(r + 3, 4, f"=D{r + 1}-D4*D{r + 2}")
    rg.cell(r + 4, 1, "Modelo: crec. consumo = constante anclada + pendiente (3) × PIB Oxford/BCE (+ ruido en el Monte Carlo)")
    for rr in range(2, r + 4):
        for cc in (4, 5, 6):
            rg.cell(rr, cc).number_format = "0.0000"
    for c in rg[1]:
        c.font = hdr
    for i, w in enumerate((44, 14, 16, 11, 11, 8, 5, 80), start=1):
        rg.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    anchor = r + 3
    # ---------------------------------------------------------------- proyección
    pj = wb.create_sheet("proyeccion")
    pj.append(["Año", "PIB Oxford/BCE", "Factor consumo (reg. 2, hoja)", "Factor consumo (reg. 3 sin anclar)",
               "Factor consumo (modelo: reg. 3 anclada)"])
    ext = max(oe.index)
    for i, y in enumerate(range(2025, 2062)):
        r = i + 2
        g = None if i == 0 else round(float(oe[y] if y in oe.index else oe[ext]), 6)
        if i == 0:
            pj.append([y, g, 1, 1, 1])
        else:
            pj.append([y, g, f"=C{r - 1}*(1+regresiones!$E$3+regresiones!$D$3*B{r})",
                       f"=D{r - 1}*(1+regresiones!$E$4+regresiones!$D$4*B{r})",
                       f"=E{r - 1}*(1+regresiones!$D${anchor}+regresiones!$D$4*B{r})"])
        for cc in (3, 4, 5):
            pj.cell(r, cc).number_format = "0.00"
        pj.cell(r, 2).number_format = "0.00%"
    pj.cell(40, 1, f"PIB {ext + 1}–2061: última tasa de Oxford Economics. Factor = consumo por habitante relativo a 2025.")
    for i, w in enumerate((6, 15, 26, 30, 34), start=1):
        pj.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    # ---------------------------------------------------------------- gráficos
    def scatter(title, xcol, ycol, xt, yt, anchor_cell):
        ch = ScatterChart()
        ch.title, ch.style = title, 13
        ch.x_axis.title, ch.y_axis.title = xt, yt
        s = Series(Reference(ws, min_col=ycol, min_row=3, max_row=last), Reference(ws, min_col=xcol, min_row=3, max_row=last),
                   title="Años incluidos")
        s.marker.symbol, s.graphicalProperties.line.noFill = "circle", True
        s.trendline = Trendline(trendlineType="linear", dispEq=True, dispRSqr=True)
        ch.series.append(s)
        ch.height, ch.width = 9, 15
        rg.add_chart(ch, anchor_cell)
    scatter("1. Como tu gráfico: PIB hoja frente a crec. consumo", 12, 11, "Crec. consumo por hab.", "PIB hoja", "A12")
    scatter("3. Modelo: crec. consumo frente a PIB Oxford/BCE", 13, 12, "PIB Oxford/BCE", "Crec. consumo por hab.", "E12")
    src = wb.create_sheet("fuentes")
    for line in ("Carga: SPTMF-MTOP, resumen mensual de la hoja Traffic Historic (Demand_Forecast.xlsx)",
                 "Residentes y turistas: hoja Sheet1 de Demand_Forecast.xlsx (INEC, DPNG)",
                 "PIB hoja: fila GDP de Sheet1 (completada con la tabla de PIB que la alimenta)",
                 f"PIB Oxford/BCE: {meta.get('Source', '')}, actualización {meta.get('Date of last update', '')}"):
        src.append([line])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__)
        return 2
    out = build(argv[0], argv[1], PROJECT_ROOT / "outputs" / "regresion_consumo_pib.xlsx")
    print(f"Escrito: {out}")
    if len(argv) > 2:
        print("Escrito:", build_alg_sheet(argv[0], argv[2], PROJECT_ROOT / "outputs" / "hoja_alg_consumo_pib.xlsx"))
    return 0



# --------------------------------------------------------------------------- hoja ALG
def build_alg_sheet(df_path, gdp_csv, out: Path, tourist_factor: float = 1.1, stay: float = 8,
                    excluded: tuple[int, ...] = EXCLUDED) -> Path:
    """Réplica de la hoja de ALG (Population Forecast → consumo por habitante → regresión con el PIB).

    Todo con fórmulas de Excel: el factor de los turistas (celda D10) y las marcas de
    años incluidos (fila 18) se pueden cambiar en el propio Excel.
    """
    import pandas as pd

    d = read_sptmf(df_path)
    gdp = pd.read_csv(gdp_csv).set_index("year")["gdp_growth"]
    tr = d.monthly[d.monthly["year"] <= 2025].groupby("year")["t"].sum()
    years = list(range(2012, 2026))
    C0 = 4                                                     # columna D = 2012
    col = lambda i: openpyxl.utils.get_column_letter(C0 + i)
    first, last = col(0), col(len(years) - 1)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Demand Forecast"
    bold, blue = Font(bold=True), Font(color="1F4E79")
    inp = PatternFill("solid", fgColor="DDEBF7")
    head = PatternFill("solid", fgColor="0070C0")
    ws.cell(5, 1, "Population Forecast"), ws.cell(5, 2, "Units"), ws.cell(5, 3, "Source")
    for i, y in enumerate(years):
        ws.cell(5, C0 + i, y)
    for c in ws[5]:
        c.fill, c.font = head, Font(bold=True, color="FFFFFF")
    labels = {7: ("Galápagos", "population", "INEC"), 8: ("Galapagos Tourism", "visitors", "DPNG"),
              9: ("Average days", "days", "ALG"), 10: ("Consumo relativo de los turistas", "factor", "ALG (+10 %)"),
              11: ("Static Population", "population", "= residentes + turistas × días × factor / 365"),
              13: ("Traffic", "tons", "SPTMF-MTOP"), 15: ("Consumption per capita", "tons/hab", ""),
              16: ("Incremento del consumo per capita", "%", ""), 17: ("Incremento del GDP", "%", "Hoja ALG"),
              18: ("Flag (1 = incluido)", "", f"Excluidos: {', '.join(map(str, excluded))}"),
              19: ("x: GDP (incluidos)", "%", ""), 20: ("y: consumo per capita (incluidos)", "%", "")}
    for r, (a, b, c) in labels.items():
        ws.cell(r, 1, a), ws.cell(r, 2, b), ws.cell(r, 3, c)
    ws.cell(9, C0, stay).fill = inp
    ws.cell(10, C0, tourist_factor).fill = inp
    for i, y in enumerate(years):
        c, L = C0 + i, col(i)
        ws.cell(7, c, float(d.population[y])).number_format = "#,##0"
        ws.cell(8, c, float(d.tourists[y])).number_format = "#,##0"
        ws.cell(11, c, f"={L}7+{L}8*${first}$9*${first}$10/365").number_format = "#,##0.0"
        ws.cell(13, c, round(float(tr[y]), 1)).number_format = "#,##0.0"
        ws.cell(15, c, f"={L}13/{L}11").number_format = "0.00"
        if i:
            P = col(i - 1)
            ws.cell(16, c, f"={L}15/{P}15-1").number_format = "0.0%"
            ws.cell(17, c, float(gdp[y])).number_format = "0.0%"
            f = ws.cell(18, c, 0 if y in excluded else 1)
            f.fill = inp
            ws.cell(19, c, f'=IF({L}18=1,{L}17,"")').number_format = "0.0%"
            ws.cell(20, c, f'=IF({L}18=1,{L}16,"")').number_format = "0.0%"
    for r in (13,):
        for i in range(len(years)):
            ws.cell(r, C0 + i).font = blue
    x, y = f"{col(1)}19:{last}19", f"{col(1)}20:{last}20"
    res = {23: ("Pendiente", f"=SLOPE({y},{x})", "0.0000"), 24: ("Constante", f"=INTERCEPT({y},{x})", "0.0000"),
           25: ("R²", f"=RSQ({y},{x})", "0.0000"), 26: ("n", f"=COUNT({y})", "0")}
    ws.cell(22, 1, "Regresión: crecimiento del consumo per capita (y) frente a crecimiento del GDP (x)").font = bold
    for r, (a, f, fmt) in res.items():
        ws.cell(r, 1, a).font = bold
        ws.cell(r, C0, f).number_format = fmt
    ws.cell(27, 1, "Con D10 = 1 se obtiene la versión sin el 1,1 (1,8971x − 0,0541; R² 0,9148).")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 38, 11, 34
    for i in range(len(years)):
        ws.column_dimensions[col(i)].width = 10
    ch = ScatterChart()
    ch.title, ch.style = "% PIB – % Consumo (con 1,1 en turistas)", 13
    ch.x_axis.title, ch.y_axis.title = "Crecimiento del GDP", "Crecimiento del consumo per capita"
    s = Series(Reference(ws, min_col=C0 + 1, max_col=C0 + len(years) - 1, min_row=20),
               Reference(ws, min_col=C0 + 1, max_col=C0 + len(years) - 1, min_row=19), title="Años incluidos")
    s.marker.symbol, s.graphicalProperties.line.noFill = "circle", True
    s.trendline = Trendline(trendlineType="linear", dispEq=True, dispRSqr=True)
    ch.series.append(s)
    ch.height, ch.width = 10, 16
    ws.add_chart(ch, "F22")
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


if __name__ == "__main__":
    raise SystemExit(main())
