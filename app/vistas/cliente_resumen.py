"""1 · Resumen: las cinco preguntas del cliente para el escenario activo (carga, solución, flota, plazos y coste)."""
import cadena
import lib
import gestion
import numpy as np
import streamlit as st

lib.header("Resumen", "Cuánta carga, con qué solución, con qué flota y con qué plazos")
gestion.banner()
sol = lib.solution()
c = st.columns([1, 3])
year = int(lib.sticky(c[0].selectbox, "Año de análisis", "cli:year", options=lib.evaluation_years(), index=3))
flota = gestion.fleet_for(sol, year)
k = gestion.key_results(sol, flota, year)
plan = k["plan"]

fl = k["fleet"]
fleet_txt = " · ".join(f"{gestion.line_label(r, sol['cfg'])}: {lib.fmt(v)}" for r, v in fl.items()) or "—"
cards = [
    lib.card("¿Cuánta carga tendremos?", lib.fmt(k["demand_p50"]), f"t en {year}",
             [("TEU equivalentes (P50)", f"{lib.fmt(lib.teu_equivalent(k['demand_p50'], k['reg']))} TEU"),
              ("Hoy (2025)", lib.cargo_units(k['demand_2025'], k['reg'])),
              (f"Escenario alto (P90) {year}", lib.cargo_units(k['demand_p90'], k['reg'])),
              ("Escenario de turistas", lib.SCENARIO_LABEL.get(k["sc"], k["sc"]))]),
    lib.card("¿Qué solución analizamos?", lib.STATUS_LABEL[plan.status], "",
             [("Alternativa", sol.get("preset", "—") + (" (modificada)" if sol.get("changed") else "")),
              ("Estudios pendientes", str(len(plan.studies)))], lib.STATUS_COLOR[plan.status], flow=sol["name"]),
    lib.card("¿Qué flota necesitamos?", lib.fmt(sum(fl.values())) if fl else "—", "buques",
             [("Por línea", fleet_txt), ("Líneas sin simular", ", ".join(gestion.line_label(x, sol["cfg"]) for x in k["lines_missing"]) or "ninguna")]),
    lib.card("¿Qué plazos tendrá la carga?", lib.fmt(k["e2e_mean"], 1), "días hasta el patio",
             [("Carga dentro del plazo", f"{k['comp']:.0%}".replace(".", ",") if k["comp"] == k["comp"] else "—"),
              ("Islas cubiertas", f"{k['coverage']:.0%} de la carga".replace(".", ",") if k["coverage"] == k["coverage"] else "—")]),
]
advanced = st.session_state.get("modo") == "Avanzado"
cs = k["costs"]
U = lib.usd_real()        # CapEx y OpEx en USD reales; la gráfica de abajo añade el nominal (Javi 16/12/2026)
cost_rows = [(f"Operación {year}", f"{lib.fmt(cs['opex'] / 1e6, 1)} M USD/año"), ("Operación por tonelada", f"{lib.fmt(cs.get('opex_per_t'), 0)} USD/t"),
             ("Precios", U)]
if advanced:          # de cara al cliente no se enseñan los bloques en preparación (Javi 14/12/2026)
    cost_rows.append(("TIR y DSCR", "B5, pendiente"))
cards.append(lib.card("¿Cuánto cuesta?", lib.fmt(cs["capex"] / 1e6, 0), "M USD reales de inversión", cost_rows))
st.markdown(lib.cards(cards, len(cards)), unsafe_allow_html=True)

