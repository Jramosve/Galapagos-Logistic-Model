import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

lib.header("Validación", "Checks automáticos del modelo, conciliación con el Excel del equipo y datos pendientes.")

sc = st.columns([2, 3])[0].selectbox("Escenario", lib.scenarios(), format_func=lambda s: lib.SCENARIO_LABEL.get(s, s))
df = lib.checks(sc)
cnt = df["estado"].value_counts()
c = st.columns(4)
for col, k in zip(c, ["PASS", "WARN", "FAIL", "SKIP"]):
    col.metric(k, int(cnt.get(k, 0)))
color = {"PASS": lib.GREEN, "WARN": lib.AMBER, "FAIL": lib.RED, "SKIP": lib.GREY}
st.dataframe(df.style.map(lambda v: f"color:{color.get(v, '')};font-weight:bold", subset=["estado"]),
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
    scn = st.radio("Escenario de turistas", ["organico", "bajo", "limitado"], horizontal=True)
    r = rec[rec["escenario"] == scn].drop(columns="escenario")
    st.dataframe(r.style.format({c: "{:,.0f}" for c in r.columns if c != "paso"}), hide_index=True, width="stretch")
    fig = go.Figure(go.Bar(x=r["paso"], y=r["P50 2060"], marker_color=lib.NAVY, text=[lib.fmt(v) for v in r["P50 2060"]],
                           textposition="outside"))
    lib.style_fig(fig, 340)
    fig.update_layout(yaxis_title="P50 2060 (t)")
    fig.update_yaxes(range=[r["P50 2060"].min() * 0.95, r["P50 2060"].max() * 1.02])
    st.plotly_chart(fig, width="stretch")

st.subheader("Datos pendientes")
req = pd.read_csv(lib.tables().path / "data_requests.csv")
st.dataframe(req, hide_index=True, width="stretch", height=360)
