"""3 · Comparar alternativas: pocas cifras comparables, con su estado; el detalle después.

Cada alternativa se compara con su propia flota: la operativa actual con los buques y el calendario de hoy; el resto con
buques nuevos que el modelo dimensiona para la carga del año (P50) y el intervalo máximo entre escalas del cliente
(`gestion.default_fleet`). Los escenarios guardados usan su flota si la tienen."""
import lib
import gestion
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

advanced = st.session_state.get("modo") == "Avanzado"
lib.header("Comparar alternativas", "Las mismas cifras para cada alternativa o escenario guardado")
gestion.banner()
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
c = st.columns([2, 1, 2])
what = c[0].radio("Comparar", ["Alternativas predefinidas", "Escenarios guardados"], horizontal=True, key="cmp:what")
year = int(lib.sticky(c[1].selectbox, "Año", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
sc_d = c[2].selectbox("Crecimiento turístico (alternativas predefinidas)", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x),
                      key="cmp:sc")

items = []
if what == "Alternativas predefinidas":
    for a in tb.menu_ids:
        sol_a = {"preset": a, "cfg": tb.preset(a), "family": tb.preset_family(a), "tests": {}, "sc": sc_d, "name": a}
        items.append((tb.preset_label(a), sol_a, "auto"))
else:
    for s in gestion.list_scenarios():
        sol = s.get("solucion") or {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": "1", "tests": {}, "sc": s.get("sc", "base"), "name": s["nombre"]}
        f = s.get("flota")
        if f:
            f = dict(f, key=tuple(tuple(x) for x in f["key"]))
        items.append((s["nombre"], sol, f or "auto"))

rows, details = [], {}
items_cfg = {name: sol["cfg"] for name, sol, _ in items}
with st.spinner("Simulando cada alternativa…"):
    for name, sol, f in items:
        if f == "auto":
            f = gestion.default_fleet(sol, year)[0]
        k = gestion.key_results(sol, f, year)
        details[name] = k
        cov = k["coverage"]
        complete = not k["lines_missing"] and k["plan"].status != "inviable"
        pct = lambda x: f"{x:.0%}".replace(".", ",") if complete and x == x else "—"     # solo con cobertura completa
        rows.append({"Alternativa": name, "Estado": lib.STATUS_LABEL[k["plan"].status],
                     "Cobertura de la simulación": "completa" if complete else
                     (f"parcial: {cov:.0%} de la carga simulada".replace(".", ",") if cov == cov and cov > 0 else "sin simular" + (" (faltan datos de diseño)" if advanced else "")),
                     f"Carga {year} (t)": k["demand_p50"], "Buques": sum(k["fleet"].values()) if complete and k["fleet"] else np.nan,
                     "Días hasta el patio": k["e2e_mean"] if complete else np.nan,
                     **{f"Días · {lib.ISLAND_LABEL[i]}": (k["e2e_by_island"].get(i, np.nan) if complete else np.nan)
                        for i in ("santa_cruz", "san_cristobal", "isabela", "floreana")}, "Carga en plazo": pct(k["comp"]),
                     "Intervalos > autonomía": pct(k["pgap"]),
                     "Inversión (M USD)": k["costs"]["capex"] / 1e6, f"Operación {year} (M USD)": k["costs"]["opex"] / 1e6,
                     "Operación por t (USD/t)": k["costs"].get("opex_per_t", np.nan),
                     "Costes con dato": f'{k["costs"]["n_ok"]} de {k["costs"]["n"]} líneas', "TIR / DSCR": "pendiente (B5)",
                     "Emisiones": "pendiente (B6)"})
df = pd.DataFrame(rows)
if not advanced:      # de cara al cliente: sin datos que faltan ni bloques en preparación (Javi 14/12/2026)
    df = df.drop(columns=[f"Carga {year} (t)", "Estado", "Cobertura de la simulación", "Costes con dato", "TIR / DSCR", "Emisiones"])
# mejor valor de cada cifra en verde y peor en rojo (Javi 14/12/2026): menos días, menos buques, menos coste;
# más carga en plazo
BEST = {"Buques": "min", "Días hasta el patio": "min", **{f"Días · {lib.ISLAND_LABEL[i]}": "min" for i in lib.ISLAND_LABEL}, "Carga en plazo": "max", "Intervalos > autonomía": "min",
        "Inversión (M USD)": "min", f"Operación {year} (M USD)": "min", "Operación por t (USD/t)": "min"}
if not advanced:
    st.markdown(f'<div class="gls-note">Carga {year} (escenario central): <b>{lib.fmt(rows[0][f"Carga {year} (t)"])} t</b>, '
                "la misma en todas las alternativas.</div>", unsafe_allow_html=True)
lib.grid(lib.table(df, {f"Carga {year} (t)": 0, "Buques": 0, "Días hasta el patio": 1,
                        **{f"Días · {lib.ISLAND_LABEL[i]}": 1 for i in lib.ISLAND_LABEL}, "Inversión (M USD)": 0, f"Operación {year} (M USD)": 1,
                        "Operación por t (USD/t)": 0}),
         extremes=BEST)
if advanced:
    st.markdown('<div class="gls-note"><b>No es un ranking.</b> Para decidir faltan los resultados financieros (B5: valor actual, tarifa, TIR) y '
                "emisiones (B6). Flota: la alternativa 1 con los buques y el calendario de hoy (registro); el resto, buques nuevos "
                "dimensionados por el modelo para la carga P50 del año y el intervalo máximo entre escalas del requisito "
                "(criterio «servicio», buque a medida si no hay candidato en el catálogo); los escenarios guardados, con su flota. "
                "Las cifras de una alternativa con cobertura parcial quedan en blanco para no compararlas con las completas. "
                "Inversión = CapEx inicial con contingencias y recargo insular, sin reposiciones; operación = OpEx del año en la lente de "
                "sistema (sin transferencias), con el tramo marítimo como coste del armador más su margen; dragado excluido hasta la "
                "batimetría del Bloque 2. Detalle por partida en «B4 · Costes». En verde, el mejor valor de cada columna; en rojo, el peor.</div>", unsafe_allow_html=True)
else:
    st.markdown('<div class="gls-note">Valores medios del año con la demanda central. La operativa actual se calcula con los buques '
                "y el calendario de hoy; el resto de alternativas, con la flota que el modelo dimensiona para la carga de ese año y la "
                "frecuencia mínima de escalas. Inversión: obras y equipos de la alternativa con contingencias; operación: coste anual "
                "de toda la cadena (Guayaquil, transporte marítimo y Galápagos). En verde, el mejor valor de cada columna; en rojo, el peor. "
                "La evaluación financiera y ambiental se presentará en la siguiente fase.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- inversión y coste de operación por tramo (Javi 16/12/2026)

PLACE_COLOR = {"Guayaquil": lib.BLUE, "Transporte marítimo": lib.LIGHT, "Galápagos": lib.TEAL, "Contingencias": "#B8AE9C", "Margen": "#B8AE9C"}
names = list(details)
for key, title, unit in (("capex_by", "Inversión por tramo", "M USD"),
                         ("opex_by", f"Coste de operación {year} por tramo", "M USD/año")):
    with st.container():
        lib.label(title)
        fig = go.Figure()
        parts = list(dict.fromkeys(p for n in names for p in details[n]["costs"].get(key, {})))
        for part in parts:
            vals = [details[n]["costs"].get(key, {}).get(part, np.nan) / 1e6 for n in names]
            fig.add_bar(y=names, x=vals, name=part, orientation="h", marker_color=PLACE_COLOR.get(part, lib.GREY),
                        hovertemplate="%{y}<br>" + part + ": %{x:,.1f} " + unit + "<extra></extra>")
        lib.style_fig(fig, height=110 + 34 * len(names))
        fig.update_layout(barmode="stack", margin=dict(t=40, b=36, l=8, r=24),
                          legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom", traceorder="normal"))
        fig.update_yaxes(autorange="reversed", automargin=True, tickformat="")
        fig.update_xaxes(title_text=unit, tickformat=",.0f")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

lib.label("Detalle por isla")
pick = st.selectbox("Alternativa", list(details), key="cmp:pick")
k = details[pick]
st.markdown(lib.cards([lib.card(lib.ISLAND_LABEL[i], lib.fmt(v, 1), "días hasta el patio", [], lib.ISLAND_COLOR[i])
                       for i, v in k["e2e_by_island"].items()], 4), unsafe_allow_html=True)
fl_txt = " · ".join(f"{gestion.line_label(r_, items_cfg[pick])}: {lib.fmt(v_)} buque(s)" for r_, v_ in k["fleet"].items())
if fl_txt:
    st.markdown(f'<div class="gls-note">Flota: {fl_txt}.</div>', unsafe_allow_html=True)
lib.label("Cómo leer esta alternativa")
gestion.show_diagnostics(gestion.diagnostics(k))
