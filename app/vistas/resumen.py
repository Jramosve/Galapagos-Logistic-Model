import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import streamlit as st

import lib

lib.header("Modelo logístico del sistema de abastecimiento",
           "ALG – Durán y Osorio para CAF y el MIT · Bloque 1, prefactibilidad y comparador. El modelo se ejecuta en vivo.")

st.markdown("Herramienta de trabajo para validar la cadena antes de incorporar costes, finanzas y medio ambiente: "
            "que la demanda esté bien calibrada y sea explicable, y que cada alternativa logística sea coherente con ella.")

st.subheader("Estado de los bloques")
lib.grid(pd.DataFrame([
    ("B1", "Demanda", "Operativo", "Población estática × consumo por habitante; Monte Carlo de 1.000 simulaciones"),
    ("B2", "Alternativas y red", "Operativo", "Motor de configuración, compatibilidad, rutas, escalas, flota y transbordo"),
    ("B3", "Operación", "Operativo", "Simulación de eventos (SimPy): calendario, colas, esperas, extremo a extremo; comparador calibrado"),
    ("B4", "CapEx y OpEx", "Pendiente", "Costes paramétricos y fijos por alternativa"),
    ("B5", "Finanzas", "Pendiente", "Tarifa de equilibrio, DSCR, lente sistema y lente APP"),
    ("B6", "Ambiental", "Pendiente", "Emisiones, huella, bioseguridad"),
    ("B7", "Decisión", "Pendiente", "Percentiles y comparación de alternativas"),
], columns=["Bloque", "Contenido", "Estado", "Alcance"]), hide_index=True, width="stretch")

st.subheader("Contenido")
st.markdown("""
- **B1 · Demanda.** Escenario de turistas y número de simulaciones; abanico P10–P90 frente al histórico SPTMF;
  población estática, consumo por habitante, reparto por isla y por categoría; calibración con 2025 (87.563 t).
- **B2 · Red logística.** Alternativa predefinida o combinación propia de decisiones. Viabilidad, mapa satelital
  con las derrotas, detalle de cada isla (fondeadero, muelle, patios), escalas, rotación, flota y gabarras.
- **B3 · Operación.** Simulación de un año por cada simulación de demanda: flota en el tiempo, plazos de extremo a
  extremo por isla, intervalos frente a la autonomía y calibración del comparador con los itinerarios SPTMF.
- **Validación.** Checks automáticos del modelo, conciliación con el Excel de demanda del equipo y datos pendientes.
""")
st.markdown('<div class="gls-note">Lo que no se conoce se muestra como «—» (NaN), nunca como cero. Cada cifra tiene fuente y estado '
            'en el registro <code>data/inputs/input_registry.csv</code>. Los supuestos de prueba del panel lateral no se guardan.</div>',
            unsafe_allow_html=True)
