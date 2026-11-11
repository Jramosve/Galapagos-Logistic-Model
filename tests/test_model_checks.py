import numpy as np
import pandas as pd

from gls.checks import Status, model_checks
from gls.config import load_registry

REG = load_registry()


def test_registry_only_mode():
    res = {r.check: r for r in model_checks.run(REG)}
    assert res["9.crecimiento_implicito_2019_2025"].status is Status.WARN
    assert all(r.status is Status.SKIP for k, r in res.items() if not k.startswith("9"))


def test_calibration_by_island_and_category():
    T = REG.get("dem.cargo.in.2025.total")
    isl = {i: T * REG.get(f"dem.cargo.island.share.{i}") for i in ("santa_cruz", "san_cristobal", "isabela", "floreana")}
    cat = {p.category: T * p.base for p in REG.select("dem.cargo.mix2019.share.")}
    assert model_checks.check_calibration(REG, isl, cat).status is Status.PASS
    cat["cemento"] *= 0.8
    assert model_checks.check_calibration(REG, isl, cat).failed


def test_mass_balance():
    inflow = np.array([100.0, 50.0])
    assert model_checks.check_mass_balance(REG, inflow, [70, 30], [25, 18], [5, 2]).status is Status.PASS
    assert model_checks.check_mass_balance(REG, inflow, [70, 30], [10, 18], [5, 2]).failed
    assert model_checks.check_mass_balance(REG, inflow, [70, 30], [np.nan, 18], [5, 2]).status is Status.SKIP


def test_capacity_warns():
    assert model_checks.check_capacity({"isabela": 10}, {"isabela": 9}).status is Status.WARN
    assert model_checks.check_capacity({"isabela": 10}, {"isabela": 11}).status is Status.PASS


def test_capex_double_count():
    df = pd.DataFrame({"sim": [0, 0], "year": [2027, 2027], "item": ["muelle", "muelle"], "actor": ["concesionario"] * 2,
                       "kind": ["capex", "capex"], "capex_method": ["paramétrico", "fijo"], "value_usd": [1.0, 2.0]})
    assert model_checks.check_capex_double_count(df).failed
    df.loc[1, "item"] = "abrigo"
    assert model_checks.check_capex_double_count(df).status is Status.PASS


def test_sources_uses_and_dscr():
    assert model_checks.check_sources_uses(REG, [100.0], [100.0]).status is Status.PASS
    assert model_checks.check_sources_uses(REG, [90.0], [100.0]).failed
    assert model_checks.check_sources_uses(REG, [np.nan], [100.0]).status is Status.SKIP
    assert model_checks.check_dscr(REG, [1.4, 1.2]).status is Status.SKIP  # sin covenant no se inventa umbral


def test_implied_growth_value():
    r = model_checks.check_implied_growth(REG)
    assert "4.7%" in r.message and "SPTMF" in r.message
