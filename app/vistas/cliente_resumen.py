"""1 · Resumen: las cinco preguntas del cliente para el escenario activo."""
import lib
import gestion
import numpy as np
import streamlit as st

lib.header("Resumen", "Cuánta carga, con qué solución, con qué flota y con qué plazos")
gestion.banner()
sol = lib.solution()
c = st.columns([1, 3])
year = int(lib.sticky(c[0].selectbox, "Año de análisis", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
k = gestion.key_results(sol, st.session_state.get("flota"), year)
plan = k["plan"]

fl = k["fleet"]
fleet_txt = " · ".join(f"{lib.LINE_NAME.get(r, r)}: {lib.fmt(v)}" for r, v in fl.items()) or "—"
cards = [
    lib.card("¿Cuánta carga tendremos?", lib.fmt(k["demand_p50"]), f"t en {year}",
             [("Hoy (2025)", f"{lib.fmt(k['demand_2025'])} t"), (f"Escenario alto (P90) {year}", f"{lib.fmt(k['demand_p90'])} t"),
              ("Escenario de turistas", lib.SCENARIO_LABEL.get(k["sc"], k["sc"]))]),
    lib.card("¿Qué solución analizamos?", lib.STATUS_LABEL[plan.status], "",
             [("Alternativa", sol.get("preset", "—") + (" (modificada)" if sol.get("changed") else "")),
              ("Estudios pendientes", str(len(plan.studies)))], lib.STATUS_COLOR[plan.status], flow=sol["name"]),
    lib.card("¿Qué flota necesitamos?", lib.fmt(sum(fl.values())) if fl else "—", "buques",
             [("Por línea", fleet_txt), ("Líneas sin simular", ", ".join(lib.LINE_NAME.get(x, x) for x in k["lines_missing"]) or "ninguna")]),
    lib.card("¿Qué plazos tendrá la carga?", lib.fmt(k["e2e_mean"], 1), "días hasta el patio",
             [("Carga dentro del plazo", f"{k['comp']:.0%}".replace(".", ",") if k["comp"] == k["comp"] else "—"),
              ("Islas cubiertas", f"{k['coverage']:.0%} de la carga".replace(".", ",") if k["coverage"] == k["coverage"] else "—")]),
]
advanced = st.session_state.get("modo") == "Avanzado"
if advanced:          # de cara al cliente no se enseñan los bloques en preparación (Javi 14/12/2026)
    cards.append(lib.card("¿Cuánto cuesta?", "pendiente", "", [("CapEx y OpEx", "B4, en preparación"), ("TIR y DSCR", "B5, pendiente")], lib.GREY))
st.markdown(lib.cards(cards, len(cards)), unsafe_allow_html=True)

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
