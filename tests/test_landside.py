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


def test_today_santa_cruz_trucks_keep_up_with_barge():
    """Hoy los camiones de Santa Cruz dan abasto a la gabarra: manda el medio de descarga."""
    ls = landside.assess(_reg(), "itabaca_fondeo", ["santa_cruz"], 372.0)
    assert ls.trucks_needed <= ls.trucks_today
    assert ls.t_per_day == 372.0 and ls.binding == "equipo"


def test_faster_quay_without_trucks_is_capped():
    """Un muelle más rápido con los camiones de hoy no descarga más rápido: mandan los camiones (o el enganche)."""
    fast = 3000.0
    today = landside.assess(_reg(**{landside.AUTO_ID: 0}), "itabaca_muelle", ["santa_cruz"], fast)
    assert today.binding in ("camiones", "enganche") and today.t_per_day < fast
    auto = landside.assess(_reg(**{landside.AUTO_ID: 1}), "itabaca_muelle", ["santa_cruz"], fast)
    assert auto.trucks == auto.trucks_needed > today.trucks_today and auto.t_per_day > today.t_per_day


def test_hub_cargo_does_not_go_by_truck():
    ls = landside.assess(_reg(), "sc_muelle", ["san_cristobal", "isabela"], 567.0, {"san_cristobal": 80.0, "isabela": 20.0})
    assert math.isclose(ls.road_share, 0.8)


def test_no_truck_leg_elsewhere():
    assert landside.assess(_reg(), "baltra_hub", ["santa_cruz"], 300.0) is None
