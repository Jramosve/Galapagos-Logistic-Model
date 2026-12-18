import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

lib.header("B1 · Demanda", "Tráfico = población estática × consumo por habitante. Monte Carlo con nivel persistente por simulación.")

c = st.columns([3, 2, 4])
sc = c[0].selectbox("Escenario", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
n = c[1].selectbox("Simulaciones", [500, 1000, 2500, 5000, 10000], index=1, format_func=lambda v: f"{v:,}".replace(",", "."),
                   help="Hasta 10.000, en tandas de 1.000 (semilla + k). 10.000 tarda alrededor de un minuto.")
reg = lib.load_scenario(sc).resolved_registry()
stay = float(reg.get("dem.visitors.stay_nights"))
t_per_teu = reg.get("net.unit.t_per_teu")
s = lib.demand_summary(sc, n)
years = s["years"]
P10, P50, P90 = (lib.pct(s["total"], q) for q in (10, 50, 90))

c = st.columns(4)
i30, i45, iL = years.index(2030), years.index(2045), len(years) - 1
c[0].metric("2025 · calibración", f"{lib.fmt(P50[0])} t", f"{lib.fmt(P50[0] / t_per_teu)} TEU eq. · SPTMF 87.563 t", delta_color="off", delta_arrow="off")
c[1].metric("2030 P50", f"{lib.fmt(P50[i30])} t", f"{lib.fmt(P50[i30] / t_per_teu)} TEU eq. · {(P50[i30] / P50[0]) ** (1 / 5) - 1:+.2%} anual".replace(".", ","), delta_color="off", delta_arrow="off")
c[2].metric("2045 P50", f"{lib.fmt(P50[i45])} t", f"{lib.fmt(P50[i45] / t_per_teu)} TEU eq. · {(P50[i45] / P50[0]) ** (1 / 20) - 1:+.2%} anual".replace(".", ","), delta_color="off", delta_arrow="off")
c[3].metric(f"{years[iL]} P10 / P50 / P90", f"{lib.fmt(P50[iL])} t", f"{lib.fmt(P10[iL])} – {lib.fmt(P90[iL])} t · {lib.fmt(P50[iL] / t_per_teu)} TEU eq.", delta_color="off", delta_arrow="off")

P25, P75 = lib.pct(s["total"], 25), lib.pct(s["total"], 75)
fig = go.Figure()
fig.add_trace(go.Scatter(x=years + years[::-1], y=list(P90) + list(P10[::-1]), fill="toself", fillcolor="rgba(47,109,181,0.12)",
                         line=dict(width=0), name="P10–P90", hoverinfo="skip"))
fig.add_trace(go.Scatter(x=years + years[::-1], y=list(P75) + list(P25[::-1]), fill="toself", fillcolor="rgba(47,109,181,0.22)",
                         line=dict(width=0), name="P25–P75", hoverinfo="skip"))
fig.add_trace(go.Scatter(x=years, y=P50, name="P50", line=dict(color=lib.NAVY, width=2),
                         customdata=np.c_[P10, P90, P50 / t_per_teu],
                         hovertemplate="%{x}<br>P50 %{y:,.0f} t · %{customdata[2]:,.0f} TEU eq.<br>"
                                       "P10–P90 %{customdata[0]:,.0f} – %{customdata[1]:,.0f} t<extra></extra>"))
h = lib.history()
if h is not None:
    fig.add_trace(go.Scatter(x=list(h.index), y=h["t"], name="Histórico SPTMF", mode="lines+markers",
                             line=dict(color="#8C918F", width=1.5), marker=dict(size=8, color="#8C918F", line=dict(color="white", width=2)),
                             hovertemplate="%{x}<br>%{y:,.0f} t (SPTMF)<extra></extra>"))
fig.add_vline(x=2025, line=dict(color="#D6D0C6", width=1, dash="dot"))
fig.add_annotation(x=2025, y=1, yref="paper", text="año base", showarrow=False, xanchor="left", xshift=4, font=dict(size=10, color="#8C918F"))
lib.style_fig(fig, 430)
for y, lab, col in ((P90[-1], f"P90 {lib.fmt(P90[-1])}", "#67737A"), (P50[-1], f"P50 {lib.fmt(P50[-1])}", lib.NAVY),
                    (P10[-1], f"P10 {lib.fmt(P10[-1])}", "#67737A")):
    lib.end_label(fig, years[-1], y, f"{lab} t · {lib.fmt(y / t_per_teu)} TEU eq.", col)
fig.update_layout(yaxis_title="t/año de entrada", hovermode="x")
st.plotly_chart(fig, width="stretch")
st.markdown(f'<div class="gls-note">{s["n"]:,} simulaciones · bandas P10–P90 y P25–P75 · histórico SPTMF 2012–2025.</div>'.replace(",", "."),
            unsafe_allow_html=True)

st.subheader("Cómo se construye: tráfico = población estática × consumo por habitante")
res = s["residents"]
vis = s["visitors"]
pop_stat = np.median(res, axis=0) + np.median(vis, axis=0) * stay * 1.1 / 365
cpc = P50 / pop_stat
df = pd.DataFrame({"Año": years, "Residentes": np.median(res, axis=0), "Turistas P50": np.median(vis, axis=0),
                   "Población estática P50": pop_stat, "t por hab. eq. (P50 / pob.)": cpc,
                   "Carga P50 (t)": P50, "Carga P50 (TEU eq.)": P50 / t_per_teu})
c1, c2 = st.columns([3, 2], vertical_alignment="center")
tur_eq = pop_stat - np.median(res, axis=0)
f2 = go.Figure()
f2.add_trace(go.Scatter(x=years, y=np.median(res, axis=0), name="Residentes", stackgroup="p", line=dict(width=0.5, color="white"),
                        fillcolor="#1F5C6B", hovertemplate="%{x}<br>Residentes %{y:,.0f}<extra></extra>"))
f2.add_trace(go.Scatter(x=years, y=tur_eq, name="Turistas equivalentes (× 8 noches × 1,1 / 365)", stackgroup="p",
                        line=dict(width=0.5, color="white"), fillcolor="#A9C6CC", hovertemplate="%{x}<br>Turistas equivalentes %{y:,.0f}<extra></extra>"))
lib.style_fig(f2, 330)
lib.end_label(f2, years[-1], pop_stat[-1], f"{lib.fmt(pop_stat[-1])} hab. eq.")
f2.update_layout(yaxis_title="habitantes equivalentes", hovermode="x")
c1.plotly_chart(f2, width="stretch")
c2.markdown(f"""
- **Población estática 2025** = residentes + turistas × {stay:g} noches × 1,1 / 365 = **{lib.fmt(pop_stat[0])}**.
- **Consumo por habitante 2025** = 87.563 / {lib.fmt(pop_stat[0])} = **{lib.fmt(cpc[0], 3)} t**, constante en el P50.
- Incertidumbre: un sorteo por simulación del nivel del consumo y de los turistas, que se abre linealmente hasta {years[-1]}.
""")
show = df.iloc[[0, 1, 5, 10, 20, 30, len(df) - 1]].copy()
show["Año"] = show["Año"].astype(str)
lib.grid(lib.table(show, {"Residentes": 0, "Turistas P50": 0, "Población estática P50": 0, "t por hab. eq. (P50 / pob.)": 3,
                              "Carga P50 (t)": 0, "Carga P50 (TEU eq.)": 0}), hide_index=True, width="stretch")

st.subheader("Reparto por isla y categoría")
c1, c2 = st.columns([3, 2])
isl = np.median(s["island"], axis=0)             # [year, island]
f3 = go.Figure()
order = sorted(range(len(s["islands"])), key=lambda k: -isl[0, k])
for k in order:
    i = s["islands"][k]
    f3.add_trace(go.Scatter(x=years, y=isl[:, k], name=lib.ISLAND_LABEL.get(i, i), stackgroup="i",
                            line=dict(width=1, color="white"), fillcolor=lib.ISLAND_COLOR.get(i, lib.GREY),
                            hovertemplate=f"%{{x}}<br>{lib.ISLAND_LABEL.get(i, i)} %{{y:,.0f}} t<extra></extra>"))
lib.style_fig(f3, 340)
cum = 0
for k in order:
    i = s["islands"][k]
    if isl[-1, k] / isl[-1].sum() > 0.05:
        lib.end_label(f3, years[-1], cum + isl[-1, k] / 2, f"{lib.ISLAND_LABEL[i]} {isl[-1, k] / isl[-1].sum():.0%}", "#47555A")
    cum += isl[-1, k]
f3.update_layout(yaxis_title="t/año (P50)", hovermode="x", xaxis_title="año")
PAIR = dict(t=64, b=64)            # mismas márgenes fijos: los ejes X de las dos gráficas quedan a la misma altura
f3.update_layout(margin=dict(PAIR, l=64, r=110), margin_autoexpand=False)
c1.plotly_chart(f3, width="stretch")
cat = pd.Series(s["cat"][0], index=s["cats"]).sort_values()
f4 = go.Figure(go.Bar(x=cat.values, y=[c.replace("_", " ").capitalize() for c in cat.index], orientation="h",
                      marker=dict(color="#1F5C6B", line=dict(width=0)),
                      text=[f"{v / cat.sum():.0%}" for v in cat.values], textposition="outside", cliponaxis=False,
                      hovertemplate="%{y}<br>%{x:,.0f} t en 2025<extra></extra>"))
lib.style_fig(f4, 340)
f4.update_layout(margin=dict(PAIR, l=110, r=40), margin_autoexpand=False, bargap=0.35, xaxis_title="t en 2025")
f4.update_xaxes(showgrid=True, gridcolor="#F1EDE6", tickformat=",.0f")
f4.update_yaxes(showgrid=False, tickformat="")
c2.plotly_chart(f4, width="stretch")
c2.markdown('<div class="gls-note">Composición 2019 de OIM (peso bruto); todas las categorías siguen la misma senda.</div>',
            unsafe_allow_html=True)

with st.expander("Notas del modelo"):
    lib.bullet_list(s["notes"])
