import pytest

from gls.config import load_registry
from gls.demand import equivalent_population, intensity_per_equivalent_resident


def test_equivalent_population_base():
    reg = load_registry()
    ep = equivalent_population(reg)
    assert ep.visitor_equivalent == pytest.approx(290404 * 6 / 365)
    assert ep.total == pytest.approx(30000 + 290404 * 6 / 365)
    assert ep.warnings  # residentes temporales pendientes


def test_intensity_base_year():
    reg = load_registry()
    assert intensity_per_equivalent_resident(reg) == pytest.approx(87000 / (30000 + 290404 * 6 / 365))


def test_lodging_split():
    ep = equivalent_population(load_registry())
    seg = ep.visitor_equivalent_by_segment
    assert set(seg) == {"land", "onboard", "friends"}
    assert seg["onboard"] == pytest.approx(290404 * 6 / 365 * 0.33)
    assert ep.visitor_equivalent == pytest.approx(290404 * 6 / 365)  # misma estancia: total sin cambios


def test_residents_by_island_sum_to_total():
    from gls.demand import residents_by_island
    r = residents_by_island(load_registry())
    assert sum(r.values()) == pytest.approx(30000)
    assert r["floreana"] == 125


def test_intensity_by_driver():
    from gls.config import load_categories
    from gls.demand import intensity_by_driver
    out = intensity_by_driver(load_registry(), load_categories())
    assert out["t.construccion"] == pytest.approx(87000 * 37 / 101, rel=1e-3)
    assert out["t.consumo"] == pytest.approx(87000 * 56 / 101, rel=1e-3)
    assert out["consumo_t_per_popeq"] == pytest.approx(87000 * 56 / 101 / (30000 + 290404 * 6 / 365), rel=1e-3)
