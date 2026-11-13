"""Cálculo paso a paso de las σ del Monte Carlo (consumo por habitante y turistas) con fórmulas de Excel.

Uso: python -m gls.sigma_audit [data/raw/Demand_Forecast.xlsx] → outputs/calculo_sigma.xlsx

σ = desviación típica de los residuos de una tendencia lineal ajustada al logaritmo de la serie,
sin los años COVID, dividiendo entre n − 2 (equivale a ERROR.TIPICO.XY / STEYX).
"""
from __future__ import annotations

import sys

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from gls.config.paths import PROJECT_ROOT
from gls.config.sources.sptmf_workbook import read

BLUE, BAND = "0070C0", "DDEBF7"
H = Font(name="Arial", size=10, bold=True, color="FFFFFF")
B = Font(name="Arial", size=10, bold=True)
N = Font(name="Arial", size=10)
I = Font(name="Arial", size=10, color=BLUE)
U = Font(name="Arial", size=9, italic=True, color="808080")
FH = PatternFill("solid", fgColor=BLUE)
FR = PatternFill("solid", fgColor=BAND)


def _sheet(wb, title, intro, cols, rows, excl, value_col_formula, value_label):
    ws = wb.create_sheet(title)
    ws["A1"], ws["A1"].font = title, Font(name="Arial", size=14, bold=True, color="002060")
    for i, t in enumerate(intro):
        ws.cell(2 + i, 1, t).font = U
    hr = 3 + len(intro) + 1
    head = cols + [value_label, "Incluido (1/0)", "x = año", "y = LN(valor)", "Tendencia = a + b·x",
                   "Residuo = y − tendencia", "Residuo²"]
    for j, t in enumerate(head, start=1):
        c = ws.cell(hr, j, t)
        c.font, c.fill, c.alignment = H, FH, Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[hr].height = 30
    k = len(cols)
    V, F, X, Y_, T, R, R2 = (openpyxl.utils.get_column_letter(k + i) for i in range(1, 8))
    first = hr + 1
    last = hr + len(rows)
    sr = last + 2                                                    # bloque de resultados
    for i, vals in enumerate(rows):
        r = first + i
        for j, v in enumerate(vals, start=1):
            c = ws.cell(r, j, v)
            c.font = I if j > 1 else N
            c.number_format = "#,##0" if j > 1 else "0"
        ws.cell(r, k + 1, value_col_formula(r)).number_format = "0.0000"
        c = ws.cell(r, k + 2, 0 if vals[0] in excl else 1)
        c.font, c.fill = I, FR
        ws.cell(r, k + 3, f'=IF({F}{r}=1,A{r},"")')
        ws.cell(r, k + 4, f'=IF({F}{r}=1,LN({V}{r}),"")').number_format = "0.00000"
        ws.cell(r, k + 5, f'=IF({F}{r}=1,$C${sr + 2}+$C${sr + 1}*{X}{r},"")').number_format = "0.00000"
        ws.cell(r, k + 6, f'=IF({F}{r}=1,{Y_}{r}-{T}{r},"")').number_format = "0.00000"
        ws.cell(r, k + 7, f'=IF({F}{r}=1,{R}{r}^2,"")').number_format = "0.000000"
    yr, xr = f"{Y_}{first}:{Y_}{last}", f"{X}{first}:{X}{last}"
    steps = [
        ("Paso 1. Años incluidos (n)", f"=SUM({F}{first}:{F}{last})", "0", "CONTAR los años marcados con 1"),
        ("Paso 2. Pendiente b de la tendencia de LN(valor)", f"=SLOPE({yr},{xr})", "0.000000", "PENDIENTE(y; x)"),
        ("Paso 3. Intersección a", f"=INTERCEPT({yr},{xr})", "0.0000", "INTERSECCION.EJE(y; x)"),
        ("   Crecimiento tendencial anual", f"=EXP(C{sr + 1})-1", "0.00%", "e^b − 1"),
        ("Paso 4. Suma de residuos al cuadrado", f"=SUM({R2}{first}:{R2}{last})", "0.000000", "SUMA de la columna Residuo²"),
        ("Paso 5. σ = RAIZ(suma / (n − 2))", f"=SQRT(C{sr + 4}/(C{sr}-2))", "0.0000", "n − 2 porque se estiman a y b"),
        ("Comprobación: ERROR.TIPICO.XY", f"=STEYX({yr},{xr})", "0.0000", "Debe coincidir con el paso 5"),
    ]
    for i, (lab, f, fmt, note) in enumerate(steps):
        ws.cell(sr + i, 1, lab).font = B
        c = ws.cell(sr + i, 3, f)
        c.number_format, c.font = fmt, B if "σ" in lab else N
        ws.cell(sr + i, 4, note).font = U
    ws.cell(sr + 5, 3).fill = PatternFill("solid", fgColor="FFF2CC")
    ws.column_dimensions["A"].width = 48
    for j in range(2, k + 8):
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = 15
    ws.freeze_panes = ws.cell(hr + 1, 2)
    return ws


