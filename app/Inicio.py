"""Dashboard del modelo logístico de Galápagos.  Uso: python dashboard.py (o streamlit run app/Inicio.py)

Dos modos:
- Estándar (CAF, MIT, decisores): organizado por las decisiones del cliente.
- Avanzado (equipo técnico): añade las páginas de cada bloque del modelo (B1, B2, B3, B4).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import streamlit as st

st.set_page_config(page_title="Modelo logístico · Galápagos", page_icon=str(HERE / "assets" / "logos" / "alg.png"),
                   layout="wide")
V = HERE / "vistas"
# Marca del menú lateral (texto blanco sobre el azul petróleo) e icono para el menú plegado
st.logo(str(HERE / "assets" / "logos" / "marca_menu.png"), icon_image=str(HERE / "assets" / "logos" / "marca_icono.png"), size="large")
st.session_state.setdefault("modo", "Estándar")
st.sidebar.radio("Vista", ["Estándar", "Avanzado"], key="modo",
                 help="Estándar: lo que necesita el cliente para decidir. Avanzado: además, los parámetros y el detalle de cada bloque.")
pages = {
    "Presentación": [
        st.Page(str(V / "portada.py"), icon=":material/home:", title="Portada", default=True),
        st.Page(str(V / "contexto.py"), icon=":material/flag:", title="Objetivo y contexto"),
        st.Page(str(V / "disclaimer.py"), icon=":material/gavel:", title="Disclaimer"),
    ],
    "Resultados": [
        st.Page(str(V / "tu_escenario.py"), icon=":material/explore:", title="Tu escenario"),
        st.Page(str(V / "cliente_resumen.py"), icon=":material/bar_chart:", title="1 · Resumen"),
        st.Page(str(V / "cliente_escenarios.py"), icon=":material/tune:", title="2 · Configurar escenario"),
        st.Page(str(V / "cliente_comparar.py"), icon=":material/compare_arrows:", title="3 · Comparar alternativas"),
    ],
    "El modelo en detalle": [
        st.Page(str(V / "resumen.py"), icon=":material/directions_boat:", title="4 · Simulador"),
        st.Page(str(V / "variables.py"), icon=":material/database:", title="5 · Datos y fuentes"),
        st.Page(str(V / "validacion.py"), icon=":material/download:", title="6 · Validación y exportación" if st.session_state["modo"] == "Avanzado" else "6 · Exportar resultados"),
    ],
}
if st.session_state["modo"] == "Avanzado":
    pages["Modo técnico"] = [
        st.Page(str(V / "demanda.py"), icon=":material/trending_up:", title="B1 · Demanda"),
        st.Page(str(V / "red.py"), icon=":material/hub:", title="B2 · Red logística"),
        st.Page(str(V / "operacion.py"), icon=":material/schedule:", title="B3 · Operación"),
        st.Page(str(V / "costes.py"), icon=":material/payments:", title="B4 · Costes"),
    ]
# «Tu escenario» es una página previa (se entra desde la portada): no sale en el menú (Javi 15/12/2026)
st.markdown('<style>[data-testid="stSidebarNav"] li:has(a[href$="/tu_escenario"]) {display:none !important;}</style>',
            unsafe_allow_html=True)
st.navigation(pages).run()
