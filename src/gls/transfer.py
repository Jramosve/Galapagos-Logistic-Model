"""Transfer sheet de resultados de demanda en formato ALG.

Uso: python -m gls.transfer [AAMMDD]   → outputs/Demand Forecast_Results_<AAMMDD>.xlsx

Pestañas:
- Cover: contenido, fuentes y metodología.
- Inputs: parámetros (con fuente) y sendas anuales: PIB, residentes, apertura de la
  incertidumbre y turistas de cada escenario (formulados).
- Montecarlo: una fila por simulación (escenarios en bloques consecutivos) con sus dos
  números aleatorios (z del consumo por habitante y z de los turistas) y el tráfico de cada
  año formulado: Tráfico = consumo base × EXP(σc·zc·w − (σc·w)²/2)
  × (residentes + turistas × EXP(σt·zt·w − (σt·w)²/2) × noches × factor / 365).
- Results: P10 / P50 / P90 por escenario y año con PERCENTILE.INC sobre la pestaña Montecarlo.

Los z se extraen de la ejecución del modelo, así que el Excel reproduce sus simulaciones;
el script comprueba la diferencia antes de guardar.
"""
from __future__ import annotations

import sys
from datetime import date

import numpy as np
import openpyxl
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from gls.config.paths import PROJECT_ROOT
from gls.config.scenario import load_scenario
from gls.orchestrator import annual_inbound_by_island, run_demand

SCENARIOS = [("high_case", "High case (orgánico)"), ("base", "Base (limitado)"), ("restringido", "Restringido")]
PCTS = [10, 50, 90]

# Estilo ALG (hoja Demand_Forecast de ALG)
NAVY, BLUE, LIGHT, BAND = "002060", "0070C0", "BDD7EE", "DDEBF7"
F_TITLE = Font(name="Arial", size=14, bold=True, color=NAVY)
F_HEAD = Font(name="Arial", size=10, bold=True, color="FFFFFF")
F_LABEL = Font(name="Arial", size=10, color="000000")
F_BOLD = Font(name="Arial", size=10, bold=True, color="000000")
F_UNIT = Font(name="Arial", size=9, italic=True, color="808080")
F_INPUT = Font(name="Arial", size=10, color="0070C0")      # dato (azul)
F_CALC = Font(name="Arial", size=10, color="000000")       # fórmula (negro)
FILL = {k: PatternFill("solid", fgColor=v) for k, v in (("navy", NAVY), ("blue", BLUE), ("light", LIGHT), ("band", BAND))}
THIN = Side(style="thin", color="BFBFBF")


def _bars(ws, last_col: int):
    for r, k in ((2, "navy"), (3, "blue"), (4, "light")):
        for c in range(1, last_col + 1):
            ws.cell(r, c).fill = FILL[k]
        ws.row_dimensions[r].height = 6 if r != 3 else 4


def _header(ws, row, first_col, labels, last_col):
    for c in range(1, last_col + 1):
        ws.cell(row, c).fill = FILL["blue"]
    for i, t in enumerate(labels):
        cell = ws.cell(row, first_col + i, t)
        cell.font = F_HEAD
        cell.alignment = Alignment(horizontal="center" if isinstance(t, int) else "left")