# ---------------------------------------------------------------- coste de operación en USD corrientes con IPC (Javi 16/12/2026)
cp = k["cost_path"]
y_end = int(k["reg"].get("fin.horizon.start_year") + k["reg"].get("fin.horizon.years") - 1)
cp = cp[(cp["Año"] >= int(k["reg"].get("fin.horizon.start_year"))) & (cp["Año"] <= y_end)]
if len(cp) and cp["OpEx nominal (USD)"].notna().any():
    import plotly.graph_objects as go

    y0_, y1_ = int(cp["Año"].iloc[0]), int(cp["Año"].iloc[-1])
    lib.label(f"Coste de operación {y0_}–{y1_} · USD nominales (con IPC) y reales")
    g1, g2 = st.columns([3, 2], vertical_alignment="center")
    nom, con = cp["OpEx nominal (USD)"] / 1e6, cp["OpEx real (USD)"] / 1e6
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=cp["Año"], y=con, name=f"USD reales de {int(k['reg'].get('fin.cpi.base_year'))}", mode="lines",
                             line=dict(color=lib.GREY, width=2, dash="dot"),
                             hovertemplate="%{x}: %{y:,.1f} M USD reales<extra></extra>"))
    fig.add_trace(go.Scatter(x=cp["Año"], y=nom, name="USD nominales", mode="lines", line=dict(color=lib.BLUE, width=3),
                             hovertemplate="%{x}: %{y:,.1f} M USD nominales<extra></extra>"))
    lib.style_fig(fig, height=340)
    fig.update_layout(showlegend=False, margin=dict(t=34, b=36, l=64, r=130))
    fig.update_yaxes(title_text="M USD al año (nominal y real)", tickformat=",.0f", rangemode="tozero")
    lib.end_label(fig, y1_, float(nom.iloc[-1]), "Nominal", lib.BLUE)
    lib.end_label(fig, y1_, float(con.iloc[-1]), "Real", lib.GREY)
    g1.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    rate = float(k["reg"].get("fin.cpi.rate"))
    mult = float(nom.iloc[-1] / nom.iloc[0]) if nom.iloc[0] else float("nan")
    rows = "".join(f'<div class="row"><span>{a}</span><span>{b}</span></div>' for a, b in [
        (f"Operación {y0_}", f"{lib.fmt(nom.iloc[0], 1)} M USD nominales"), (f"Operación {y1_}", f"{lib.fmt(nom.iloc[-1], 1)} M USD nominales"),
        (f"Crecimiento {y0_}–{y1_}", f"× {lib.fmt(mult, 2)}"), ("IPC anual", f"{lib.fmt(rate * 100, 1)} %"),
        (f"Suma {y0_}–{y1_}", f"{lib.fmt(nom.sum(), 0)} M USD nominales")])
    g2.markdown(lib.CARD_CSS + f'<div class="gls-card">{rows}</div>', unsafe_allow_html=True)
    g2.markdown(f'<div class="gls-note">El coste de operación crece con la carga y con los precios. La línea punteada es el coste '
                f"real, en USD de {int(k['reg'].get('fin.cpi.base_year'))}; la continua es el nominal, con un IPC "
                f"del {lib.fmt(rate * 100, 1)} % anual, el mismo con el que se actualizarán las tarifas.</div>", unsafe_allow_html=True)

c1, c2 = st.columns([3, 2], vertical_alignment="center")
with c1:
    lib.label("La red de esta solución")
    fig, _ = lib.satellite_map(plan, "ruta", height=470, feeder_stops=lib.feeder_tour(plan, k["reg"]))
    st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
with c2:
    lib.label(f"Días hasta el patio por isla · {year}")
    rows = "".join(f'<div class="row"><span>{lib.ISLAND_LABEL[i]}</span><span>{lib.fmt(v, 1)} d</span></div>'
                   for i, v in k["e2e_by_island"].items())
    st.markdown(lib.CARD_CSS + f'<div class="gls-card">{rows}</div>', unsafe_allow_html=True)
    lib.label("Cómo leer estos resultados")
    gestion.show_diagnostics(gestion.diagnostics(k))

