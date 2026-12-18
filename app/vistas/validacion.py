import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

advanced = st.session_state.get("modo") == "Avanzado"
if advanced:
    lib.header("Validación", "Checks automáticos del modelo, conciliación con el Excel del equipo y datos pendientes.")
else:
    lib.header("Exportar resultados", "Todos los resultados del escenario activo en un Excel.")

sc = st.columns([2, 3])[0].selectbox("Escenario", lib.scenarios(), format_func=lambda s: lib.SCENARIO_LABEL.get(s, s))

import gestion

st.subheader("Descargar todos los resultados (Excel)")
sol = lib.solution()
gestion.banner()
flota = st.session_state.get("flota")
f_ok = bool(flota) and flota.get("key") == tuple(sorted(sol["cfg"].items()))
c = st.columns([1, 1, 1, 2], vertical_alignment="bottom")
x_year = int(c[0].number_input("Año", 2025, lib.forecast_end_year(),
                               min(max(int(flota["year"]), 2025), lib.forecast_end_year()) if f_ok else 2025,
                               1, key="xl:year"))
x_q = c[1].selectbox("Percentil", [50, 75, 90], index=[50, 75, 90].index(flota.get("q", 50)) if f_ok else 0,
                     format_func=lambda v: f"P{v}", key="xl:q")
if c[2].button("Preparar el Excel", type="primary"):
    esc = gestion.active()
    k_ = gestion.key_results(sol, flota, x_year)
    lvl = {k: v[0] for k, v in gestion.LEVEL.items()}
    st.session_state["xl:bytes"] = lib.results_workbook(sol, flota, sc, x_year, x_q,
                                                        meta={"escenario": esc["nombre"], "version": gestion.model_version()},
                                                        warnings=[(lvl[t], x) for t, x in gestion.diagnostics(k_)], internal=advanced)
    st.session_state["xl:name"] = f"galapagos_{esc['id']}_{sc}_{x_year}.xlsx"
