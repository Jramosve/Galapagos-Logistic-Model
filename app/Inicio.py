"""Dashboard del modelo logístico de Galápagos.  Uso: streamlit run app/Inicio.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st

st.set_page_config(page_title="Modelo logístico Galápagos", page_icon="⚓", layout="wide")

st.title("Modelo logístico del sistema de abastecimiento de Galápagos")
st.caption("ALG – Durán y Osorio · APP Galápagos · Bloque 1 (prefactibilidad). Uso interno.")

st.markdown("""
Este dashboard ejecuta el modelo `gls` en vivo. Sirve para **validar la cadena** antes de añadir costes,
finanzas y medio ambiente. Primero, que la demanda está bien calibrada y se entiende. Después, que cada
alternativa logística es coherente con esa demanda.
""")

c = st.columns(7)
blocks = [("B1", "Demanda", "Activo"), ("B2", "Red logística", "Activo"), ("B3", "Operación (SimPy)", "Pendiente"),
          ("B4", "CapEx / OpEx", "Pendiente"), ("B5", "Finanzas", "Pendiente"), ("B6", "Ambiental", "Pendiente"),
          ("B7", "Decisión", "Pendiente")]
for col, (b, name, state) in zip(c, blocks):
    col.metric(b, name, state, delta_color="normal" if state == "Activo" else "off")

st.subheader("Cómo usarlo")
st.markdown("""
1. **Demanda**: elige el escenario de turistas y el número de simulaciones. Muestra el abanico P10–P90, la
   población estática, el reparto por isla y la calibración con 2025 (87.563 t, SPTMF).
2. **Red logística**: elige una alternativa predefinida o compón la tuya decisión a decisión. Muestra si es
   viable, las rutas, los flujos por enlace, las escalas, la flota y las gabarras. Los datos que faltan
   salen como "—" y aparecen en la lista de pendientes. Puedes probar valores en "Supuestos de prueba";
   no se guardan.
3. **Validación**: checks automáticos del modelo, calibración de la red con 2025 y conciliación con el
   Excel de demanda del equipo.
""")
st.info("Regla del modelo: lo que no se conoce es NaN (—), nunca cero. Las cifras llevan fuente y estado en el "
        "registro `data/inputs/input_registry.csv`.")
