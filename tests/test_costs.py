"""B4 Costes: activación de la estructura, cálculo con costes unitarios de prueba y contrato."""
import numpy as np
import pytest

from gls.config.network_tables import load_network_tables
from gls.costs.structure import active_items, eval_when, requirement


@pytest.fixture(scope="module")
def tb():
    return load_network_tables()


def test_eval_when():
    assert eval_when("guayaquil=G1|G2", {"guayaquil": "G2"})
    assert not eval_when("guayaquil=G1|G2", {"guayaquil": "G0"})
    assert eval_when("a=x || b=y", {"a": "z", "b": "y"})


def test_requirement_tokens():
    caps = {"sc_muelle": {"rampa_roro"}}
    assert requirement("rampa_roro", "sc", "sc_muelle", caps, {})[0]
    assert not requirement("grua_lolo", "sc", "sc_muelle", caps, {})[0]
    assert requirement("mejora_muelle|guayaquil=G3", "caraguay", "caraguay", {}, {"guayaquil": "G3"})[0]
    ok, why = requirement("por decidir", "sc", "sc_muelle", caps, {})
    assert not ok and why == "por decidir"


def test_comparator_has_no_capex(tb):
    cx, _, _ = active_items(tb, tb.preset("A"))
    assert len(cx) == 0                                  # sin inversión: tampoco costes indirectos


def test_no_investment_in_isabela_floreana(tb):
    for k in tb.preset_ids:
        cx, _, _ = active_items(tb, tb.preset(k))
        assert not set(cx.get("site", [])) & {"isa", "flo"}


def test_roro_ramp_only_with_ramp(tb):
    cfg = tb.preset("B")
    cx, _, _ = active_items(tb, cfg)
    has_ramp = "CX021" in set(cx["id"])
    assert has_ramp == any("rampa_roro" in str(tb.option(d, o).get("provides", "")) for d, o in cfg.items()
                           if (d, o) in tb._options)


@pytest.fixture(scope="module")
def run_b():
    from gls import orchestrator
    from gls.config.scenario import load_scenario
    sc = load_scenario("base")
    sc.simulation.n_sims = 20
    sc.alternatives = ["A", "B"]
    return orchestrator.run(sc)


def test_costframe_contract(run_b):
    for a, cf in run_b.costs.items():
        assert cf.validate() == []
        assert cf.values.shape == (len(cf.sims), len(cf.years), len(cf.lines))
        pend = cf.lines["status"] == "pendiente"
        assert np.isnan(cf.values[:, :, pend.to_numpy()]).any() or not pend.any()   # lo pendiente es NaN, no cero


def test_drayage_cost_in_comparator(run_b):
    cf = run_b.costs["A"]
    i = cf.lines.index[cf.lines["item"] == "OX017"][0]
    y = cf.years.index(2027)
    v = cf.values[:, y, i]
    assert np.all(v > 0)                                 # el comparador portea toda la carga a Caraguay


def test_totals_with_test_unit_costs():
    """Con costes unitarios de prueba en todas las líneas, el total es finito y la lente de sistema excluye transferencias."""
    from gls import orchestrator
    from gls.config.scenario import load_scenario
    from gls.config.sources.cost_inputs import request
    sc = load_scenario("base")
    sc.simulation.n_sims = 10
    sc.alternatives = ["B"]
    reg = sc.resolved_registry()
    ov = {i: 1.0 for i in request()["id"] if i.startswith(("cost.", "net.life", "ops.yard", "ops.fuel"))}
    ov.update({"net.life.quay.years": 50, "net.life.equipment.years": 15, "cost.mc.seed": 1, "ops.yard.max_utilization": 0.7})
    ov.update({k: 0.1 for k in ov if k.startswith("cost.capex.CX0") and k[11:16] in ("CX069", "CX070", "CX072", "CX075", "CX076")})
    reg2 = reg.with_overrides({k: v for k, v in ov.items() if k in reg})
    import gls.config.scenario as S
    orig = S.Scenario.resolved_registry
    S.Scenario.resolved_registry = lambda self: _with_new(reg2, ov)
    try:
        r = orchestrator.run(sc)
    finally:
        S.Scenario.resolved_registry = orig
    cf = r.costs["B"]
    real = cf.total(lens="sistema", status="ok")
    allv = cf.total(lens="actor", status="ok")
    y = cf.years.index(2030)
    assert np.all(np.isfinite(allv[:, y])) and np.all(allv[:, y] > 0)
    assert np.all(real[:, y] < allv[:, y])                  # el canon y las tasas son transferencias
    assert np.isnan(cf.total(lens="actor")[:, y]).all()     # con líneas pendientes el total completo es NaN, no un número
    capex = cf.total(kind="capex", status="ok")
    assert capex[:, cf.years.index(2026)].min() > 0          # inversión inicial en el año anterior a la operación


def _with_new(reg, ov):
    from gls.config.registry import Param, Registry
    params = list(reg.params)
    have = {p.id for p in params}
    params += [Param(id=k, base=v, distribution="fixed") for k, v in ov.items() if k not in have]
    return Registry(params)


def test_unit_cost_request_and_load(tmp_path, monkeypatch):
    import shutil

    import pandas as pd

    from gls.config.sources import cost_inputs as ci
    reg = tmp_path / "input_registry.csv"
    shutil.copy(ci.REGISTRY, reg)
    monkeypatch.setattr(ci, "REGISTRY", reg)
    out = ci.template(tmp_path / "b4.xlsx")
    req = ci.request()
    assert req["id"].is_unique
    assert {"cost.opex.OX034", "ops.fuel.sea_t_per_day", "net.life.quay.years"} <= set(req["id"])
    x = pd.read_excel(out, sheet_name=None)
    o = x["OpEx"].astype(object)
    o.loc[o["id"] == "cost.opex.OX034", ["valor", "rango bajo", "rango alto", "tipo de dato"]] = [650, 600, 700, "estimado"]
    x["OpEx"] = o
    with pd.ExcelWriter(out) as xw:
        for k, v in x.items():
            v.to_excel(xw, sheet_name=k, index=False)
    log = ci.load(out)
    assert log == ["cost.opex.OX034 = 650"]
    r = pd.read_csv(reg, dtype=str, keep_default_na=False).set_index("id").loc["cost.opex.OX034"]
    assert (r["base"], r["distribution"], r["status"]) == ("650", "triangular", "estimado")
    assert b"\r\n" in reg.read_bytes()


def test_offshore_lines_only_with_offshore_operation(tb):
    _, ox_b, _ = active_items(tb, tb.preset("B"))            # rampas RoRo: sin gabarras
    _, ox_a, _ = active_items(tb, tb.preset("A"))
    assert "OX049" not in set(ox_b["id"]) and "OX049" in set(ox_a["id"])
    _, ox_c, _ = active_items(tb, tb.preset("C1"))
    assert "OX064" in set(ox_c["id"]) and "OX064" not in set(ox_a["id"])