# ---------------------------------------------------------------- cadena logística de un viaje tipo (Javi 14/12/2026)
lib.label(f"La cadena logística de esta solución · un viaje tipo en {year}")
sv = gestion.service(sol, flota, year)
panels = cadena.build(sv["plan"], sv["lines"], sv["reg"], sv["dem_y"], cadena.heavy_share(sv["cat_share"]), sol["cfg"], gestion.line_label)
if panels:
    st.plotly_chart(cadena.figure(panels), width="stretch", config={"displayModeBar": False})
    st.markdown('<div class="gls-note">Un viaje tipo con la carga media por viaje del año: la carga se recibe en PuertoGal durante el '
                "intervalo entre salidas (en la terminal nueva, cada tipo de carga en sus días: pesada, media y refrigerada justo antes del zarpe), el buque "
                "carga y sale, descarga en cada escala y la carga sigue por gabarra, feeder o camión hasta el centro de desconsolidación "
                "(rombo verde). Los días hasta el patio de las tarjetas son la media de la simulación del año, con la espera de cada "
                "envío hasta el zarpe y las colas.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- recepción por tipo de carga en PuertoGal (Javi 16/12/2026)
rt = lib.reception_table(k["ops"].get("reception"), lambda r: gestion.line_label(r, sol["cfg"]), drop_empty=not advanced)
if not rt.empty:
    if rt["Línea"].nunique() == 1:
        rt = rt.drop(columns="Línea")
    lib.label("Recepción de la carga en PuertoGal por tipo")
    lib.grid(lib.table(rt, {"Espera media en patio (d)": 1, "t por escala": 0, "t en patio en la punta": 0}))
    st.markdown('<div class="gls-note">La carga de cada escala se recibe por tipos: la pesada primero, porque va al fondo del buque, '
                "después la media y general y la refrigerada justo antes del zarpe. Espera media en patio: desde que entra la carga "
                "hasta que zarpa el buque. Punta: toneladas en el patio justo antes del zarpe; si el buque sale con más frecuencia que "
                "la ventana de recepción, se suma lo que ya ha entrado para la escala siguiente.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- consolidación en PuertoGal (Javi 16/12/2026)
ct = lib.consolidation_table(k["ops"].get("consolidation"), lambda r: gestion.line_label(r, sol["cfg"]))
if not ct.empty:
    ct = ct.dropna(axis=1, how="all")
    lib.label("Consolidación de la carga en PuertoGal")
    lib.grid(lib.table(ct, {"Carga que llega (t/día)": 0, "Carga por escala (t)": 0, "Ritmo necesario (t/día)": 0, "Cuadrillas": 0,
                            "Capacidad (t/día)": 0, "Retraso del zarpe (d)": 1}))
    c0 = k["ops"]["consolidation"].iloc[0]
    st.markdown(f'<div class="gls-note">La carga llega suelta a PuertoGal y se consolida en contenedores desde que entra: '
                f'{lib.fmt(c0["crew_t_per_day"])} t al día por cuadrilla ({lib.fmt(k["reg"].get("ops.consol.t_per_hour"))} t/h '
                f'durante {lib.fmt(k["reg"].get("ops.consol.hours_per_day"))} h). Hoy llegan {lib.fmt(k["ops"]["consolidation"]["t_per_day"].sum())} t/día '
                f'para {lib.fmt(c0["crew_t_per_day"] * c0["crews_today"])} t/día de capacidad. En la terminal nueva, las cuadrillas son las que '
                "hacen falta para que cada escala quede consolidada antes del zarpe, con la carga entrando por tipos en la ventana "
                "de recepción.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- camiones del muelle al centro de desconsolidación (Javi 15/12/2026)
tr = cadena.trucks(sv["lines"], sv["reg"])
if tr:
    import pandas as pd

    lib.label("Cadena del muelle: medio de descarga y camiones")
    lib.grid(lib.table(pd.DataFrame(tr), {"Equipo (t/día)": 0, "Ciclo camión (min)": 0, "Camiones hoy": 0,
                                          "Camiones necesarios": 0, "Camiones escenario": 0, "Descarga (t/día)": 0}))
    g_ = lambda pid: float(sv["reg"].get(pid))
    auto = g_("ops.truck.auto") == 1
    st.markdown('<div class="gls-note">La descarga va al ritmo del eslabón más lento: el medio de descarga del sistema (gabarra en '
                "fondeo, grúas en muelle o rampa RoRo) o los camiones que llevan las unidades al centro de desconsolidación. Mejorar "
                "solo el muelle no basta si los camiones no dan abasto. Camiones necesarios = ciclo del camión ÷ minutos entre dos "
                f"unidades descargadas, redondeado hacia arriba; ciclo = enganche ({lib.fmt(g_('ops.truck.hook_minutes'))} min) + ida "
                f"+ cambio de plataforma ({lib.fmt(g_('ops.truck.drop_minutes'))} min) + vuelta. "
                + ("En este escenario el modelo pone los camiones necesarios (nunca menos que hoy)."
                   if auto else "En este escenario se quedan los camiones de hoy.") + "</div>", unsafe_allow_html=True)