def build(df_path, out=None):
    d = read(df_path)
    tr = d.monthly[d.monthly["year"] <= 2025].groupby("year")["t"].sum()
    years = list(range(2012, 2026))
    wb = openpyxl.Workbook()
    p = wb.active
    p.title = "Supuestos"
    p["A1"], p["A1"].font = "Supuestos", Font(name="Arial", size=14, bold=True, color="002060")
    for r, (a, v) in enumerate((("Noches de estancia", 8), ("Consumo relativo de los turistas", 1.1)), start=3):
        p.cell(r, 1, a).font = B
        c = p.cell(r, 2, v)
        c.font = I
    p["A6"] = "Método: σ = desviación típica de los residuos de la tendencia lineal de LN(serie), sin años COVID, entre n − 2."
    p["A6"].font = U
    p.column_dimensions["A"].width = 40
    rows_c = [[y, round(float(tr[y]), 1), float(d.population[y]), float(d.tourists[y])] for y in years]
    _sheet(wb, "σ consumo", [
        "Serie: consumo por habitante = carga SPTMF / población estática (residentes + turistas × 8 × 1,1 / 365).",
        "Excluidos 2020 y 2021 (COVID). Celdas azules = datos; cambia la columna 'Incluido' para probar otras muestras."],
        ["Año", "Carga SPTMF (t)", "Residentes", "Turistas"], rows_c, (2020, 2021),
        lambda r: f"=B{r}/(C{r}+D{r}*Supuestos!$B$3*Supuestos!$B$4/365)", "Consumo por hab. (t)")
    rows_t = [[y, float(d.tourists[y])] for y in years]
    _sheet(wb, "σ turistas", [
        "Serie: llegadas de turistas (DPNG).",
        "Excluidos 2020, 2021 y 2022 (COVID y recuperación)."],
        ["Año", "Turistas (dato)"], rows_t, (2020, 2021, 2022), lambda r: f"=B{r}", "Turistas")
    e = wb.create_sheet("Errores habituales")
    e["A1"], e["A1"].font = "Por qué el cálculo puede no cuadrar (σ consumo por habitante)", Font(name="Arial", size=14, bold=True, color="002060")
    rows = [("Correcto: residuos de la tendencia de LN, entre n − 2", 0.0842),
            ("DESVEST de los residuos (divide entre n − 1)", 0.0803),
            ("DESVEST del LN sin quitar la tendencia", 0.0877),
            ("DESVEST de los valores / media (sin LN ni tendencia)", 0.0896),
            ("DESVEST de los crecimientos anuales", 0.0754),
            ("Incluyendo 2020 y 2021", 0.1173),
            ("Sin el factor 1,1 en la población estática", 0.0840),
            ("Tendencia en valores (sin LN), σ / media", 0.0852)]
    e.cell(3, 1, "Cálculo").font, e.cell(3, 2, "σ").font = H, H
    e.cell(3, 1).fill = e.cell(3, 2).fill = FH
    for i, (a, v) in enumerate(rows, start=4):
        e.cell(i, 1, a).font = B if i == 4 else N
        e.cell(i, 2, v).number_format = "0.0000"
    e.column_dimensions["A"].width = 60
    out = out or PROJECT_ROOT / "outputs" / "calculo_sigma.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print("Escrito:", build(argv[0] if argv else PROJECT_ROOT / "data" / "raw" / "Demand_Forecast.xlsx"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
