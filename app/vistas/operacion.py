import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

lib.header("B3 · Operación",
           "Simulación de eventos discretos (SimPy) de un año de operación por cada simulación de demanda, con la red de B2.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")

st.subheader("Definición")
c = st.columns([3, 2, 2, 1])
alt = c[0].selectbox("Alternativa", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = c[1].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
year = c[2].slider("Año simulado", 2025, 2061, 2025)
n = c[3].selectbox("Simulaciones", [100, 250, 500, 1000], index=1)
r = lib.ops_run(sc, alt, year, n)

if r["calibration"].empty:
    st.subheader("Resultado")
    st.markdown(f'<div class="gls-status">Alternativa {alt} · <span class="tag" style="color:{lib.AMBER}">sin simular</span></div>',
                unsafe_allow_html=True)
    lib.bullet_list(r["notes"][:3])
    lib.label("Datos que faltan para simular esta alternativa")
    lib.grid(pd.DataFrame([{"Dato": k, "Para qué": v} for k, v in r["pending"].items()]))
    st.stop()

islands = r["islands"]
served = [j for j, i in enumerate(islands) if np.isfinite(r["e2e"][:, j]).any()]
cal = r["calibration"].groupby("line").mean(numeric_only=True)

st.subheader("Resultado")
m = st.columns(5)
p = cal.loc["principal"] if "principal" in cal.index else None
if p is not None:
    m[0].metric("Zarpes al año · ruta 1-2", lib.fmt(p["departures"], 0), f"cada {lib.fmt(p['headway'], 1)} días", delta_color="off", delta_arrow="off")
    m[1].metric("Rotación del buque", f"{lib.fmt(p['rotation'], 1)} d", f"espera en Guayaquil {lib.fmt(p['wait_origin'], 1)} d", delta_color="off", delta_arrow="off")
m[2].metric("Extremo a extremo medio", f"{lib.fmt(np.nanmean(r['e2e'][:, served]), 1)} d", f"máximo {lib.fmt(np.nanmean(np.nanmax(r['e2e_max'][:, served], axis=1)), 1)} d",
            delta_color="off", delta_arrow="off")
m[3].metric("Carga dentro del plazo", f"{np.nanmean(r['comp']):.0%}".replace(".", ","), f"contorno {lib.fmt(r['contour'], 0)} d", delta_color="off", delta_arrow="off")
m[4].metric("Intervalos > autonomía", f"{np.nanmean(r['pgap']):.0%}".replace(".", ","), f"perecederos {lib.fmt(r['autonomy'], 0)} d", delta_color="off", delta_arrow="off")

tab_gantt, tab_e2e, tab_cal, tab_lines = st.tabs(["Flota en el tiempo", "Plazos por isla", "Calibración", "Líneas y pendientes"])

with tab_gantt:
    tr = r["trace"]
    if tr.empty:
        st.markdown('<div class="gls-note">Sin traza.</div>', unsafe_allow_html=True)
    else:
        win = st.slider("Ventana (días del año simulado)", 0, 365, (0, 120))
        t = tr[(tr["end"] >= win[0]) & (tr["start"] <= win[1])].copy()
        t["start"] = t["start"].clip(lower=win[0])
        t["end"] = t["end"].clip(upper=win[1])
        t["buque"] = t["line"].map({"principal": "Ruta 1-2", "ruta3": "Ruta 3"}) + " · buque " + (t["vessel"] + 1).astype(str)
        stage_col = {"Espera en Guayaquil": "#C9D3DE", "Carga en Guayaquil": lib.NAVY, "Navegación y retorno": "#9CC3E6",
                     "Escala de retorno (vacíos)": "#F2C38F"}
        fig = go.Figure()
        order = sorted(t["buque"].unique(), reverse=True)
        for stage in ["Navegación y retorno", "Espera en Guayaquil", "Carga en Guayaquil", "Escala de retorno (vacíos)"] + sorted(s for s in t["stage"].unique() if s.startswith("Escala")):
            x = t[t["stage"] == stage]
            if x.empty:
                continue
            node = stage.replace("Escala ", "")
            isl = tb.node(node)["island"] if node in set(tb.nodes["id"]) else ""
            col = stage_col.get(stage, lib.ISLAND_COLOR.get(isl, lib.GREY))
            label = stage if not stage.startswith("Escala") else f"Escala {lib.NODE_SHORT.get(node, node)}"
            fig.add_trace(go.Bar(y=x["buque"], x=x["end"] - x["start"], base=x["start"], orientation="h", name=label,
                                 marker=dict(color=col, line=dict(color="white", width=1)),
                                 customdata=np.c_[x["start"], x["end"]],
                                 hovertemplate=f"{label}<br>días %{{customdata[0]:.1f}} – %{{customdata[1]:.1f}}<extra>%{{y}}</extra>"))
        lib.style_fig(fig, 80 + 46 * len(order))
        fig.update_layout(barmode="overlay", bargap=0.35, xaxis_title="día del año simulado", margin=dict(l=150, r=30, t=50, b=40))
        fig.update_yaxes(categoryorder="array", categoryarray=order, showgrid=False, tickformat="")
        fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", range=list(win))
        st.plotly_chart(fig, width="stretch")
        st.markdown('<div class="gls-note">Simulación 0. La barra de navegación cubre todo el viaje; encima, las escalas. '
                    'El tramo gris es la espera en Guayaquil hasta el embarque.</div>', unsafe_allow_html=True)

with tab_e2e:
    rows = []
    for j in served:
        e, emax = r["e2e"][:, j], r["e2e_max"][:, j]
        rows.append({"Isla": lib.ISLAND_LABEL[islands[j]], "medio P10": np.nanpercentile(e, 10), "medio P50": np.nanpercentile(e, 50),
                     "medio P90": np.nanpercentile(e, 90), "máximo P50": np.nanpercentile(emax, 50), "máximo P90": np.nanpercentile(emax, 90),
                     "escalas/mes": np.nanmean(r["freq"][:, j]), "ocupación del fondeo": np.nanmean(r["occ"][:, j])})
    df = pd.DataFrame(rows)
    fig = go.Figure()
    for _, x in df.iterrows():
        isl = next(k for k, v in lib.ISLAND_LABEL.items() if v == x["Isla"])
        fig.add_trace(go.Scatter(x=[x["medio P10"], x["medio P90"]], y=[x["Isla"]] * 2, mode="lines",
                                 line=dict(color=lib.ISLAND_COLOR[isl], width=6), showlegend=False, hoverinfo="skip", opacity=0.35))
        fig.add_trace(go.Scatter(x=[x["medio P50"]], y=[x["Isla"]], mode="markers", marker=dict(size=12, color=lib.ISLAND_COLOR[isl],
                                 line=dict(color="white", width=2)), showlegend=False,
                                 hovertemplate=f"{x['Isla']}<br>medio P50 {x['medio P50']:.1f} d<extra></extra>"))
        fig.add_trace(go.Scatter(x=[x["máximo P50"]], y=[x["Isla"]], mode="markers", marker=dict(size=11, symbol="line-ns-open",
                                 color=lib.NAVY, line=dict(width=2)), showlegend=False,
                                 hovertemplate=f"{x['Isla']}<br>máximo P50 {x['máximo P50']:.1f} d<extra></extra>"))
    if np.isfinite(r["contour"]):
        fig.add_vline(x=r["contour"], line=dict(color=lib.RED, width=1, dash="dot"))
        fig.add_annotation(x=r["contour"], y=1, yref="paper", text=f"contorno {r['contour']:.0f} d", showarrow=False, xanchor="left",
                           xshift=4, font=dict(size=10, color=lib.RED))
    lib.style_fig(fig, 260)
    fig.update_layout(xaxis_title="días desde la entrega en Guayaquil", margin=dict(l=110, r=40, t=30, b=40))
    fig.update_yaxes(showgrid=False, tickformat="")
    fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", tickformat=",.0f")
    st.plotly_chart(fig, width="stretch")
    st.markdown('<div class="gls-note">Punto: extremo a extremo medio (P50 entre simulaciones; banda P10–P90). Marca vertical: plazo máximo '
                '(carga recibida el primer día de la ventana y descargada la última).</div>', unsafe_allow_html=True)
    lib.grid(lib.table(df, {"medio P10": 1, "medio P50": 1, "medio P90": 1, "máximo P50": 1, "máximo P90": 1, "escalas/mes": 2,
                            "ocupación del fondeo": 2}))

with tab_cal:
    st.markdown("Comparación del modelo con los itinerarios SPTMF (noviembre–diciembre de 2026) y la serie de escalas 2024–2025.")
    ct = r["cal_targets"]
    if not ct.empty:
        ct["línea"] = ct["línea"].map({"principal": "Ruta 1-2", "ruta3": "Ruta 3"})
        ct["indicador"] = ct["indicador"].str.replace(r"^Ruta (1-2|3): ", "", regex=True).str.capitalize()
        ct = ct.assign(**{"desviación": [f"{v:+.0%}".replace(".", ",") for v in ct["desviación"]]})
        lib.grid(lib.table(ct, {"observado": 2, "modelo": 2}))
    lib.label("Detalle por línea (media de las simulaciones)")
    LAB = {"departures": "Zarpes al año", "headway": "Intervalo entre zarpes (d)", "rotation": "Rotación del buque (d)",
           "wait_origin": "Espera en Guayaquil hasta el embarque (d)", "t_per_call": "Carga por escala (t)",
           "cv_t_per_call": "Variabilidad de la carga por escala (CV)", "backlog_t": "Carga que espera al zarpe siguiente (t)",
           "queue_days": "Cola en el fondeo (d)"}
    show = r["calibration"].groupby("line").mean(numeric_only=True).drop(columns=["sim"]).T.reset_index()
    show["index"] = [LAB.get(x, "Estancia en " + lib.NODE_SHORT.get(x.replace("stay_", ""), x) + " (d)" if x.startswith("stay_") else x)
                     for x in show["index"]]
    show.columns = ["Indicador"] + [{"principal": "Ruta 1-2", "ruta3": "Ruta 3"}.get(c, c) for c in show.columns[1:]]
    lib.grid(lib.table(show, {c: 2 for c in show.columns[1:]}))

with tab_lines:
    lib.grid(pd.DataFrame([{"Línea": {"principal": "Ruta 1-2", "ruta3": "Ruta 3"}.get(l["role"], l["role"]), "Buque": l["type"],
                            "Intervalo (d)": l["headway_days"], "Origen del intervalo": l["headway_source"], "Flota": l["fleet"],
                            "Carga (d)": l["load_days"], "Recepción (d)": l["reception_days"],
                            "Escalas": " · ".join(" → ".join(lib.NODE_SHORT.get(s, s) for s in p["stops"]) for p in l["patterns"])}
                           for l in r["lines"]]).pipe(lib.table, {"Intervalo (d)": 1, "Flota": 0, "Carga (d)": 2, "Recepción (d)": 2}))
    if r["notes"]:
        lib.label("Notas")
        lib.bullet_list(r["notes"])
