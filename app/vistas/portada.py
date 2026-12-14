"""Portada: presentación visual del modelo, tipo página web (Javi 14/12/2026)."""
import lib
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gls.config.scenario import load_scenario

lib.header("", "")
reg = load_scenario("base").resolved_registry()
tb = lib.tables()
nodes = pd.read_csv(tb.path / "nodes.csv").set_index("id")
cargo = reg.get("dem.cargo.in.2025.total")
res = reg.get("dem.pop.res.total")
vis = reg.get("dem.visitors.total.2025")
end_year = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
alts = tb.alternatives
n_alt = alts["alternativa"].nunique()
n_cases = len(tb.menu_ids)
dist = reg.get("net.dist.caraguay.sc_fondeo.nm")

st.markdown(f"""
<style>
  .hero {{background: linear-gradient(120deg, {lib.NAVY} 0%, #0B4F8A 55%, {lib.TEAL} 100%); border-radius: 14px;
          padding: 46px 44px 40px 44px; color: #FFFFFF; margin: -6px 0 26px 0;}}
  .hero .kicker {{font-size: .78rem; letter-spacing: 2px; text-transform: uppercase; opacity: .8;}}
  .hero h1 {{color:#FFFFFF; font-size: 2.5rem; line-height: 1.12; margin: 10px 0 12px 0; font-weight: 700; padding:0;}}
  .hero p {{font-size: 1.05rem; max-width: 760px; color: #FFFFFF !important; opacity: .92; margin: 0;}}
  .hero .kicker {{color: #FFFFFF !important;}}
  .kpis {{display:grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap: 14px; margin: 0 0 30px 0;}}
  .kpi {{border-top: 3px solid {lib.BLUE}; background:#F7FAFD; border-radius: 0 0 8px 8px; padding: 14px 14px 12px 14px;}}
  .kpi b {{display:block; font-size: 1.75rem; color: {lib.NAVY}; font-weight: 700; line-height: 1.1;}}
  .kpi span {{font-size: .8rem; color: #4A5A6E;}}
  .sec {{font-size: .74rem; letter-spacing: 1.4px; text-transform: uppercase; color: #6B7B8F; margin: 8px 0 10px 0;}}
  .tiles {{display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 16px; margin-bottom: 8px;}}
  .tile {{border: 1px solid #DCE3EB; border-radius: 10px; padding: 18px 18px 14px 18px; min-height: 150px;}}
  .tile .n {{font-size: 1.6rem; color: {lib.BLUE}; font-weight: 700;}}
  .tile h4 {{margin: 4px 0 6px 0; color: {lib.NAVY}; font-size: 1.02rem;}}
  .tile p {{font-size: .86rem; color: #4A5A6E; margin: 0;}}
  @media (max-width: 900px) {{ .kpis {{grid-template-columns: repeat(2, minmax(0,1fr));}} .tiles {{grid-template-columns: 1fr;}} }}
</style>
<div class="hero">
  <div class="kicker">APP · Sistema logístico de abastecimiento de Galápagos</div>
  <h1>Cómo abastecer las islas de forma fiable,<br>eficiente y segura hasta {end_year}</h1>
  <p>Modelo de alternativas de ALG para la CAF y el Ministerio de Infraestructura y Transporte: cuánta carga llegará a
  cada isla, qué terminales, buques y rutas hacen falta y qué nivel de servicio ofrece cada alternativa.</p>
</div>
<div class="kpis">
  <div class="kpi"><b>{lib.fmt(cargo)} t</b><span>carga que entró en Galápagos en 2025</span></div>
  <div class="kpi"><b>{lib.fmt(res)}</b><span>residentes en 2025</span></div>
  <div class="kpi"><b>{lib.fmt(vis)}</b><span>visitantes en 2025</span></div>
  <div class="kpi"><b>{lib.fmt(dist)} mn</b><span>de Guayaquil a San Cristóbal por mar</span></div>
  <div class="kpi"><b>{n_alt} · {n_cases}</b><span>alternativas de inversión · combinaciones viables con el tipo de buque</span></div>
</div>
""", unsafe_allow_html=True)

