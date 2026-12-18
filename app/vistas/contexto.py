"""Objetivo y contexto del proyecto: el encargo, la situación actual, la demanda y las alternativas (Javi 14/12/2026)."""
import lib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gls.config.scenario import load_scenario

lib.header("Objetivo y contexto", "Qué se quiere resolver, cómo funciona hoy el abastecimiento y qué alternativas se comparan")
reg = load_scenario("base").resolved_registry()
tb = lib.tables()
end_year = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
CSS = f"""<style>
  .blk {{border-left: 3px solid {lib.BLUE}; padding: 4px 0 4px 16px; margin: 4px 0 18px 0; font-size: .95rem; color:#1D2A2E; line-height:1.6}}
  .acts {{display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px; margin: 6px 0 22px 0;}}
  .act {{background:#FFFFFF; border: 1px solid #E3DED6; border-radius: 16px; padding: 14px 16px; font-size:.84rem; color:#47555A;}}
  .act b {{display:block; color:{lib.NAVY}; font-size:.92rem; margin-bottom: 3px;}}
  .alts {{display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 14px; margin: 6px 0 10px 0;}}
  .alt {{background:#FFFFFF; border: 1px solid #E3DED6; border-radius: 16px; padding: 16px 18px;
         box-shadow: 0 1px 2px rgba(40,30,20,.04), 0 6px 18px rgba(40,30,20,.05); font-size:.84rem; color:#47555A;}}
  .alt .n {{font-size: 1.4rem; font-weight: 700; color: {lib.BLUE}; line-height: 1;}}
  .alt b {{display:block; color:{lib.NAVY}; font-size:.95rem; margin: 6px 0 4px 0;}}
  .alt .ves {{margin-top: 8px; font-size: .76rem; color: {lib.TEAL}; font-weight: 600;}}
  @media (max-width: 760px) {{ .acts, .alts {{grid-template-columns: minmax(0,1fr);}} .flow {{flex-wrap: wrap;}} }}
  .flow {{display:flex; gap: 8px; align-items: stretch; margin: 6px 0 10px 0;}}
  .flow div {{flex: 1; background: {lib.NAVY}; color: #FFFFFF; border-radius: 14px; padding: 14px 14px; font-size: .82rem;}}
  .flow div b {{display:block; font-size: .95rem; margin-bottom: 4px;}}
  @media (max-width: 900px) {{ .acts, .alts {{grid-template-columns: 1fr;}} .flow {{flex-direction: column;}} }}
</style>"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------- objetivo
lib.label("Objetivo del proyecto")
st.markdown(f"""<div class="blk">
<b>Diseño, financiamiento, construcción, equipamiento, operación y mantenimiento de terminales comerciales multipropósito
para el sistema logístico de abastecimiento de las Galápagos</b>, como Asociación Público-Privada. El alcance incluye las
instalaciones portuarias y de bioseguridad en Guayaquil y en las islas y el servicio de transporte y logística hasta ellas.<br>
En esta fase (prefactibilidad) el objetivo es <b>comparar alternativas y dimensionarlas</b>: cuánta carga habrá, qué
infraestructura, buques y rutas hacen falta y qué nivel de servicio da cada opción hasta {end_year}.
</div>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- contexto
lib.label("Cómo funciona hoy")
c1, c2 = st.columns([3, 2], gap="large", vertical_alignment="center")
with c1:
    st.markdown(f"""<div class="blk">
Las islas dependen casi por completo de la carga que llega por mar desde <b>Guayaquil</b>: alimentos, materiales de
construcción, gas, bebidas y bienes de consumo. En 2025 entraron <b>{lib.fmt(reg.get("dem.cargo.in.2025.total"))} t</b>
para <b>{lib.fmt(reg.get("dem.pop.res.total"))} residentes</b> y <b>{lib.fmt(reg.get("dem.visitors.total.2025"))} visitantes</b>.<br>
La mercancía se recibe y se revisa en <b>PuertoGal</b>, se carga en el puerto de <b>Caraguay</b> y los buques navegan unas
{lib.fmt(reg.get("net.dist.caraguay.sc_fondeo.nm"))} millas hasta <b>San Cristóbal</b> y después a <b>Santa Cruz</b>, donde
fondean y descargan con <b>gabarras</b>. <b>Isabela</b> y <b>Floreana</b> se atienden con buques más pequeños en una ruta
aparte (Ruta 3). La Agencia de Bioseguridad (ABG) inspecciona la carga para evitar especies invasoras.
</div>""", unsafe_allow_html=True)
with c2:
    st.markdown(f"""<div class="flow">
  <div><b>Guayaquil</b>Recepción, consolidación e inspección en PuertoGal; carga en Caraguay</div>
  <div><b>Navegación</b>Unos {lib.fmt(reg.get("ops.time.sea.caraguay_galapagos"))} días hasta las islas</div>
  <div><b>Islas</b>Fondeo, gabarras, patio y camiones hasta el destino</div>
</div>""", unsafe_allow_html=True)

