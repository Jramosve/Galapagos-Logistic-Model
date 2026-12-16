"""Integración: las páginas del dashboard se ejecutan sin errores y la conciliación con el Excel reproduce sus resultados."""
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("page", ["Inicio.py", "vistas/tu_escenario.py", "vistas/disclaimer.py", "vistas/variables.py", "vistas/demanda.py", "vistas/red.py", "vistas/operacion.py"])
def test_pages_run(page):
    st = pytest.importorskip("streamlit.testing.v1")
    at = st.AppTest.from_file(str(APP / page), default_timeout=120).run()
    assert not at.exception, [e.message for e in at.exception]


def test_excel_replica_matches_saved_results():
    from gls.checks import excel_reconciliation as rx

    if not rx.DEFAULT.exists():
        pytest.skip("Excel del equipo no disponible (data/raw no se versiona)")
    x = rx.read_excel()
    for sc in rx.SCENARIOS:
        rep = rx.simulate(x, sc, rx.Method())
        saved = x.results[sc]
        for y in (2030, 2045):
            assert rep.loc[y, "P50"] == pytest.approx(saved.loc[y, "P50"], rel=0.01)
