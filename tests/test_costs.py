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
    assert requirement("mejora_muelle", "sc", "sc_muelle", {}, {"infra_sc": "mejora_muelle"})[0]
    assert not requirement("mejora_muelle", "sc", "sc_muelle", {}, {"infra_sc": "muelle_grua"})[0]
    ok, why = requirement("por decidir", "sc", "sc_muelle", caps, {})
    assert not ok and why == "por decidir"


def test_comparator_only_common_quay_upgrade(tb):
    """La operativa actual solo lleva la mejora de los muelles actuales, común a todas las alternativas (Javi 16/12/2026)."""
    cx, _, _ = active_items(tb, tb.preset("1-MP"))
    assert set(cx["id"]) - {"CX072", "CX076"} == {"CX019"}
    assert set(cx.loc[cx["id"] == "CX019", "site"]) == {"sc_actual", "sz_actual"}
    for k in tb.menu_ids:                                # en todas; muelle nuevo solo en PuertoGal y Baltra
        c, _, _ = active_items(tb, tb.preset(k))
        assert {"sc_actual", "sz_actual"} <= set(c.loc[c["id"] == "CX019", "site"])
        assert set(c.loc[c["id"] == "CX017", "site"]) <= {"gye_nueva", "hub"}


def test_no_investment_in_isabela_floreana(tb):
    for k in tb.preset_ids:
        cx, _, _ = active_items(tb, tb.preset(k))
        assert not set(cx.get("site", [])) & {"isa", "flo"}


def test_roro_ramp_only_with_ramp(tb):
    cfg = tb.preset("4-RORO")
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
    sc.alternatives = ["1-MP", "4-RORO"]
    return orchestrator.run(sc)


def test_costframe_contract(run_b):
    for a, cf in run_b.costs.items():
        assert cf.validate() == []
        assert cf.values.shape == (len(cf.sims), len(cf.years), len(cf.lines))
        pend = cf.lines["status"] == "pendiente"
        assert np.isnan(cf.values[:, :, pend.to_numpy()]).any() or not pend.any()   # lo pendiente es NaN, no cero


def test_drayage_cost_in_comparator(run_b):
    cf = run_b.costs["1-MP"]
    i = cf.lines.index[cf.lines["item"] == "OX017"][0]
    y = cf.years.index(2028)
    v = cf.values[:, y, i]
    assert np.all(v > 0)                                 # el comparador portea toda la carga a Caraguay


def test_totals_with_test_unit_costs():
    """Con costes unitarios de prueba en todas las líneas, el total es finito y la lente de sistema excluye transferencias."""
    from gls import orchestrator
    from gls.config.scenario import load_scenario
    from gls.config.sources.cost_inputs import request
    sc = load_scenario("base")
    sc.simulation.n_sims = 10
    sc.alternatives = ["4-RORO"]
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
    cf = r.costs["4-RORO"]
    real = cf.total(lens="sistema", status="ok")
    allv = cf.total(lens="actor", status="ok")
    y = cf.years.index(2030)
    assert np.all(np.isfinite(allv[:, y])) and np.all(allv[:, y] > 0)
    assert np.all(real[:, y] < allv[:, y])                  # el canon y las tasas son transferencias
    tot = cf.total(lens="actor")[:, y]                      # con líneas pendientes el total completo es NaN, no un número
    assert np.isnan(tot).all() if (cf.lines["status"] != "ok").any() else np.isfinite(tot).all()
    capex = cf.total(kind="capex", status="ok")
    assert capex[:, cf.years.index(2027)].min() > 0          # inversión inicial en el año anterior a la operación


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
    _, ox_b, _ = active_items(tb, tb.preset("4-RORO"))            # rampas RoRo: sin gabarras
    _, ox_a, _ = active_items(tb, tb.preset("1-MP"))
    assert "OX049" not in set(ox_b["id"]) and "OX049" in set(ox_a["id"])
    _, ox_c, _ = active_items(tb, tb.preset("2-MP"))
    assert "OX064" in set(ox_c["id"]) and "OX064" not in set(ox_a["id"])


