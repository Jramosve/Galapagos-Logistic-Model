"""Paso 0: cadena completa con stubs y checks 1–3."""
import numpy as np
import pytest
import yaml

from gls.checks import Status, chain_checks
from gls.config import load_scenario
from gls.contracts import DemandCube, OpsResults, new_cube
from gls.orchestrator import annual_inbound_by_island, run


@pytest.fixture(scope="module")
def rr(tmp_path_factory, base_scenario_path_module, neutral_wb):
    data = yaml.safe_load(base_scenario_path_module.read_text(encoding="utf-8"))
    data["simulation"]["n_sims"] = 25
    data["demand_workbook"] = str(neutral_wb)
    data["demand_history"] = None
    data.update(intensity_driver="fixed", driver_mode="por_categoria", policy_regime="actual")
    p = tmp_path_factory.mktemp("sc") / "sc.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return run(load_scenario(p))


def test_chain_runs_all_alternatives(rr):
    assert set(rr.plans) == set(rr.ops) == set(rr.fin) == set(rr.env) == {"1-MP", "2-MP", "3-MP", "4-MP", "4-RORO", "4-LOLO", "5-MP", "5-RORO", "5-LOLO", "6-MP", "6-RORO", "6-LOLO"}
    assert rr.decision is not None
    assert not rr.interface_issues


def test_demand_reproduces_base_and_horizon(rr):
    ann = annual_inbound_by_island(rr.demand)
    assert ann[:, 0, :].sum(axis=1) == pytest.approx(87563, rel=1e-5)
    years = rr.demand.fields["t"].coords["year"]
    assert years[0] == 2025 and years[-1] == 2027 + 35 - 1


def test_unknowns_are_nan_not_zero(rr):
    t = rr.demand.fields["t"]
    assert np.isnan(t.sel(direction="out")).all()
    assert np.isnan(rr.ops["1-MP"].fields["fuel_t"].values).all()            # B3 sin consumos: NaN, nunca cero
    assert np.isfinite(rr.ops["1-MP"].fields["e2e_days"].values[:, :2]).all()  # B3 simula el comparador


def test_design_uses_capacity_percentile(rr):
    d = rr.designs["4-RORO"]
    assert d.design_percentile == 90
    assert sum(d.design_demand_t_year.values()) == pytest.approx(87563, rel=1e-5)


def test_checks_1_to_3_pass(rr):
    res = {r.check: r for r in chain_checks.run(rr)}
    assert all(r.status is Status.PASS for r in res.values()), res


def test_contract_violation_detected():
    ops = OpsResults.empty({"sim": [0, 1], "island": ["isabela"]})
    del ops.fields["fuel_t"]
    ops.fields["dwell_days"] = new_cube(("sim",), {"sim": [0, 1]}, "days")
    issues = ops.validate()
    assert any("fuel_t" in i for i in issues) and any("dwell_days" in i for i in issues)


def test_sim_index_mismatch_detected(rr):
    bad = rr.ops["1-MP"].fields["fuel_t"]
    rr.ops["1-MP"].fields["fuel_t"] = new_cube(("sim",), {"sim": list(range(3))}, "t/year")
    try:
        assert chain_checks.check_sim_index(rr).failed
    finally:
        rr.ops["1-MP"].fields["fuel_t"] = bad


def test_block_import_detected(tmp_path):
    for b in chain_checks.BLOCKS:
        (tmp_path / b).mkdir()
    (tmp_path / "costs" / "block.py").write_text("from gls.operations import run\n")
    assert chain_checks.check_block_isolation(tmp_path).failed


def test_percentile_outside_b7_detected(tmp_path):
    (tmp_path / "finance").mkdir()
    (tmp_path / "finance" / "block.py").write_text("import numpy as np\ndef f(x):\n    return np.percentile(x, 50)\n")
    (tmp_path / "orchestrator.py").write_text("import numpy as np\ndef size_design(x):\n    return np.percentile(x, 90)\n")
    r = chain_checks.check_percentiles_only_in_b7(tmp_path, frozenset({"size_design"}))
    assert r.failed and any("finance" in i for i in r.items) and not any("orchestrator" in i for i in r.items)
