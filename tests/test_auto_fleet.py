"""Flota automática del modo estándar (app/gestion.auto_fleet)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


@pytest.mark.parametrize("buques,criterio", [("nuevos", "escalas"), ("nuevos", "servicio"), ("actuales", "escalas")])
def test_auto_fleet_runs(buques, criterio):
    import gestion
    import lib
    tb = lib.tables()
    sol = {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": tb.preset_family("1-MP"), "tests": {}, "changed": [], "sc": "base"}
    flota, rows = gestion.auto_fleet(sol, 2035, 50, buques, criterio, 7.0, 14.0, 9.12)
    assert rows and flota["key"] == tuple(sorted(sol["cfg"].items()))
    if buques == "nuevos":                       # un buque nuevo dimensionado a la carga siempre cumple la capacidad
        assert all(r["Estado"] == "cumple" for r in rows)
        assert flota["lines"]
    if criterio == "escalas":
        assert rows[0]["Frecuencia (días)"] == pytest.approx(7.0)
