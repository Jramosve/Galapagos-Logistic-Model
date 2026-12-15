"""Eslabón muelle → centro en camión: la descarga va al ritmo del eslabón más lento (Javi 15/12/2026, «estilo Jeddah»)."""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from gls.config.scenario import load_scenario  # noqa: E402
from gls.operations import landside  # noqa: E402


def _reg(**ov):
    reg = load_scenario("base").resolved_registry()
    return reg.with_overrides(ov) if ov else reg


def test_today_santa_cruz_trucks_match_barge():
    """Hoy los 6 camiones de Santa Cruz evacuan lo mismo que descarga la gabarra (calibración del registro)."""
    ls = landside.assess(_reg(), "itabaca_fondeo", ["santa_cruz"], 372.0)
    assert ls.trucks_today == 6 and ls.trucks_needed == 6
    assert math.isclose(ls.t_per_day, 372.0, rel_tol=1e-3)
    assert ls.binding == "equipo"


def test_faster_quay_without_trucks_is_capped():
    """Un muelle más rápido con los camiones de hoy no descarga más rápido: mandan los camiones."""
    reg = _reg(**{landside.AUTO_ID: 0})
    ls = landside.assess(reg, "itabaca_muelle", ["santa_cruz"], 400.0)
    assert ls.binding == "camiones" and ls.t_per_day < 400.0
    reg = _reg(**{landside.AUTO_ID: 1})
    ls = landside.assess(reg, "itabaca_muelle", ["santa_cruz"], 400.0)
    assert ls.trucks == ls.trucks_needed > 6 and ls.t_per_day == 400.0


def test_hub_cargo_does_not_go_by_truck():
    ls = landside.assess(_reg(), "sc_muelle", ["san_cristobal", "isabela"], 567.0, {"san_cristobal": 80.0, "isabela": 20.0})
    assert math.isclose(ls.road_share, 0.8)


def test_no_truck_leg_elsewhere():
    assert landside.assess(_reg(), "baltra_hub", ["santa_cruz"], 300.0) is None