def build(tag: str | None = None):
    tag = tag or date.today().strftime("%y%m%d")
    runs = []
    for name, label in SCENARIOS:
        sc = load_scenario(name)
        d = run_demand(sc)
        runs.append((sc, label, d, sc.resolved_registry()))
    sc0, _, d0, reg = runs[0]
    years = list(d0.fields["t"].coords["year"])
    Y, n = len(years), sc0.simulation.n_sims
    base_y = years[0]

    # ------------------------------------------------------------- parámetros
    T0 = reg.get("dem.cargo.in.2025.total")
    R0, V0 = reg.get("dem.pop.res.total"), reg.get("dem.visitors.total.2025")
    stay = reg.get("dem.visitors.stay_nights")
    rel = reg.get("dem.int.rel.land")
    sc_c, sc_t = reg.get("dem.int.sigma_level"), reg.get("dem.vis.noise_sd")
    ramp = reg.get("dem.mc.noise_ramp_years")
    target, until = reg.get("dem.vis.target_growth"), int(reg.get("dem.vis.target_until"))
    rels = {p.id.rsplit(".", 1)[1]: p.base for p in reg.select("dem.int.rel.")}
    if len({rels[k] for k in ("land", "onboard", "friends")}) != 1 or rels.get("residents", 1) != 1:
        raise ValueError("La transfer sheet supone el mismo consumo relativo en los tres segmentos y 1 en residentes")
    gdp = {y: reg.get(f"dem.path.gdp_growth.{y}") for y in years[1:]}
    res = {y: reg.get(f"dem.path.residents.{y}") for y in years}

    def tourist_path(r, scen):
        pre = f"dem.vis.{scen}."
        v, out = V0, [V0]
        for y in years[1:]:
            g = (r.get(pre + "target_elast") * target if (pre + "target_elast" in r and y <= until)
                 else r.get(pre + "gdp_elast") * gdp[y])
            v *= 1 + g
            out.append(v)
        return np.array(out)

    # ------------------------------------------------------------- z por simulación y verificación
    w = np.minimum(1.0, (np.array(years) - base_y) / ramp)
    blocks = []
    for sc, label, d, r in runs:
        if sc.intensity_driver != "fixed" or sc.driver_mode != "total" or sc.policy_regime != "actual":
            raise ValueError(f"{sc.name}: la transfer sheet solo cubre consumo fijo, modo total y sin techo")
        vc = tourist_path(r, sc.tourism_scenario)
        f_c = np.asarray(d.draws["factor_consumo_por_habitante"], float)
        V = np.asarray(d.fields["visitors"].values, float)
        k = int(np.argmax(w >= 1.0)) if (w >= 1.0).any() else Y - 1
        zc = (np.log(f_c[:, k]) + (sc_c * w[k]) ** 2 / 2) / (sc_c * w[k])
        zt = (np.log(V[:, k] / vc[k]) + (sc_t * w[k]) ** 2 / 2) / (sc_t * w[k])
        cpc0 = T0 / (R0 + V0 * stay * rel / 365)
        R = np.array([res[y] for y in years])
        rebuilt = cpc0 * np.exp(sc_c * zc[:, None] * w - (sc_c * w) ** 2 / 2) * (
            R[None, :] + vc[None, :] * np.exp(sc_t * zt[:, None] * w - (sc_t * w) ** 2 / 2) * stay * rel / 365)
        model = annual_inbound_by_island(d).sum(axis=2)
        err = float(np.max(np.abs(rebuilt / model - 1)))
        if err > 1e-5:
            raise ValueError(f"{sc.name}: la fórmula no reproduce el modelo (error {err:.2e})")
        blocks.append(dict(sc=sc, label=label, zc=zc, zt=zt, vc=vc, err=err))

    wb = openpyxl.Workbook()
    # ============================================================= Cover
    cv = wb.active
    cv.title = "Cover"
    _bars(cv, 10)
    cv["B6"], cv["B6"].font = f"Demand Forecast — Results ({tag})", F_TITLE
    cv["B7"], cv["B7"].font = "APP Sistema Logístico de Abastecimiento de Galápagos — Bloque 1 (Prefactibilidad y CNI)", F_LABEL
    lines = [
        ("Contenido", ""),
        ("Inputs", "Parámetros y sendas anuales (PIB, residentes, turistas por escenario, apertura de la incertidumbre)"),
        ("Montecarlo", f"{n} simulaciones por escenario ({n * len(blocks)} en total), tráfico anual formulado"),
        ("Results", "P10 / P50 / P90 por escenario y año, calculados sobre la pestaña Montecarlo"),
        ("", ""),
        ("Método", "Tráfico = población estática × consumo por habitante constante (nivel 2025)"),
        ("", f"Población estática = residentes + turistas × {stay:g} noches × {rel:g} / 365"),
        ("", f"Incertidumbre de nivel: consumo σ {sc_c:.1%}, turistas σ {sc_t:.1%}; persistente por simulación y "
             f"creciente linealmente desde 0 en {base_y} hasta su valor completo en {base_y + int(ramp)}"),
        ("", "Turistas: Orgánico = 0,5 × objetivo nacional hasta 2029 y 1,83 × PIB después; Bajo = 0,80 × PIB; Limitado = 0,5 × PIB"),
        ("Fuentes", "SPTMF-MTOP (carga 2012–2025), INEC (población), DPNG (turistas), Oxford Economics (PIB, uso interno ALG)"),
        ("Convención", "Azul = dato de entrada; negro = fórmula"),
        ("Control", "Diferencia máxima Excel vs modelo Python: " + ", ".join(f"{b['label']} {b['err']:.1e}" for b in blocks)),
        ("Modelo", f"Repositorio Galapagos-Logistic-Model (gls), escenarios {', '.join(s for s, _ in SCENARIOS)}, semilla {sc0.simulation.seed}"),
    ]
    for i, (a, b) in enumerate(lines):
        cv.cell(9 + i, 2, a).font = F_BOLD
        cv.cell(9 + i, 3, b).font = F_LABEL
    cv.column_dimensions["A"].width, cv.column_dimensions["B"].width, cv.column_dimensions["C"].width = 2, 14, 120
    cv.sheet_view.showGridLines = False

    # ============================================================= Inputs
    ip = wb.create_sheet("Inputs")
    C0 = 6                                                    # columna F = primer año
    last = C0 + Y - 1
    _bars(ip, last)
    ip["B6"], ip["B6"].font = "Inputs", F_TITLE
    params = [  # (fila, etiqueta, valor, unidad, fuente)
        (9, "Carga de entrada 2025", T0, "t", "SPTMF-MTOP (dato oficial)"),
        (10, "Residentes 2025", R0, "persons", "INEC (proyección)"),
        (11, "Turistas 2025", V0, "visitors", "DPNG"),
        (12, "Noches de estancia", stay, "nights", "ALG (11/11/2026)"),
        (13, "Consumo relativo de los turistas", rel, "factor", "ALG (11/11/2026): +10 %"),
        (14, "Población estática 2025", "=E10+E11*E12*E13/365", "persons", "Fórmula"),
        (15, "Consumo por habitante (constante)", "=E9/E14", "t/hab", "Fórmula (calibración 2025)"),
        (16, "σ consumo por habitante", sc_c, "log", "Variabilidad histórica 2012–2025 sin COVID"),
        (17, "σ turistas", sc_t, "log", "Desviación histórica respecto a la tendencia"),
        (18, "Años de apertura de la incertidumbre", ramp, "years", "ALG (13/11/2026)"),
        (19, "Objetivo nacional de crecimiento de turistas", target, "%", "Objetivo nacional (citado por ALG)"),
        (20, "Último año del objetivo", until, "year", "Objetivo nacional"),
    ]
    _header(ip, 8, 2, ["Parámetro", "", "Valor", "Unidad", "Fuente"], 8)
    ip.cell(8, 4).value = None
    for r, lab, val, unit, src in params:
        ip.cell(r, 2, lab).font = F_LABEL
        c = ip.cell(r, 5, val)
        c.font = F_CALC if isinstance(val, str) else F_INPUT
        c.number_format = "0.0%" if unit == "%" else ("0.000" if unit in ("t/hab", "log", "factor") else "#,##0")
        ip.cell(r, 6, unit).font = F_UNIT
        ip.cell(r, 7, src).font = F_UNIT
    # elasticidades por escenario
    _header(ip, 22, 2, ["Escenario de turistas", "", "Elast. objetivo", "Elast. PIB", "Regla"], 8)
    erow = {}
    for i, b in enumerate(blocks):
        r = 23 + i
        rr = runs[i][3]
        scen = b["sc"].tourism_scenario
        et = rr.get(f"dem.vis.{scen}.target_elast") if f"dem.vis.{scen}.target_elast" in rr else None
        eg = rr.get(f"dem.vis.{scen}.gdp_elast")
        ip.cell(r, 2, b["label"]).font = F_BOLD
        c = ip.cell(r, 4, et)
        c.font, c.number_format = F_INPUT, "0.00"
        c = ip.cell(r, 5, eg)
        c.font, c.number_format = F_INPUT, "0.00"
        ip.cell(r, 6, ("objetivo × elast. hasta el último año del objetivo; después PIB × elast." if et is not None
                       else "PIB × elast. desde el primer año")).font = F_UNIT
        erow[b["label"]] = r
    # sendas anuales
    R_HDR = 28
    _header(ip, R_HDR, 2, ["Senda anual", "Unidad", "Fuente"], last)
    for j, y in enumerate(years):
        c = ip.cell(R_HDR, C0 + j, y)
        c.font, c.alignment = F_HEAD, Alignment(horizontal="center")
    R_GDP, R_RES, R_W = 29, 30, 31
    ip.cell(R_GDP, 2, "Crecimiento del PIB real (Ecuador)").font = F_LABEL
    ip.cell(R_GDP, 3, "%").font, ip.cell(R_GDP, 4, "Oxford Economics (15/09/2026)").font = F_UNIT, F_UNIT
    ip.cell(R_RES, 2, "Residentes").font = F_LABEL
    ip.cell(R_RES, 3, "persons").font, ip.cell(R_RES, 4, "INEC; extensión ALG").font = F_UNIT, F_UNIT
    ip.cell(R_W, 2, "Apertura de la incertidumbre (w)").font = F_LABEL
    ip.cell(R_W, 3, "0–1").font, ip.cell(R_W, 4, "MIN(1; (año − 2025) / años de apertura)").font = F_UNIT, F_UNIT
    for j, y in enumerate(years):
        col = C0 + j
        if j:
            c = ip.cell(R_GDP, col, round(float(gdp[y]), 6))
            c.font, c.number_format = F_INPUT, "0.00%"
        c = ip.cell(R_RES, col, round(float(res[y]), 1))
        c.font, c.number_format = F_INPUT, "#,##0"
        c = ip.cell(R_W, col, f"=MIN(1,({L(col)}${R_HDR}-${L(C0)}${R_HDR})/$E$18)")
        c.font, c.number_format = F_CALC, "0.000"
    trow, prow = {}, {}
    for i, b in enumerate(blocks):
        r = 33 + 3 * i
        lab, er = b["label"], erow[b["label"]]
        trow[lab], prow[lab] = r, r + 1
        ip.cell(r, 2, f"Turistas — {lab}").font = F_BOLD
        ip.cell(r, 3, "visitors").font, ip.cell(r, 4, "Fórmula").font = F_UNIT, F_UNIT
        ip.cell(r + 1, 2, f"Población estática — {lab} (sin incertidumbre)").font = F_LABEL
        ip.cell(r + 1, 3, "persons").font = F_UNIT
        ip.cell(r + 2, 2, f"Tráfico — {lab} (sin incertidumbre)").font = F_LABEL
        ip.cell(r + 2, 3, "t").font = F_UNIT
        for j, y in enumerate(years):
            col, cl = C0 + j, L(C0 + j)
            if j == 0:
                f = "=$E$11"
            else:
                g = (f"IF({cl}${R_HDR}<=$E$20,$D${er}*$E$19,$E${er}*{cl}${R_GDP})"
                     if blocks[i]["sc"].tourism_scenario and runs[i][3].select(f"dem.vis.{blocks[i]['sc'].tourism_scenario}.target_elast")
                     else f"$E${er}*{cl}${R_GDP}")
                f = f"={L(col - 1)}{r}*(1+{g})"
            c = ip.cell(r, col, f)
            c.font, c.number_format = F_CALC, "#,##0"
            c = ip.cell(r + 1, col, f"={cl}${R_RES}+{cl}{r}*$E$12*$E$13/365")
            c.font, c.number_format = F_CALC, "#,##0"
            c = ip.cell(r + 2, col, f"=$E$15*{cl}{r + 1}")
            c.font, c.number_format = F_CALC, "#,##0"
        for rr in (r, r + 1, r + 2):
            for col in range(2, last + 1):
                if i % 2 == 0:
                    ip.cell(rr, col).fill = FILL["band"]
    ip.column_dimensions["A"].width, ip.column_dimensions["B"].width = 2, 46
    ip.column_dimensions["C"].width, ip.column_dimensions["D"].width, ip.column_dimensions["E"].width = 10, 30, 12
    for j in range(Y):
        ip.column_dimensions[L(C0 + j)].width = 11
    ip.freeze_panes = ip.cell(R_HDR + 1, C0)
    ip.sheet_view.showGridLines = False

    # ============================================================= Montecarlo
    mc = wb.create_sheet("Montecarlo")
    M0 = 6                                                    # columna F = primer año
    mlast = M0 + Y - 1
    _bars(mc, mlast)
    mc["B6"], mc["B6"].font = f"Montecarlo — tráfico de entrada por simulación (t/año), {n} simulaciones por escenario", F_TITLE
    HDR = 8
    _header(mc, HDR, 2, ["Escenario", "Simulación", "z consumo", "z turistas"], mlast)
    for j, y in enumerate(years):
        c = mc.cell(HDR, M0 + j, y)
        c.font, c.alignment = F_HEAD, Alignment(horizontal="center")
    rng_rows = {}
    r = HDR + 1
    for b in blocks:
        lab, tr = b["label"], trow[b["label"]]
        start = r
        for s in range(n):
            mc.cell(r, 2, lab).font = F_LABEL
            mc.cell(r, 3, s + 1).font = F_LABEL
            c = mc.cell(r, 4, round(float(b["zc"][s]), 8))
            c.font, c.number_format = F_INPUT, "0.0000"
            c = mc.cell(r, 5, round(float(b["zt"][s]), 8))
            c.font, c.number_format = F_INPUT, "0.0000"
            for j in range(Y):
                cl = L(M0 + j)
                wc = f"Inputs!{cl}${R_W}"
                f = (f"=Inputs!$E$15*EXP(Inputs!$E$16*$D{r}*{wc}-(Inputs!$E$16*{wc})^2/2)"
                     f"*(Inputs!{cl}${R_RES}+Inputs!{cl}${tr}*EXP(Inputs!$E$17*$E{r}*{wc}-(Inputs!$E$17*{wc})^2/2)"
                     f"*Inputs!$E$12*Inputs!$E$13/365)")
                c = mc.cell(r, M0 + j, f)
                c.number_format = "#,##0"
            r += 1
        rng_rows[lab] = (start, r - 1)
    mc.column_dimensions["A"].width, mc.column_dimensions["B"].width = 2, 12
    for col in "CDE":
        mc.column_dimensions[col].width = 11
    for j in range(Y):
        mc.column_dimensions[L(M0 + j)].width = 10
    mc.freeze_panes = mc.cell(HDR + 1, M0)
    mc.sheet_view.showGridLines = False

    # ============================================================= Results
    rs = wb.create_sheet("Results")
    rlast = M0 + Y - 1
    _bars(rs, rlast)
    rs["B6"], rs["B6"].font = "Results — tráfico de entrada por escenario y probabilidad (t/año)", F_TITLE
    rs["B7"], rs["B7"].font = ("PERCENTILE.INC sobre la pestaña Montecarlo. P10 = caso de financiadores; P50 = caso base; "
                               "P90 = dimensionamiento de capacidad"), F_UNIT
    HR = 9
    _header(rs, HR, 2, ["Escenario", "Probabilidad", "Unidad", ""], rlast)
    for j, y in enumerate(years):
        c = rs.cell(HR, M0 + j, y)
        c.font, c.alignment = F_HEAD, Alignment(horizontal="center")
    row = HR + 1
    p50_rows = {}
    for i, b in enumerate(blocks):
        lab = b["label"]
        a, z = rng_rows[lab]
        for p in PCTS:
            rs.cell(row, 2, lab).font = F_BOLD if p == 50 else F_LABEL
            rs.cell(row, 3, f"P{p}").font = F_BOLD if p == 50 else F_LABEL
            rs.cell(row, 4, "t").font = F_UNIT
            for j in range(Y):
                cl = L(M0 + j)
                c = rs.cell(row, M0 + j, f"=_xlfn.PERCENTILE.INC(Montecarlo!{cl}${a}:{cl}${z},{p / 100})")
                c.number_format = "#,##0"
                c.font = F_BOLD if p == 50 else F_CALC
            if i % 2 == 0:
                for col in range(2, rlast + 1):
                    rs.cell(row, col).fill = FILL["band"]
            if p == 50:
                p50_rows[lab] = row
            row += 1
        for col in range(2, rlast + 1):
            rs.cell(row - 1, col).border = Border(bottom=THIN)
    # drivers
    row += 1
    _header(rs, row, 2, ["Drivers (sin incertidumbre)", "", "Unidad", ""], rlast)
    row += 1
    rs.cell(row, 2, "Residentes").font = F_LABEL
    rs.cell(row, 4, "persons").font = F_UNIT
    for j in range(Y):
        c = rs.cell(row, M0 + j, f"=Inputs!{L(C0 + j)}{R_RES}")
        c.number_format = "#,##0"
    for b in blocks:
        row += 1
        rs.cell(row, 2, f"Turistas — {b['label']}").font = F_LABEL
        rs.cell(row, 4, "visitors").font = F_UNIT
        for j in range(Y):
            c = rs.cell(row, M0 + j, f"=Inputs!{L(C0 + j)}{trow[b['label']]}")
            c.number_format = "#,##0"
    rs.column_dimensions["A"].width, rs.column_dimensions["B"].width = 2, 30
    rs.column_dimensions["C"].width, rs.column_dimensions["D"].width, rs.column_dimensions["E"].width = 13, 8, 2
    for j in range(Y):
        rs.column_dimensions[L(M0 + j)].width = 10
    rs.freeze_panes = rs.cell(HR + 1, M0)
    rs.sheet_view.showGridLines = False
    # gráficos
    ch = LineChart()
    ch.title, ch.height, ch.width = "Tráfico de entrada P50 por escenario (t/año)", 9, 22
    ch.y_axis.title, ch.y_axis.numFmt = "t/año", "#,##0"
    for lab, rr in p50_rows.items():
        ref = Reference(rs, min_col=M0, max_col=rlast, min_row=rr)
        ch.add_data(ref, from_rows=True, titles_from_data=False)
        ch.series[-1].tx = None
    from openpyxl.chart.series import SeriesLabel
    for s, lab in zip(ch.series, p50_rows):
        s.tx = SeriesLabel(v=f"{lab} P50")
    ch.set_categories(Reference(rs, min_col=M0, max_col=rlast, min_row=HR))
    rs.add_chart(ch, f"B{row + 3}")
    ch2 = LineChart()
    ch2.title, ch2.height, ch2.width = "Orgánico: P10 / P50 / P90 (t/año)", 9, 22
    ch2.y_axis.numFmt = "#,##0"
    for k, p in enumerate(PCTS):
        ch2.add_data(Reference(rs, min_col=M0, max_col=rlast, min_row=HR + 1 + k), from_rows=True, titles_from_data=False)
        ch2.series[-1].tx = SeriesLabel(v=f"Orgánico P{p}")
    ch2.set_categories(Reference(rs, min_col=M0, max_col=rlast, min_row=HR))
    rs.add_chart(ch2, f"P{row + 3}")

    wb.move_sheet("Results", offset=-2)                       # Cover, Results, Inputs, Montecarlo
    out = PROJECT_ROOT / "outputs" / f"Demand Forecast_Results_{tag}.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)
    return out, blocks


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out, blocks = build(argv[0] if argv else None)
    print(f"Escrito: {out}")
    for b in blocks:
        print(f"  {b['label']}: diferencia máx. fórmula vs modelo {b['err']:.1e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
