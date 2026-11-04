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
