"""Disclaimer (Javi, 16/12/2026). Página vacía a propósito: el texto lo redactan los abogados.

Para rellenarla, escribir el texto en DISCLAIMER (Markdown). Mientras esté vacío, la página solo muestra la cabecera.
"""
import lib
import streamlit as st

DISCLAIMER = ""

lib.header("Disclaimer", page="disclaimer")
if DISCLAIMER.strip():
    st.markdown(DISCLAIMER)
