"""Datos de diseño de las opciones: plantilla Excel y carga en el registro y el catálogo."""
import math
import shutil

import pandas as pd
import pytest

from gls.config.sources import design_data as dd


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    reg, cat = tmp_path / "input_registry.csv", tmp_path / "buques_tipo.csv"
    shutil.copy(dd.REGISTRY, reg)
    shutil.copy(dd.CATALOG, cat)
    monkeypatch.setattr(dd, "REGISTRY", reg)
    monkeypatch.setattr(dd, "CATALOG", cat)
    return tmp_path


def test_template_has_every_requested_row(tmp_path):
    out = dd.template(tmp_path / "t.xlsx")
    x = pd.read_excel(out, sheet_name="Datos de diseño")
    req = pd.read_csv(dd.REQUEST)
    assert len(x) == len(req) and set(x["Id del registro"]) == set(req["id"])
    assert x["valor"].isna().all()                           # la plantilla no trae valores: nada se rellena por defecto


def test_load_writes_registry_catalog_and_derived_barge_rate(sandbox):
    out = dd.template(sandbox / "t.xlsx")
    x = pd.read_excel(out, sheet_name="Datos de diseño", dtype=str)
    put = {"net.vessel.roro.capacity_t": ("3000", "2500", "3500"), "catalogo:isla_de_la_plata.capacity_t": ("4100", "", ""),
           "net.barge.gabarras_nuevas.capacity_containers": ("4", "", ""), "net.barge.gabarras_nuevas.sc_fondeo.count": ("2", "", ""),
           "ops.barge.gabarras_nuevas.cycle_hours": ("0.75", "", "")}
    for pid, (v, lo, hi) in put.items():
        m = x["Id del registro"] == pid
        x.loc[m, ["valor", "rango bajo", "rango alto", "fuente del dato", "tipo de dato"]] = [v, lo, hi, "ALG (prueba)", "estimado"]
    with pd.ExcelWriter(sandbox / "f.xlsx") as xw:
        x.to_excel(xw, sheet_name="Datos de diseño", index=False)
    log = dd.load(sandbox / "f.xlsx")
    reg = pd.read_csv(dd.REGISTRY, dtype=str, keep_default_na=False).set_index("id")
    assert reg.loc["net.vessel.roro.capacity_t", "base"] == "3000" and reg.loc["net.vessel.roro.capacity_t", "distribution"] == "triangular"
    assert reg.loc["net.vessel.roro.capacity_t", "status"] == "estimado"
    cat = pd.read_csv(dd.CATALOG, dtype=str, keep_default_na=False).set_index("id")
    assert cat.loc["isla_de_la_plata", "capacity_t"] == "4100"
    sc = "ops.prod.principal.sc_fondeo.offshore_optimizado.t_per_day"           # calculado con las gabarras nuevas
    assert sc in reg.index and reg.loc[sc, "status"] == "estimado" and float(reg.loc[sc, "base"]) > 0
    assert "ops.prod.principal.itabaca_fondeo.offshore_optimizado.t_per_day" not in reg.index   # sin nº de gabarras: no se inventa
    assert any("calculado" in line for line in log)
