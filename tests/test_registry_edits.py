"""Cambios de datos del dashboard → código base (registro CSV y hoja «parametros» del libro de demanda)."""
import shutil

import pandas as pd
import pytest
from openpyxl import load_workbook

from gls.config.sources import registry_edits as re_


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    reg, wb = tmp_path / "input_registry.csv", tmp_path / "demand_parameters.xlsx"
    shutil.copy(re_.REGISTRY, reg)
    shutil.copy(re_.WORKBOOK, wb)
    monkeypatch.setattr(re_, "REGISTRY", reg)
    monkeypatch.setattr(re_, "WORKBOOK", wb)
    return tmp_path


def test_changes_reach_registry_and_workbook(sandbox):
    wb_id = load_workbook(re_.WORKBOOK)["parametros"]["A2"].value              # primer id de la hoja «parametros»
    rows = [{"id": "ops.contour.max_headway_days", "base (nuevo)": 7.0, "source (nuevo)": "Cliente (prueba)"},
            {"id": "ops.design.max_load_factor", "low (nuevo)": 0.8, "high (nuevo)": 0.9},
            {"id": wb_id, "base (nuevo)": 0.123},
            {"id": "dem.season.cemento.ene", "base (nuevo)": 1.1}]
    with pd.ExcelWriter(sandbox / "c.xlsx") as xw:
        pd.DataFrame(rows).to_excel(xw, sheet_name="Cambios", index=False)
    log = re_.load(sandbox / "c.xlsx")
    reg = pd.read_csv(re_.REGISTRY, dtype=str, keep_default_na=False).set_index("id")
    assert reg.loc["ops.contour.max_headway_days", "base"] == "7" and reg.loc["ops.contour.max_headway_days", "source"] == "Cliente (prueba)"
    assert reg.loc["ops.design.max_load_factor", "distribution"] == "triangular"
    ws = load_workbook(re_.WORKBOOK)["parametros"]
    assert ws["A2"].value == wb_id and any(c.value == 0.123 for c in ws[2])
    assert any(line.startswith("A MANO · dem.season.cemento.ene") for line in log)   # otra hoja: se avisa, no se inventa
    assert re_.REGISTRY.read_bytes().count(b"\r\n") > 100                          # mismo formato de fin de línea
