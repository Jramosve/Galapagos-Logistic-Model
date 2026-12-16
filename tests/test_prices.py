"""IPC: paso de USD constantes a corrientes, común a costes e ingresos (Javi 16/12/2026)."""
import math

import numpy as np

from gls.config.registry import Param, Registry, load_registry
from gls.finance import cpi_index, to_nominal


def _reg(rate, base_year=2026):
    return Registry([Param(id="fin.cpi.rate", base=rate, distribution="fixed"),
                     Param(id="fin.cpi.base_year", base=base_year, distribution="fixed")])


def test_registry_has_cpi_with_source():
    reg = load_registry()
    p = reg.param("fin.cpi.rate")
    assert 0 < p.base < 0.05 and p.source and p.editable_by == "ALG"
    assert reg.get("fin.cpi.base_year") == 2026


def test_index_is_one_in_base_year_and_compounds():
    idx = cpi_index(_reg(0.015), [2026, 2028, 2062])
    assert idx[0] == 1.0
    assert math.isclose(idx[1], 1.015 ** 2)
    assert math.isclose(idx[2], 1.015 ** 36)


def test_missing_rate_is_nan_not_zero():
    reg = Registry([Param(id="fin.cpi.base_year", base=2026, distribution="fixed")])
    assert np.isnan(cpi_index(reg, [2028])).all()


def test_to_nominal_along_year_axis():
    v = np.ones((3, 4, 2))                     # [sim, año, línea]
    out = to_nominal(v, [2026, 2027, 2028, 2029], _reg(0.02), axis=1)
    assert np.allclose(out[:, :, 0], 1.02 ** np.arange(4))
    assert np.allclose(out[:, :, 0], out[:, :, 1])
