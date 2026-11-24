import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import streamlit as st

import lib

lib.header("Variables del modelo",
           "Qué hace cada bloque y con qué datos trabaja. Punto de partida para cualquiera que entre en el modelo.")
d, blocks = lib.variables_dictionary()

st.markdown("""
El modelo encadena siete bloques. Cada uno responde a una pregunta y pasa sus resultados al siguiente; ninguno
modifica los datos de otro. Todas las cifras viven en un registro único, con su fuente y su estado.
""")

chips = []
for b in blocks.itertuples():
    if b.block == "CHK":
        continue
    on = b.status == "Operativo"
    chips.append(f'<div style="flex:1;border-top:3px solid {lib.NAVY if on else "#C9D3DE"};padding:6px 8px 4px 0">'
                 f'<div style="font-weight:700;color:{lib.NAVY}">{b.block} · {b.name}</div>'
                 f'<div style="font-size:.78rem;color:#4A5A6E;line-height:1.3">{b.question}</div>'
                 f'<div style="font-size:.72rem;margin-top:4px;color:{lib.GREEN if on else "#8A9BB0"};font-weight:600">{b.status}</div></div>')
st.markdown('<div style="display:flex;gap:14px;margin:6px 0 18px 0">' + "".join(chips) + "</div>", unsafe_allow_html=True)

st.subheader("Cómo leer las tablas")
st.markdown("""
- **Valor**: el que usa el caso base. **Rango**: mínimo y máximo cuando se conoce la incertidumbre.
- **Estado**: *verificado* (dato publicado o medido), *estimado* (calculado a partir de datos, con método),
  *supuesto* (hipótesis o criterio de diseño, a confirmar).
- **Lo fija**: *Cliente (escenario)* son los parámetros que decide el cliente (requisitos de servicio, escenarios);
  el resto los fija ALG.
- Un dato que falta aparece como «—»: el modelo no lo rellena nunca con un valor inventado.
""")

c = st.columns([3, 2, 2])
q = c[0].text_input("Buscar variable", placeholder="p. ej. turistas, gabarra, distancia, San Cristóbal…")
est = c[1].multiselect("Estado", ["verificado", "estimado", "supuesto"], default=[], placeholder="Todos")
only_client = c[2].checkbox("Solo las que fija el cliente")
f = d.copy()
if q:
    f = f[f["name"].str.contains(q, case=False, na=False) | f["id"].str.contains(q, case=False, na=False)
          | f["group"].str.contains(q, case=False, na=False)]
if est:
    f = f[f["status"].isin(est)]
if only_client:
    f = f[f["editable_by"] == "cliente"]

m = st.columns(4)
m[0].metric("Variables", lib.fmt(int(f["n"].sum())), f"{len(f)} filas (las series en una)", delta_color="off", delta_arrow="off")
for col, s in zip(m[1:], ["verificado", "estimado", "supuesto"]):
    col.metric(s.capitalize(), lib.fmt(int(f.loc[f["status"] == s, "n"].sum())))

tb = lib.tables()
for b in blocks.itertuples():
    sub = f[f["block"] == b.block]
    n = int(sub["n"].sum())
    title = f"{b.block} · {b.name} — {n} variable{'s' if n != 1 else ''}"
    with st.expander(title, expanded=bool(q) and n > 0):
        st.markdown(f"**{b.question}** {b.does}")
        if b.block == "B2":
            lib.label("Decisiones que definen una alternativa")
            dec = tb.decisions.copy()
            rows = []
            for dn in tb.decision_names:
                opts = dec[dec["decision"] == dn]
                rows.append({"Decisión": lib.DECISION_LABEL.get(dn, dn),
                             "Opciones": " · ".join(opts["label"]), "Área": {"continente": "Continente (Guayaquil)",
                             "maritimo": "Marítima", "galapagos": "Galápagos"}.get(opts["area"].iloc[0], "")})
            lib.grid(pd.DataFrame(rows))
        if sub.empty:
            st.markdown('<div class="gls-note">Bloque aún sin variables propias.</div>', unsafe_allow_html=True)
            continue
        for g, x in sub.groupby(["order", "group"], sort=True):
            lib.label(g[1])
            t = pd.DataFrame({
                "Variable": x["name"],
                "Valor": [("serie" if r.n > 1 else lib.show_value(r.value, r.unit)) for r in x.itertuples()],
                "Rango": [(f"{lib.show_value(r.low, r.unit)} – {lib.show_value(r.high, r.unit)}" if pd.notna(r.low) and pd.notna(r.high) else "")
                          for r in x.itertuples()],
                "Unidad": [lib.UNIT_LABEL.get(u, u) for u in x["unit"]],
                "Estado": x["status"],
                "Lo fija": [lib.WHO.get(w, w) for w in x["editable_by"]],
                "Fuente": x["source"],
            })
            lib.grid(t)

req = pd.read_csv(tb.path / "data_requests.csv")
with st.expander(f"Datos pendientes de recibir — {len(req)}"):
    st.markdown("Lo que falta para completar los bloques, con su fuente prevista. Mientras no llegue, el resultado que depende de ello sale como «—».")
    lib.grid(req.rename(columns={"id": "Dato", "unit": "Unidad", "purpose": "Para qué", "needed_by": "Alternativas",
                                 "pending_source": "Fuente prevista", "priority": "Prioridad", "status": "Estado"})
             [["Dato", "Para qué", "Fuente prevista", "Prioridad"]], height=480)
