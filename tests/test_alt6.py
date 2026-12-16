"""Cadena 4 (antes alternativa 6; Javi, 11/12/2026): troncal directo a San Cristóbal y Santa Cruz con hub insular y feeder."""
import math

import numpy as np
import pytest

from gls import network
from gls.checks.network_checks import check_hub_yard, hub_yard_load
from gls.config.network_tables import load_network_tables
from gls.config.registry import Param, Registry
from gls.config.scenario import load_scenario
from gls.operations.patterns import FEEDER_DERAT_ID, HUB_ABG_ID, TRUNK_VESSELS_ID, build_lines
from gls.orchestrator import annual_inbound_by_island, run_demand

FEEDER = {"net.vessel.feeder.capacity_t": 300.0, "net.vessel.feeder.speed_kn": 10.0,
          "ops.loadprod.feeder.sc_muelle.directo_muelle.t_per_day": 300.0,
          "ops.loadprod.feeder.itabaca_muelle.directo_muelle.t_per_day": 300.0}


@pytest.fixture(scope="module")
def base():
    sc = load_scenario("base")
    sc.simulation.n_sims = 5
    reg = sc.resolved_registry()
    d = run_demand(sc, reg)
    return dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))


def registry(**values):
    """Registro base con valores de prueba: sustituye los que existen y añade los pendientes (solo en el test)."""
    reg = load_scenario("base").resolved_registry()
    known = {k: v for k, v in values.items() if k in reg}
    reg = reg.with_overrides(known)
    extra = [Param(id=k, base=v, status="supuesto", source="test") for k, v in values.items() if k not in known]
    return Registry(list(reg.params) + extra, reg.path, reg.columns) if extra else reg


def plan_for(reg, base, ruta3="feeder_desde_sc", alt="4-MP"):
    tb = load_network_tables()
    return network.run(reg, alt, 0, base, base, config={**tb.preset(alt), "ruta3": ruta3}, tables=tb), tb


def lines(reg, base, **kw):
    plan, tb = plan_for(reg, base, **kw)
    ls, _ = build_lines(reg, tb, plan, base)
    return {ln.role: ln for ln in ls}


def test_draft_above_available_makes_the_case_inviable(base):
    """Condición de diseño sin dragado: si el calado del buque supera el disponible en La Predial, no es viable."""
    plan, _ = plan_for(registry(**{"net.vessel.multiproposito.draft_m": 6.24}), base)
    assert any("Calado" in v and "sc_muelle" in v for v in plan.violations)
    ok, _ = plan_for(registry(**{"net.vessel.multiproposito.draft_m": 4.5}), base)
    assert not any("Calado" in v and "sc_muelle" in v for v in ok.violations)


def test_headway_is_rotation_over_trunk_vessels(base):
    one = lines(registry(**{TRUNK_VESSELS_ID: 1.0}), base)["principal"]
    two = lines(registry(**{TRUNK_VESSELS_ID: 2.0}), base)["principal"]
    assert (one.fleet, two.fleet) == (1.0, 2.0)
    assert one.headway_days == pytest.approx(2 * two.headway_days)
    assert "ops.trunk.vessels" in two.headway_source


def test_trunk_vessels_only_apply_to_alternative_6(base):
    four = network.run(registry(**{TRUNK_VESSELS_ID: 1.0}), "1-MP", 0, base, base)
    ls, _ = build_lines(registry(**{TRUNK_VESSELS_ID: 1.0}), load_network_tables(), four, base)
    assert "ops.trunk.vessels" not in next(ln for ln in ls if ln.role == "principal").headway_source


def test_feeder_includes_abg_check_and_deratting(base):
    plain = lines(registry(**FEEDER, **{HUB_ABG_ID: 0.0, FEEDER_DERAT_ID: 0.0}), base)["feeder"]
    slow = lines(registry(**FEEDER, **{HUB_ABG_ID: 1.0, FEEDER_DERAT_ID: 0.5}), base)["feeder"]
    assert slow.load_days == pytest.approx(plain.load_days + 1.5)
    assert math.isnan(lines(registry(**FEEDER), base)["feeder"].load_days)          # sin dato: NaN, nunca cero
    assert plain.source_hub == "sc_muelle" and {s.node for s in plain.patterns[0].stops} == {"puerto_villamil", "puerto_velasco_ibarra"}


def test_hub_yard_warning(base):
    plan, tb = plan_for(registry(), base)
    h = hub_yard_load(plan, tb)
    assert h["hub"] == "sc_muelle" and h["feeder_base"] > 0 and 0.15 < h["feeder_base"] / h["own_base"] < 0.40
    assert check_hub_yard(registry(), tb, {"4-MP": plan}).status.name == "WARN"                    # capacidad pendiente
    small = registry(**{"ops.yard.capacity_t_year.sc_muelle": 1000.0})
    assert "> capacidad" in check_hub_yard(small, tb, {"4-MP": plan}).items[0]
    big = registry(**{"ops.yard.capacity_t_year.sc_muelle": 1e9})
    assert check_hub_yard(big, tb, {"4-MP": plan}).status.name == "PASS"


def test_hub_island_switch(base):
    reg = registry(**FEEDER, **{HUB_ABG_ID: 0.0, FEEDER_DERAT_ID: 0.0})
    itm = lines(reg, base, ruta3="feeder_desde_itabaca")["feeder"]
    assert itm.origin == "itabaca_muelle" and itm.source_hub == "itabaca_muelle"
    plan, tb = plan_for(reg, base, ruta3="feeder_desde_itabaca")
    assert hub_yard_load(plan, tb)["hub"] == "itabaca_muelle"
    ay = lines(reg, base, ruta3="feeder_desde_ayora")["feeder"]
    assert ay.origin == "puerto_ayora" and ay.source_hub == "itabaca_muelle"     # el troncal deja la carga en Itabaca
    nv = next(s for s in ay.patterns[0].stops if s.node == "puerto_villamil")
    assert math.isnan(nv.nm_from_prev) or nv.nm_from_prev != 39                    # línea recta × factor de ruta (pendiente)
    with_factor = lines(registry(**FEEDER, **{"net.dist.route_factor": 1.2}), base, ruta3="feeder_desde_ayora")["feeder"]
    stops = {s.node: s for s in with_factor.patterns[0].stops}
    assert any(s.nm_from_prev == pytest.approx(39 * 1.2) for s in stops.values()) or \
        with_factor.patterns[0].nm_return == pytest.approx(39 * 1.2)
