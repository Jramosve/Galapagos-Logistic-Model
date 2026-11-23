"""Dashboard del modelo logístico de Galápagos.  Uso: streamlit run app/Inicio.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st

st.set_page_config(page_title="Modelo logístico Galápagos", page_icon="🐢", layout="wide")
import lib

lib.header("Modelo logístico del sistema de abastecimiento",
           "ALG – Durán y Osorio para CAF y MIT · Bloque 1: prefactibilidad y comparador. El modelo `gls` se ejecuta en vivo.")

st.markdown("Este dashboard sirve para **validar la cadena** antes de añadir costes, finanzas y medio ambiente: "
            "que la demanda esté bien calibrada y se entienda, y que cada alternativa logística sea coherente con ella.")

blocks = [("B1", "Demanda", True), ("B2", "Red logística", True), ("B3", "Operación (SimPy)", False),
          ("B4", "CapEx / OpEx", False), ("B5", "Finanzas", False), ("B6", "Ambiental", False), ("B7", "Decisión", False)]
cols = st.columns(7)
for c, (b, name, on) in zip(cols, blocks):
    colr = lib.BLUE if on else "#C9D6E3"
    c.markdown(f"<div style='border:1px solid #D6E6F5;border-top:5px solid {colr};border-radius:10px;padding:10px;text-align:center;"
               f"background:{'#FFFFFF' if on else '#F7FAFD'}'><div style='font-weight:800;color:{lib.NAVY};font-size:1.2rem'>{b}</div>"
               f"<div style='color:{lib.NAVY};font-size:.9rem'>{name}</div><div style='color:{lib.BLUE if on else lib.GREY};"
               f"font-size:.8rem;font-weight:600'>{'Activo' if on else 'Pendiente'}</div></div>", unsafe_allow_html=True)

st.subheader("Cómo usarlo")
c1, c2, c3 = st.columns(3)
with c1:
    lib.card("<b>📈 Demanda</b><br>Escenario de turistas y simulaciones. Abanico P10–P90, población estática, "
             "consumo por habitante, reparto por isla y categoría, calibración con 2025 (87.563 t, SPTMF).")
with c2:
    lib.card("<b>🚢 Red logística</b><br>Alternativa predefinida o combinación propia. Viabilidad, mapa satelital "
             "de los flujos, detalle de cada isla (fondeadero, muelle, patios), escalas, flota y gabarras.")
with c3:
    lib.card("<b>✅ Validación</b><br>Checks automáticos, calibración de la red con 2025, conciliación con el Excel "
             "de demanda del equipo y lista de datos pendientes.")
st.info("Regla del modelo: lo que no se conoce sale como «—» (NaN), nunca como cero. Cada cifra tiene fuente y estado en "
        "el registro `data/inputs/input_registry.csv`. Los «supuestos de prueba» del dashboard no se guardan.")