lib.label("Quién interviene")
st.markdown("""<div class="acts">
  <div class="act"><b>MIT y SPTMF</b>Entidad delegante: autoriza las rutas y los buques y regula el servicio.</div>
  <div class="act"><b>Armadores</b>Operan los buques autorizados entre Guayaquil y las islas.</div>
  <div class="act"><b>Operador portuario (OPG)</b>Gestiona hoy las terminales; su permiso termina al adjudicarse la APP.</div>
  <div class="act"><b>ABG</b>Bioseguridad: inspección de la carga en origen y en destino.</div>
</div>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- demanda
lib.label("Cuánta carga habrá: tres escenarios")
scs = lib.scenarios()
COL = {"high_case": lib.TEAL, "base": lib.NAVY, "restringido": lib.AMBER}
fig = go.Figure()
ends = {}
t_per_teu = reg.get("net.unit.t_per_teu")
for sc in scs:
    s = lib.demand_summary(sc, 1000)
    yrs = s["years"]
    p50 = lib.pct(s["total"], 50)
    ends[sc] = (yrs, p50)
    fig.add_trace(go.Scatter(x=yrs, y=p50, name=lib.SCENARIO_LABEL.get(sc, sc), line=dict(color=COL.get(sc, lib.GREY), width=2.6),
                             customdata=p50 / t_per_teu,
                             hovertemplate="%{x}: %{y:,.0f} t · %{customdata:,.0f} TEU eq.<extra>" +
                                           lib.SCENARIO_LABEL.get(sc, sc) + "</extra>"))
h = lib.history()
if h is not None:
    fig.add_trace(go.Scatter(x=list(h.index), y=h["t"], name="Histórico SPTMF", mode="lines+markers",
                             line=dict(color="#8C918F", width=1.5), marker=dict(size=6, color="#8C918F"),
                             customdata=h["t"] / t_per_teu,
                             hovertemplate="%{x}: %{y:,.0f} t · %{customdata:,.0f} TEU eq.<extra>Histórico</extra>"))
lib.style_fig(fig, 400)
for sc, (yrs, p50) in ends.items():
    lib.end_label(fig, yrs[-1], p50[-1], lib.cargo_units(p50[-1], reg), COL.get(sc, lib.GREY))
fig.update_layout(yaxis_title="t/año que entran en las islas", hovermode="x unified",
                  legend=dict(orientation="h", y=-0.18, x=0))
st.plotly_chart(fig, width="stretch")
yrs0 = ends[scs[0]][0]
rows = []
for sc, (yrs, p50) in ends.items():
    i35, iL = yrs.index(2035), len(yrs) - 1
    rows.append({"Escenario": lib.SCENARIO_LABEL.get(sc, sc),
                 "2025 (t)": p50[0], "2025 (TEU eq.)": lib.teu_equivalent(p50[0], reg),
                 "2035 (t)": p50[i35], "2035 (TEU eq.)": lib.teu_equivalent(p50[i35], reg),
                 f"{yrs[iL]} (t)": p50[iL], f"{yrs[iL]} (TEU eq.)": lib.teu_equivalent(p50[iL], reg),
                 "Crecimiento anual": f"{(p50[iL] / p50[0]) ** (1 / iL) - 1:.1%}".replace(".", ",")})
lib.grid(lib.table(pd.DataFrame(rows), {"2025 (t)": 0, "2025 (TEU eq.)": 0, "2035 (t)": 0, "2035 (TEU eq.)": 0,
                                         f"{yrs0[-1]} (t)": 0, f"{yrs0[-1]} (TEU eq.)": 0}))
st.markdown('<div class="gls-note">Carga = (residentes + turistas equivalentes) × consumo por habitante de 2025. '
            f"TEU equivalentes = toneladas ÷ {lib.fmt(t_per_teu, 1)} t/TEU, ratio medio histórico de toda la cadena logística. "
            "Los escenarios se diferencian por el crecimiento del turismo; valor central (P50) de 1.000 simulaciones.</div>",
            unsafe_allow_html=True)

# ---------------------------------------------------------------- alternativas
lib.label("Las seis alternativas de inversión")
a = tb.alternatives
VES = {"multiproposito": "Multipropósito", "roro": "RoRo", "lolo": "LoLo"}
tiles = []
for n, g in a.groupby("alternativa", sort=True):
    mp = g[g["buque"] == "multiproposito"].iloc[0]
    viable = [VES[v] for v, cid in zip(g["buque"], g["config_id"]) if cid in tb.menu_ids]
    title = mp["label"].split(" · ")[0]
    desc = mp["description"].split(". ")[0].rstrip(".") + "."
    tiles.append(f'<div class="alt"><div class="n">{n}</div><b>{title}</b>{desc}'
                 f'<div class="ves">Buque: {" · ".join(viable)}</div></div>')
st.markdown('<div class="alts">' + "".join(tiles) + "</div>", unsafe_allow_html=True)
st.markdown(f'<div class="gls-note">Cada alternativa se combina con el tipo de buque (multipropósito, RoRo o LoLo): '
            f"{len(tb.menu_ids)} combinaciones viables. RoRo y LoLo necesitan muelle o rampa, no pueden transbordar en fondeo.</div>",
            unsafe_allow_html=True)

# ---------------------------------------------------------------- método
lib.label("Cómo trabaja el modelo")
advanced = st.session_state.get("modo") == "Avanzado"
st.markdown("""<div class="flow">
  <div><b>1 · Demanda</b>Carga por isla, tipo y mes hasta el final de la concesión, con miles de simulaciones</div>
  <div><b>2 · Red</b>Terminales, buques, hub y muelles de cada alternativa; comprueba que sea viable</div>
  <div><b>3 · Operación</b>Simula un año de escalas, descargas y camiones: plazos, frecuencia y flota</div>
  <div><b>4 · Costes</b>Inversión y costes de operación de cada alternativa</div>
</div>""", unsafe_allow_html=True)
