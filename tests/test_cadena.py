"""Cadena logística ilustrativa del Resumen (app/cadena.py) y flota por defecto de cada alternativa (app/gestion.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src")]


@pytest.mark.parametrize("alt", ["1-MP", "2-MP", "3-RORO", "4-MP"])
def test_chain_panels(alt):
    import cadena
    import gestion
    import lib

    tb = lib.tables()
    sol = {"preset": alt, "cfg": tb.preset(alt), "family": tb.preset_family(alt), "tests": {}, "sc": "base", "name": alt}
    f = gestion.default_fleet(sol, 2035)[0]
    assert (f is None) == (alt == "1-MP")          # la operativa actual se queda con la flota de hoy
    sv = gestion.service(sol, f, 2035)
    panels = cadena.build(sv["plan"], sv["lines"], sv["reg"], sv["dem_y"], cadena.heavy_share(sv["cat_share"]), sol["cfg"],
                          gestion.line_label)
    assert panels
    islands = {m[0] for p in panels for m in p["milestones"]}
    assert islands == {"santa_cruz", "san_cristobal", "isabela", "floreana"}    # cada isla llega a su destino
    for p in panels:
        assert all(b >= a for _, a, b, _, _ in p["rows"])
    assert cadena.figure(panels).data


@pytest.mark.parametrize("alt", ["2-MP", "3-LOLO", "4-RORO"])
def test_default_fleet_simulates_every_line(alt):
    """Comparar alternativas: con la flota que dimensiona el modelo, todas las líneas se simulan (Javi 14/12/2026)."""
    import gestion
    import lib

    tb = lib.tables()
    sol = {"preset": alt, "cfg": tb.preset(alt), "family": tb.preset_family(alt), "tests": {}, "sc": "base", "name": alt}
    k = gestion.key_results(sol, gestion.default_fleet(sol, 2035)[0], 2035, n_sims=10)
    assert not k["lines_missing"]
    assert k["e2e_mean"] == k["e2e_mean"]


def test_line_labels():
    import gestion

    assert gestion.line_label("principal", {"hub": "baltra_multiproposito"}) == "Troncal a Baltra"
    assert gestion.line_label("feeder", {"hub": "ninguno", "ruta3": "feeder_desde_sc"}) == "Feeder desde San Cristóbal"
    assert gestion.line_label("principal", {"hub": "ninguno", "ruta3": "actual_paletizada"}) == "Rutas 1-2"