if st.session_state.get("xl:bytes"):
    c[3].download_button("Descargar", st.session_state["xl:bytes"], file_name=st.session_state["xl:name"],
                         mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
st.markdown('<div class="gls-note">Una hoja por resultado: portada (con escenario, fecha y versión del modelo), solución, demanda por año e isla (B1), cadena, enlaces, buques y estado '
            '(B2), flota de cada línea, líneas, islas, indicadores del sistema y traza de una simulación (B3), inversión y coste de operación por partida (B4) y todos los inputs con su fuente'
            + (" (además, en el modo avanzado: avisos, checks y datos pendientes)" if advanced else "")
            + ". Usa la solución definida en B2 y la flota de B3"
            + ("." if f_ok else "; como no has definido la flota en B3, usa los valores del registro.") + "</div>", unsafe_allow_html=True)

if not advanced:        # de cara al cliente: solo la exportación (Javi 14/12/2026)
    st.stop()

st.subheader("Limitaciones conocidas")
st.markdown("""
Lo que el modelo **todavía no hace** o hace con datos provisionales (auditoría del 25/11/2026). Ningún resultado de esta
herramienta debe leerse como definitivo mientras alguna de estas limitaciones afecte a la cifra.

- **Costes (B4) con propuestas por validar** (16/12/2026): ratios de edificios y equipos, plantillas, consumos, valor de los buques y varios costes unitarios son propuestas de Claude pendientes de ALG (fuente «Propuesta de Claude» en el registro); dragado excluido hasta la batimetría. **Financiero y ambiental (B5–B6) sin calcular**: no hay TIR, DSCR, tarifa ni emisiones; no se presenta ranking de alternativas.
- **Cobertura desigual**: solo la situación actual (A) se simula entera; las alternativas con terminal nueva, buque nuevo, hub o feeder esperan sus datos de diseño.
- **Reparto de la carga por isla provisional** (propuesta técnica) y **base de pesaje** (neto o bruto) sin confirmar: afecta a escalas, flota y capacidades; la Ruta 3 sale un 61 % por encima de las escalas de 2025.
- **Incertidumbre de la demanda infravalorada**: cuatro capas del Monte Carlo apagadas por falta de parámetros; los percentiles están condicionados a ello.
- **Variabilidad de la carga por escala sin calibrar**: hacen falta pesos por escala (manifiestos).
- **Capacidades por ratios** (patio, muelle de 1,25 × eslora, un atraque por terminal, equipos por movimientos): sin faseado por disparadores ni optimización de la flota por coste.
- **Calados y obras marinas** como supuesto hasta la batimetría del Bloque 2.
""")

st.subheader("Checks del modelo")
df = lib.checks(sc)
cnt = df["estado"].value_counts()
c = st.columns(4)
for col, k in zip(c, ["PASS", "WARN", "FAIL", "SKIP"]):
    col.metric(k, int(cnt.get(k, 0)))
color = {"PASS": lib.GREEN, "WARN": lib.AMBER, "FAIL": lib.RED, "SKIP": lib.GREY}
lib.grid(df.style.map(lambda v: f"color:{color.get(v, '')};font-weight:bold", subset=["estado"]),
             hide_index=True, width="stretch", height=420)
st.markdown('<div class="gls-note">SKIP: el bloque que produce el dato aún no existe (B3–B7) o falta un input; nunca se da por bueno.</div>', unsafe_allow_html=True)

st.subheader("Conciliación con el Excel de demanda")
rec, ex = lib.excel_reconciliation()
if rec is None:
    st.markdown('<div class="gls-note">El Excel del equipo no está en data/raw/ en esta máquina.</div>', unsafe_allow_html=True)
else:
    st.markdown("""
Se replica la fórmula de la hoja *Forecast Model* con sus propios inputs (paso 0) y se aplican, una a una,
las diferencias de método frente al modelo. El paso 5 debe quedar a ±1 % del modelo; la diferencia que
queda es ruido del Monte Carlo y la senda de residentes.
""")
    scn = st.radio("Escenario de turismo", ["organico", "limitado", "restringido"], horizontal=True, index=1,
                   format_func={"organico": "High case (orgánico)", "limitado": "Base (limitado)", "restringido": "Restringido"}.get)
    r = rec[rec["escenario"] == scn].drop(columns="escenario")
    lib.grid(lib.table(r, {c: 0 for c in r.columns if c != "paso"}), hide_index=True, width="stretch")
    rr = r.iloc[::-1]
    fig = go.Figure(go.Bar(x=rr["P50 2060"], y=rr["paso"], orientation="h", marker=dict(color="#1F5C6B", line=dict(width=0)),
                           text=[lib.fmt(v) for v in rr["P50 2060"]], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}<br>P50 2060: %{x:,.0f} t<extra></extra>"))
    lib.style_fig(fig, 300)
    fig.update_layout(margin=dict(l=330, r=60, t=20, b=36), bargap=0.4, xaxis_title="P50 2060 (t)")
    fig.update_xaxes(range=[rr["P50 2060"].min() * 0.9, rr["P50 2060"].max() * 1.04], showgrid=True, gridcolor="#F1EDE6", tickformat=",.0f")
    fig.update_yaxes(showgrid=False, tickformat="")
    st.plotly_chart(fig, width="stretch")

st.subheader("Variabilidad de las escalas (SPTMF por buque y mes)")
calls, s2425, s2325 = lib.sptmf_calls()
if calls is None:
    st.markdown('<div class="gls-note">La serie SPTMF no está en data/raw/ en esta máquina.</div>', unsafe_allow_html=True)
else:
    st.markdown("Objetivos de calibración de B3: cuánto varía la carga por escala y el número de escalas al mes. "
                "La serie es mensual, sin fecha de cada escala.")
    tab = pd.concat([s2425, s2325])
    tab["ruta"] = tab["ruta"].map({"r12": "Ruta 1-2", "r3": "Ruta 3"})
    lib.grid(lib.table(tab, {"t/escala media": 0, "t/escala desv.": 0, "CV t/escala": 2, "P10 t/escala": 0, "P90 t/escala": 0,
                             "escalas/mes media": 2, "CV t/mes": 2}))
    x = calls[(calls["year"] >= 2023) & (calls["route"] != "otros")].copy()
    x["mes"] = pd.to_datetime(dict(year=x["year"], month=x["month"], day=1))
    order = x.groupby("vessel")["route"].first().sort_values(ascending=False).index.tolist()   # plotly dibuja de abajo arriba
    piv = x.pivot_table(index="vessel", columns="mes", values="t", aggfunc="sum").reindex(order)
    fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=[v.title() for v in piv.index], colorscale=[[0, "#E6EEEF"], [1, lib.NAVY]],
                               xgap=2, ygap=2, colorbar=dict(title=dict(text="t/mes", font=dict(size=11)), thickness=10),
                               hovertemplate="%{y}<br>%{x|%b %Y}<br>%{z:,.0f} t<extra></extra>"))
    lib.style_fig(fig, 300)
    fig.update_layout(margin=dict(l=130, r=40, t=20, b=36))
    fig.update_yaxes(showgrid=False, tickformat="")
    fig.update_xaxes(tickformat="%b %y")
    st.plotly_chart(fig, width="stretch")
    st.markdown('<div class="gls-note">Toneladas descargadas por buque y mes; celda vacía = sin escala. Ruta 1-2 arriba, Ruta 3 abajo.</div>',
                unsafe_allow_html=True)

st.subheader("Datos pendientes")
req = pd.read_csv(lib.tables().path / "data_requests.csv")
lib.grid(req.rename(columns={"id": "Dato", "unit": "Unidad", "purpose": "Para qué", "needed_by": "Alternativas",
                             "pending_source": "Fuente pendiente", "priority": "Prioridad", "status": "Estado"}), height=420)
