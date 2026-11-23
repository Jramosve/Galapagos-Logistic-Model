import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

st.set_page_config(page_title="Validación", page_icon="✅", layout="wide")
lib.header("Validación de la cadena")

sc = st.selectbox("Escenario", lib.scenarios(), format_func=lambda s: lib.SCENARIO_LABEL.get(s, s))
df = lib.checks(sc)
cnt = df["estado"].value_counts()
c = st.columns(4)
for col, k in zip(c, ["PASS", "WARN", "FAIL", "SKIP"]):
    col.metric(k, int(cnt.get(k, 0)))
color = {"PASS": "#2E8B57", "WARN": "#D68910", "FAIL": "#C0392B", "SKIP": "#8A94A6"}
st.dataframe(df.style.map(lambda v: f"color:{color.get(v, '')};font-weight:bold", subset=["estado"]),
             hide_index=True, width="stretch", height=420)
st.caption("SKIP = el bloque que produce el dato aún no existe (B3–B7) o falta un input; nunca se da por bueno.")

st.subheader("Conciliación con el Excel de demanda del equipo")
rec, ex = lib.excel_reconciliation()
if rec is None:
    st.warning("El Excel del equipo no está en data/raw/ en esta máquina.")
else:
    st.markdown("""
Se replica la fórmula de la hoja *Forecast Model* con sus propios inputs (paso 0) y se aplican, una a una,
las diferencias de método frente al modelo. El paso 5 debe quedar a ±1 % del modelo; la diferencia que
queda es ruido del Monte Carlo y la senda de residentes.
""")
    scn = st.radio("Escenario de turistas", ["organico", "bajo", "limitado"], horizontal=True)
    r = rec[rec["escenario"] == scn].drop(columns="escenario")
    st.dataframe(r.style.format({c: "{:,.0f}" for c in r.columns if c != "paso"}), hide_index=True, width="stretch")
    fig = go.Figure(go.Bar(x=r["paso"], y=r["P50 2060"], marker_color=lib.LIGHT, text=[f"{v:,.0f}" for v in r["P50 2060"]]))
    fig.update_layout(height=320, yaxis_title="P50 2060 (t)", margin=dict(t=10), separators=",.")
    fig.update_yaxes(range=[r["P50 2060"].min() * 0.95, r["P50 2060"].max() * 1.02])
    st.plotly_chart(fig, width="stretch")

st.subheader("Datos pendientes (red)")
req = pd.read_csv(lib.tables().path / "data_requests.csv")
st.dataframe(req, hide_index=True, width="stretch", height=360)