def _registry_with(values: dict):
    from gls.config.registry import Param, Registry
    from gls.config.scenario import load_scenario
    reg = load_scenario("base").resolved_registry()
    have = {p.id for p in reg.params}
    params = [p if p.id not in values else p.model_copy(update={"base": values[p.id], "low": None, "high": None, "distribution": "fixed"})
              for p in reg.params]
    return Registry(params + [Param(id=k, base=v, distribution="fixed") for k, v in values.items() if k not in have])


def test_ratio_quantities_and_investment_calendar(monkeypatch):
    """Con valores de prueba, las cantidades salen de los ratios y el CapEx inicial se reparte en los años de obra."""
    from gls import orchestrator
    from gls.config import scenario as S
    from gls.config.sources.cost_inputs import request
    vals = {i: 1.0 for i in request()["id"]}
    vals.update({"net.life.quay.years": 50, "net.life.equipment.years": 15, "cost.capex.construction_years": 2, "cost.mc.seed": 1,
                 "cost.ratio.office_m2_per_tday": 0.5})
    reg = _registry_with(vals)
    monkeypatch.setattr(S.Scenario, "resolved_registry", lambda self: reg)
    sc = S.load_scenario("base")
    sc.simulation.n_sims = 5
    sc.alternatives = ["4-RORO"]
    cf = orchestrator.run(sc).costs["4-RORO"]
    L = cf.lines
    office = L[(L["item"] == "CX045") & (L["site"] == "gye_nueva")].iloc[0]
    assert office["status"] == "ok" and office["quantity"] > 0          # m² = t/día de diseño × 0,5
    i = office.name
    capex_years = [cf.years[j] for j in range(len(cf.years)) if cf.values[0, j, i] != 0]
    assert capex_years == [2026, 2027]                                 # dos años de obra antes de 2028
    np.testing.assert_allclose(cf.values[0, cf.years.index(2026), i], cf.values[0, cf.years.index(2027), i])


def test_feeder_berths_in_isabela_floreana_for_baltra_hub(tb):
    """Cadenas 2 y 3: el feeder de Baltra atraca directo en Villamil y Velasco Ibarra (Javi 16/12/2026) → muelle del feeder."""
    for k in ("2-MP", "3-RORO"):
        cx, _, _ = active_items(tb, tb.preset(k))
        sub = cx[cx["id"] == "CX081"]
        assert set(sub["site"]) == {"isabela", "floreana"}
    cx, _, _ = active_items(tb, tb.preset("1-MP"))
    assert "CX081" not in set(cx.get("id", []))


def test_scaled_loa_for_vessels_sized_by_the_model():
    """Sin eslora en el registro, la del buque dimensionado sale por semejanza con el multipropósito de hoy."""
    from types import SimpleNamespace

    from gls.config.scenario import load_scenario
    from gls.costs.quantities import Sizing
    reg = load_scenario("base").resolved_registry()
    s = Sizing(reg, SimpleNamespace(config={}), SimpleNamespace())
    ref_l, ref_c = reg.get("net.vessel.multiproposito.loa_m"), reg.get("net.vessel.multiproposito.capacity_t")
    assert s._scaled_loa("multiproposito") == pytest.approx(ref_l)
    assert np.isnan(s._scaled_loa("tipo_sin_capacidad"))


def test_all_viable_cases_have_capex_and_opex():
    """Con los costes del registro, el CapEx de las alternativas con obra no tiene NaN y la operativa actual da OpEx completo
    (el OpEx marítimo de las nuevas necesita la flota que dimensiona la app; el orquestador aún no la itera)."""
    from gls import orchestrator
    from gls.config.scenario import load_scenario
    sc = load_scenario("base")
    sc.simulation.n_sims = 5
    sc.alternatives = ["1-MP", "3-MP", "4-MP"]
    res = orchestrator.run(sc)
    for a, cf in res.costs.items():
        L = cf.lines
        real = (L["naturaleza"] != "transferencia").to_numpy()
        cap = real & (L["kind"] == "capex").to_numpy()
        assert not cf.stub and np.isfinite(cf.values[:, :, cap]).all(), a
        if a == "1-MP":
            assert np.isfinite(cf.values[:, :, real]).all()
        else:
            assert cf.values[:, :, cap].sum() > 0