c1, c2 = st.columns([3, 2], gap="large", vertical_alignment="center")
with c1:
    st.markdown('<div class="sec">La cadena de abastecimiento</div>', unsafe_allow_html=True)
    ports = {"puertogal": "Guayaquil (PuertoGal)", "sc_muelle": "San Cristóbal", "puerto_ayora": "Santa Cruz",
             "puerto_villamil": "Isabela", "puerto_velasco_ibarra": "Floreana", "baltra_hub": "Baltra"}
    p = nodes.loc[list(ports)]
    fig = go.Figure()
    o = p.loc["puertogal"]
    for k in ("sc_muelle", "puerto_ayora", "puerto_villamil", "puerto_velasco_ibarra"):
        d = p.loc[k]
        fig.add_trace(go.Scattergeo(lon=[o.lon, d.lon], lat=[o.lat, d.lat], mode="lines", hoverinfo="skip", showlegend=False,
                                    line=dict(width=1.6, color="rgba(0,112,192,0.55)")))
    color = [lib.NAVY] + [lib.ISLAND_COLOR[i] for i in ("san_cristobal", "santa_cruz", "isabela", "floreana")] + [lib.TEAL]
    fig.add_trace(go.Scattergeo(lon=p.lon, lat=p.lat, text=list(ports.values()), mode="markers+text", showlegend=False,
                                textposition=["middle left", "bottom center", "top center", "top left", "bottom center", "top center"],
                                marker=dict(size=[14, 11, 11, 11, 9, 8], color=color, line=dict(color="white", width=1.5)),
                                textfont=dict(size=12, color=lib.NAVY), hovertemplate="%{text}<extra></extra>"))
    fig.update_geos(projection_type="mercator", lonaxis_range=[-92.2, -78.6], lataxis_range=[-4.2, 1.6], showland=True,
                    landcolor="#EEF2F6", showocean=True, oceancolor="#FFFFFF", showcountries=True, countrycolor="#C9D3DE",
                    showcoastlines=True, coastlinecolor="#B8C4D2", showframe=False)
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
with c2:
    st.markdown('<div class="sec">Qué responde el modelo</div>', unsafe_allow_html=True)
    st.markdown(f"""
<div style="font-size:.95rem;color:#26364A;line-height:1.6">
<p><b>Toda la carga llega por mar desde Guayaquil.</b> Hoy los buques fondean frente a San Cristóbal y Santa Cruz y
descargan con gabarras; Isabela y Floreana se atienden con una ruta aparte.</p>
<p>El modelo proyecta la demanda de cada isla hasta {end_year}, construye cada alternativa de red (terminal en Guayaquil,
buque, hub y muelles en las islas) y simula su operación para medir plazos, frecuencia y flota necesaria.</p>
</div>""", unsafe_allow_html=True)

st.markdown('<div class="sec" style="margin-top:18px">Recorrido de la presentación</div>', unsafe_allow_html=True)
st.markdown("""
<div class="tiles">
  <div class="tile"><div class="n">01</div><h4>Objetivo y contexto</h4>
    <p>El encargo, la situación actual del abastecimiento, la demanda en tres escenarios y las seis alternativas.</p></div>
  <div class="tile"><div class="n">02</div><h4>Resultados por alternativa</h4>
    <p>Resumen de la alternativa elegida y comparación de las combinaciones viables: flota, plazos y nivel de servicio.</p></div>
  <div class="tile"><div class="n">03</div><h4>El modelo en detalle</h4>
    <p>Simulador de un año de operación, datos y fuentes, y el detalle técnico de cada bloque.</p></div>
</div>""", unsafe_allow_html=True)
c = st.columns(3)
c[0].page_link("vistas/contexto.py", label="Ver objetivo y contexto →")
c[1].page_link("vistas/cliente_resumen.py", label="Ver resultados →")
c[2].page_link("vistas/resumen.py", label="Abrir el simulador →")
