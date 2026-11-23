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

c = st.columns([3, 2, 2, 2, 2])
sc = c[0].selectbox("Escenario", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
n = c[1].selectbox("Simulaciones", [100, 250, 500, 1000], index=2)
stay = c[2].number_input("Estancia media (noches)", 1.0, 20.0, 8.0, 0.5, help="Supuesto de prueba: no se guarda")
sig_c = c[3].number_input("σ consumo por habitante", 0.0, 0.3, 0.084, 0.001, format="%.3f", help="Supuesto de prueba: no se guarda")
sig_t = c[4].number_input("σ turistas", 0.0, 0.3, 0.079, 0.001, format="%.3f", help="Supuesto de prueba: no se guarda")
ov = {"dem.visitors.stay_nights": stay, "dem.int.sigma_level": sig_c, "dem.vis.noise_sd": sig_t}
s = lib.demand_summary(sc, n, tuple(sorted(ov.items())))
years = s["years"]
P10, P50, P90 = (lib.pct(s["total"], q) for q in (10, 50, 90))

c = st.columns(4)
i30, i45, iL = years.index(2030), years.index(2045), len(years) - 1
c[0].metric("2025 · calibración", f"{lib.fmt(P50[0])} t", "SPTMF 87.563 t", delta_color="off", delta_arrow="off")
c[1].metric("2030 P50", f"{lib.fmt(P50[i30])} t", f"{(P50[i30] / P50[0]) ** (1 / 5) - 1:+.2%} anual", delta_color="off", delta_arrow="off")
c[2].metric("2045 P50", f"{lib.fmt(P50[i45])} t", f"{(P50[i45] / P50[0]) ** (1 / 20) - 1:+.2%} anual", delta_color="off", delta_arrow="off")
c[3].metric(f"{years[iL]} P10 / P50 / P90", f"{lib.fmt(P50[iL])} t", f"{lib.fmt(P10[iL])} – {lib.fmt(P90[iL])}", delta_color="off", delta_arrow="off")

fig = go.Figure()
fig.add_trace(go.Scatter(x=years + years[::-1], y=list(P90) + list(P10[::-1]), fill="toself", fillcolor="rgba(10,47,92,0.10)",
                         line=dict(width=0), name="P10–P90", hoverinfo="skip"))
fig.add_trace(go.Scatter(x=years, y=P50, name="P50", line=dict(color=lib.NAVY, width=3)))
h = lib.history()
if h is not None:
    fig.add_trace(go.Scatter(x=list(h.index), y=h["t"], name="Histórico SPTMF", mode="lines+markers", line=dict(color=lib.GREY, width=1.5), marker=dict(size=5)))
lib.style_fig(fig, 420)
fig.update_layout(yaxis_title="t/año de entrada", hovermode="x unified")
st.plotly_chart(fig, width="stretch")

st.subheader("Cómo se construye: tráfico = población estática × consumo por habitante")
res = s["residents"]
vis = s["visitors"]
pop_stat = np.median(res, axis=0) + np.median(vis, axis=0) * stay * 1.1 / 365
cpc = P50 / pop_stat
df = pd.DataFrame({"Año": years, "Residentes": np.median(res, axis=0), "Turistas P50": np.median(vis, axis=0),
                   "Población estática P50": pop_stat, "t por hab. eq. (P50 / pob.)": cpc, "Carga P50 (t)": P50})
c1, c2 = st.columns([3, 2])
f2 = go.Figure()
f2.add_trace(go.Scatter(x=years, y=df["Residentes"], name="Residentes", line=dict(color=lib.BLUE)))
f2.add_trace(go.Scatter(x=years, y=df["Población estática P50"], name="Población estática", line=dict(color=lib.LIGHT)))
lib.style_fig(f2, 320)
c1.plotly_chart(f2, width="stretch")
c2.markdown(f"""
- **Población estática 2025** = residentes + turistas × {stay:g} noches × 1,1 / 365 = **{lib.fmt(pop_stat[0])}**.
- **Consumo por habitante 2025** = 87.563 / {lib.fmt(pop_stat[0])} = **{lib.fmt(cpc[0], 3)} t**, constante en el P50.
- Incertidumbre: un sorteo por simulación del nivel del consumo y de los turistas, que se abre linealmente hasta {years[-1]}.
""")
show = df.iloc[[0, 1, 5, 10, 20, 30, len(df) - 1]].copy()
st.dataframe(show.style.format({c: "{:,.0f}" for c in show.columns if c not in ("Año", "t por hab. eq. (P50 / pob.)")}
                               | {"t por hab. eq. (P50 / pob.)": "{:.3f}"}), hide_index=True, width="stretch")

st.subheader("Reparto por isla y categoría")
c1, c2 = st.columns(2)
isl = np.median(s["island"], axis=0)             # [year, island]
f3 = go.Figure()
for k, i in enumerate(s["islands"]):
    f3.add_trace(go.Bar(x=years, y=isl[:, k], name=lib.ISLAND_LABEL.get(i, i)))
lib.style_fig(f3, 340)
f3.update_layout(barmode="stack", yaxis_title="t/año (P50)")
c1.plotly_chart(f3, width="stretch")
cat = pd.DataFrame(s["cat"][0], index=s["cats"], columns=["t 2025"]).sort_values("t 2025", ascending=False)
cat["%"] = cat["t 2025"] / cat["t 2025"].sum()
c2.dataframe(cat.style.format({"t 2025": "{:,.0f}", "%": "{:.1%}"}), width="stretch")
c2.caption("Composición 2019 de OIM (peso bruto); todas las categorías siguen la misma senda.")

with st.expander("Notas del modelo"):
    lib.bullet_list(s["notes"])
