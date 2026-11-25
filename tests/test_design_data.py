"""Datos de diseño de las opciones: plantilla Excel y carga en el registro y el catálogo."""
import math
import shutil

import pandas as pd
import pytest

from gls.config.sources import design_data as dd


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    reg, cat = tmp_path / "input_registry.csv", tmp_path / "buques_tipo.csv"
    # registro de prueba sin los datos de diseño que se cargan (la prueba no depende de lo que ya haya cargado ALG)
    req = set(pd.read_csv(dd.REQUEST)["id"])
    lines = dd.REGISTRY.read_text(encoding="utf-8").split("\r\n")
    reg.write_text("\r\n".join(l for l in lines if l.split(",", 1)[0] not in req), encoding="utf-8", newline="")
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
    put = {"ops.loadprod.principal.gye_terminal_nueva.G1.t_per_day": ("3000", "2500", "3500"),
           "net.barge.gabarras_nuevas.capacity_containers": ("4", "", ""), "net.barge.gabarras_nuevas.sc_fondeo.count": ("2", "", ""),
           "ops.barge.gabarras_nuevas.cycle_hours": ("0.75", "", "")}
    for pid, (v, lo, hi) in put.items():
        m = x["Id del registro"] == pid
        x.loc[m, ["valor", "rango bajo", "rango alto", "fuente del dato", "tipo de dato"]] = [v, lo, hi, "ALG (prueba)", "estimado"]
    cand = pd.read_excel(out, sheet_name="Buques candidatos", dtype=str).fillna("")
    cand.loc[cand["Id"] == "isla_de_la_plata", "Capacidad (t)"] = "4100"
    i = cand.index[(cand["Tipo"] == "roro") & (cand["Nombre"] == "")][0]
    cand.loc[i, ["Nombre", "Capacidad (t)", "Velocidad (nudos)", "Calado (m)"]] = ["RoRo 120 m", "3500", "14", "6.2"]
    with pd.ExcelWriter(sandbox / "f.xlsx") as xw:
        x.to_excel(xw, sheet_name="Datos de diseño", index=False)
        cand.to_excel(xw, sheet_name="Buques candidatos", index=False)
    log = dd.load(sandbox / "f.xlsx")
    reg = pd.read_csv(dd.REGISTRY, dtype=str, keep_default_na=False).set_index("id")
    lp = "ops.loadprod.principal.gye_terminal_nueva.G1.t_per_day"
    assert reg.loc[lp, "base"] == "3000" and reg.loc[lp, "distribution"] == "triangular" and reg.loc[lp, "status"] == "estimado"
    cat = pd.read_csv(dd.CATALOG, dtype=str, keep_default_na=False).set_index("id")
    assert cat.loc["isla_de_la_plata", "capacity_t"] == "4100"
    assert cat.loc["roro_120_m", "type"] == "roro" and cat.loc["roro_120_m", "draft_m"] == "6.2"           # candidato nuevo
    sc = "ops.prod.principal.sc_fondeo.offshore_optimizado.t_per_day"           # calculado con las gabarras nuevas
    assert sc in reg.index and reg.loc[sc, "status"] == "estimado" and float(reg.loc[sc, "base"]) > 0
    assert "ops.prod.principal.itabaca_fondeo.offshore_optimizado.t_per_day" not in reg.index   # sin nº de gabarras: no se inventa
    assert any("calculado" in line for line in log)
