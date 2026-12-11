import pytest
import yaml

from gls.checks import Status, has_failures, run_all
from gls.checks.__main__ import main
from gls.config import load_scenario


def write_sc(tmp_path, base_scenario_path, **changes):
    data = yaml.safe_load(base_scenario_path.read_text(encoding="utf-8"))
    data["simulation"]["n_sims"] = 20
    data.update(changes)
    p = tmp_path / "sc.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return load_scenario(p)


def result(results, name):
    return next(r for r in results if r.check.startswith(name))


def test_base_scenario_has_no_failures(tmp_path, base_scenario_path):
    res = run_all(write_sc(tmp_path, base_scenario_path))
    assert not has_failures(res), [r for r in res if r.failed]
    assert result(res, "escenario.decisiones_abiertas").status is Status.WARN


def test_cli_exit_code_zero_on_base(capsys):
    assert main(["base"]) == 0
    assert "Semáforo del registro" in capsys.readouterr().out


def test_override_applies_without_mutating_base(tmp_path, base_scenario_path):
    sc = write_sc(tmp_path, base_scenario_path, overrides={"dem.pop.res.floreana": 140})
    assert sc.resolved_registry().get("dem.pop.res.floreana") == 140
    assert sc.base_registry().get("dem.pop.res.floreana") == 125


def test_override_unknown_param_fails(tmp_path, base_scenario_path):
    assert has_failures(run_all(write_sc(tmp_path, base_scenario_path, overrides={"dem.no.existe": 1})))


def test_override_of_locked_alg_input_warns(tmp_path, base_scenario_path):
    sc = write_sc(tmp_path, base_scenario_path, overrides={"dem.pop.res.floreana": 140})
    r = result(run_all(sc, execute_chain=False), "escenario.overrides")
    assert r.status is Status.WARN and any("bloqueado" in i for i in r.items)


def test_client_override_horizon(tmp_path, base_scenario_path):
    sc = write_sc(tmp_path, base_scenario_path, overrides={"fin.horizon.years": 30})
    r = result(run_all(sc, execute_chain=False), "escenario.overrides")
    assert r.status is Status.PASS


@pytest.mark.parametrize("pct", [{"base_case": 50, "lenders": 30, "capacity": 90},
                                 {"base_case": 50, "lenders": 10, "capacity": 95}])
def test_percentile_governance(tmp_path, base_scenario_path, pct):
    sc = write_sc(tmp_path, base_scenario_path, percentiles=pct)
    assert result(run_all(sc), "escenario.percentiles").failed


def test_invalid_alternative_fails(tmp_path, base_scenario_path):
    sc = write_sc(tmp_path, base_scenario_path, alternatives=["1-MP", "E"])
    assert result(run_all(sc), "escenario.alternativas").failed
