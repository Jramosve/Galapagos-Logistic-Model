"""Regla de recepción por tipo de carga en la terminal nueva (Javi, 16/12/2026)."""
import pytest

from gls.config.registry import Param, Registry
from gls.config.scenario import load_scenario
from gls.operations.reception import load_rule

CAT = {"cemento": 0.24, "ferreteria": 0.13, "viveres": 0.16, "bebidas": 0.12, "balanceado": 0.08, "legumbres": 0.07,
       "gas": 0.06, "otros": 0.14}


def registry(**values):
    reg = load_scenario("base").resolved_registry()
    known = {k: v for k, v in values.items() if k in reg}
    reg = reg.with_overrides(known)
    extra = [Param(id=k, base=v, status="supuesto", source="test") for k, v in values.items() if k not in known]
    return Registry(list(reg.params) + extra, reg.path, reg.columns) if extra else reg


@pytest.fixture(scope="module")
def reg():
    return load_scenario("base").resolved_registry()


def test_default_rule_is_javis_example(reg):
    r = load_rule(reg)
    assert r.ok and r.window_days == 7
    days = {g.name: (g.first_day, g.last_day) for g in r.groups}
    assert days == {"pesada": (1, 3), "media": (4, 5), "reefer": (6, 6)}
    waits = {g.name: r.wait_days(g) for g in r.groups}
    assert waits == {"pesada": 5.5, "media": 3.0, "reefer": 1.5}      # zarpe al cierre del día 7


def test_mean_wait_weights_by_tonnes(reg):
    r = load_rule(reg)
    sh = r.shares(CAT)
    assert sh["pesada"] == pytest.approx(0.37) and sh["reefer"] == 0.0      # sin cuota reefer, va con la media
    assert r.mean_wait(CAT) == pytest.approx(0.37 * 5.5 + 0.63 * 3.0)


def test_reefer_share_moves_from_medium():
    r = load_rule(registry(**{"ops.recv.reefer.share": 0.05}))
    sh = r.shares(CAT)
    assert sh["reefer"] == pytest.approx(0.05) and sh["media"] == pytest.approx(0.58)
    assert sum(sh.values()) == pytest.approx(1.0)


def test_yard_peak_without_and_with_overlap(reg):
    r = load_rule(reg)
    # intervalo ≥ ventana: la punta es toda la carga de la escala, justo antes del zarpe
    assert r.peak_t(1000, 7, CAT) == pytest.approx(1000, rel=1e-6)
    assert r.peak_t(1000, 10, CAT) == pytest.approx(1000, rel=1e-6)
    # intervalo 5 < ventana 7: al zarpe ya han entrado 2 de los 3 días de carga pesada de la escala siguiente
    assert r.peak_t(1000, 5, CAT) == pytest.approx(1000 + 0.37 * 1000 * 2 / 3, rel=1e-3)


def test_days_outside_window_are_pending():
    r = load_rule(registry(**{"ops.recv.reefer.last_day": 9.0}))
    assert not r.ok and "ops.recv.reefer.first_day" in r.pending


def test_new_terminal_lines_use_the_rule():
    """Las líneas que salen de la terminal nueva usan la ventana de la regla y su espera media; la operación actual no."""
    from gls.config.network_tables import load_network_tables
    from gls.network import run as network_run
    from gls.operations.patterns import build_lines

    reg = load_scenario("base").resolved_registry()
    tb = load_network_tables()
    base = {"santa_cruz": 50000.0, "san_cristobal": 28000.0, "isabela": 8000.0, "floreana": 200.0}
    for pid, uses in (("3-MP", True), ("1-MP", False)):
        plan = network_run(reg, pid, 0, base, base, config={**tb.preset(pid), "family": tb.preset_family(pid)}, tables=tb)
        lines, _ = build_lines(reg, tb, plan, base, CAT)
        main = next(ln for ln in lines if ln.role == "principal")
        if uses:
            assert main.reception_days == 7 and main.reception_mean_days == pytest.approx(0.37 * 5.5 + 0.63 * 3.0)
        else:
            assert main.reception_mean_days != main.reception_mean_days      # NaN: ventana / 2 del registro


def test_yard_of_new_terminal_uses_the_cycle_peak():
    """B4: el patio de la terminal nueva sale de la punta del ciclo de B3, no de t/día × permanencia."""
    from types import SimpleNamespace

    from gls.costs.quantities import Sizing

    reg = registry(**{"ops.yard.peak_factor": 1.35, "ops.yard.density_t_per_m2": 2.0, "ops.yard.max_utilization": 0.7,
                      "ops.yard.gross_net": 1.3})
    ops = SimpleNamespace(extras={"reception_lines": [{"origin": "gye_terminal_nueva", "peak_design_t": 1500.0},
                                                      {"origin": "gye_terminal_nueva", "peak_design_t": 300.0}]})
    plan = SimpleNamespace(node_flows_t={}, origin="gye_terminal_nueva", config={})
    design = SimpleNamespace(design_demand_t_year={})
    m2, why = Sizing(reg, plan, design, ops)._yard_m2("yard_m2", "gye_nueva", "gye_terminal_nueva")
    assert why == "" and m2 == pytest.approx(1800 * 1.35 / (2.0 * 0.7) * 1.3)


def test_consolidation_rate_and_delay(reg):
    """Consolidación (Javi, 16/12/2026): 26 t/h × 8 h por cuadrilla; la carga entra por tipos en la ventana."""
    from gls.operations.reception import consolidation_delay, load_consolidation, required_rate

    cons = load_consolidation(reg)
    assert cons.crew_t_per_day == 208 and cons.crews == 1 and cons.auto
    r = load_rule(reg)
    # Intervalo ≥ ventana: lo que manda es acabar antes del zarpe la carga que entra desde el día 3 (63 % en 4 días)
    need = required_rate(r, CAT, 1000, 10)
    assert need == pytest.approx(0.63 * 1000 / 4, rel=1e-3)
    assert consolidation_delay(r, CAT, 1000, 10, need * 1.01) == 0.0
    assert consolidation_delay(r, CAT, 1000, 10, need * 0.8) > 0
    # Más carga de la que se puede consolidar: la cola crece sin límite
    assert consolidation_delay(r, CAT, 1000, 4, 208) == float("inf")
    # Intervalo < ventana: manda el ritmo medio de llegada
    assert required_rate(r, CAT, 1000, 4) == pytest.approx(250)
