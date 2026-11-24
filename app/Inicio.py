"""Dashboard del modelo logístico de Galápagos.  Uso: streamlit run app/Inicio.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import streamlit as st

st.set_page_config(page_title="Modelo logístico · Galápagos", page_icon=str(HERE / "assets" / "logos" / "alg.png"),
                   layout="wide")
nav = st.navigation([
    st.Page(str(HERE / "vistas" / "variables.py"), title="Variables del modelo", default=True),
    st.Page(str(HERE / "vistas" / "demanda.py"), title="B1 · Demanda"),
    st.Page(str(HERE / "vistas" / "red.py"), title="B2 · Red logística"),
    st.Page(str(HERE / "vistas" / "operacion.py"), title="B3 · Operación"),
    st.Page(str(HERE / "vistas" / "resumen.py"), title="Resumen · visor del sistema"),
    st.Page(str(HERE / "vistas" / "validacion.py"), title="Validación"),
])
nav.run()
