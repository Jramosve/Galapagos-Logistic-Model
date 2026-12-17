"""Tests de B3 (SimPy): calibración del comparador, propagación de NaN y contrato."""
import math

import numpy as np
import pandas as pd
import pytest

from gls import network, operations
from gls.config.scenario import load_scenario
from gls.orchestrator import annual_inbound_by_island, run_demand, size_design


@pytest.fixture(scope="module")
def setup():
    sc = load_scenario("base")
    sc.simulation.n_sims = 40
    reg = sc.resolved_registry()
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    def go(alt, r=reg):
        des = size_design(r, d, alt, 90)
        plan = network.run(r, alt, 0, base, des.design_demand_t_year)
        return plan, operations.run(r, plan, des, d)
    return reg, d, go


def test_comparator_reproduces_itinerary(setup):
    """Con la flota y la escala de vacíos del itinerario SPTMF, el simulador reproduce ese itinerario."""
    from gls.checks.operations_checks import ITINERARY_SETUP

    reg, d, go = setup
    reg = reg.with_overrides({k: reg.get(v) for k, v in ITINERARY_SETUP.items()})
    plan, ops = go("1-MP", reg)
    assert ops.validate() == [] and not ops.stub
    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    assert c.loc["principal", "departures"] == pytest.approx(365 / reg.get("ops.sched.principal.caraguay.G0.headway_days"), abs=1.5)
    assert c.loc["principal", "headway"] == pytest.approx(reg.get("ops.itin.r12.headway"), rel=0.05)
    assert c.loc["principal", "rotation"] == pytest.approx(reg.get("ops.itin.r12.rotation"), rel=0.10)
    assert c.loc["principal", "stay_sc_fondeo"] == pytest.approx(reg.get("ops.itin.r12.sc_stay"), rel=0.10)


def test_load_variability_with_history(setup):
    """Con el histórico mensual (data/raw, no versionado) la variabilidad por escala se acerca a la aproximación SPTMF.
    Sin él, el remuestreo se apaga y la variabilidad baja: no es un fallo del modelo sino falta de datos (auditoría 1A),
    así que la prueba se salta. Es una aproximación por buque y mes, no una calibración por escala."""
    reg, d, go = setup
    if any("Históricos no disponibles" in n for n in d.notes):
        pytest.skip("Sin históricos SPTMF en data/raw: variabilidad por escala sin calibrar")
    from gls.checks.operations_checks import ITINERARY_SETUP

    reg = reg.with_overrides({k: reg.get(v) for k, v in ITINERARY_SETUP.items()})
    _, ops = go("1-MP", reg)
    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    assert c.loc["principal", "cv_t_per_call"] == pytest.approx(reg.get("ops.sptmf.r12.payload_cv"), abs=0.08)


def test_base_rotation_is_gye_sc_sz_gye(setup):
    """Base del modelo (ALG, 24/11/2026): Fusión e Isla de la Plata, Guayaquil – San Cristóbal – Santa Cruz – Guayaquil,
    sin escala de vacíos en San Cristóbal: rotación más corta que la del itinerario y menos espera."""
    reg, _, go = setup
    _, ops = go("1-MP")
    main = next(ln for ln in ops.lines if ln["role"] == "principal")
    assert main["fleet"] == 2
    assert reg.get("ops.return_call.principal.sc_fondeo.offshore_actual.days") == 0
    assert {"Escala de retorno (vacíos)"} & {t["stage"] for t in ops.trace if t["line"] == "principal"} == set()
    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    assert c.loc["principal", "rotation"] == pytest.approx(2 * reg.get("ops.sched.principal.caraguay.G0.headway_days"), rel=0.1)


def test_ruta3_order_follows_itinerary(setup):
    _, _, go = setup
    _, ops = go("1-MP")
    r3 = next(ln for ln in ops.lines if ln["role"] == "ruta3")
    assert r3["patterns"][0]["stops"] == ["floreana_fondeo", "isabela_fondeo"]


def test_outputs_and_unknowns(setup):
    _, d, go = setup
    _, ops = go("1-MP")
    F = ops.fields
    assert np.isfinite(F["e2e_days"].values).all() and (F["e2e_days"].values > 0).all()
    assert (ops.extras["e2e_max_days"] >= F["e2e_days"].values).all()
    assert (F["fuel_t"].values > 0).all() and np.isnan(F["abg_queue_hours"].values).all()   # combustible calculado; ABG sin parámetros: NaN
    assert ((F["p_gap_gt_autonomy"].values >= 0) & (F["p_gap_gt_autonomy"].values <= 1)).all()
    assert ops.trace and {"Espera en Guayaquil", "Carga en Guayaquil"} <= {t["stage"] for t in ops.trace}


def test_pending_alternative_is_nan(setup):
    _, _, go = setup
    _, ops = go("4-RORO")
    assert ops.validate() == []
    e2e = ops.fields["e2e_days"]
    isl = list(e2e.coords["island"])
    main = [isl.index(i) for i in ("san_cristobal", "santa_cruz")]
    assert np.isnan(e2e.values[:, main]).all()                   # buque RoRo sin capacidad en el registro: pendiente, NaN
    assert any("pendientes" in n for n in ops.notes) and ops.pending


def test_more_frequency_less_e2e(setup):
    """Con un intervalo menor (más zarpes), el extremo a extremo medio baja."""
    reg, d, go = setup
    plan, ops13 = go("1-MP")
    reg2 = reg.with_overrides({"ops.sched.principal.caraguay.G0.headway_days": 10.0, "ops.sched.principal.caraguay.G0.fleet": 3})
    des = size_design(reg2, d, "1-MP", 90)
    ops10 = operations.run(reg2, plan, des, d)
    assert np.nanmean(ops10.fields["e2e_days"].values[:, :2]) < np.nanmean(ops13.fields["e2e_days"].values[:, :2])


# ------------------------------------------------------------ flota y calendario
from gls.config.network_tables import load_network_tables
from gls.operations import fleet_opt as fo
from gls.operations.patterns import build_lines


@pytest.fixture(scope="module")
def line_a3(setup):
    reg, d, go = setup
    isl = d.fields["t"].coords["island"]
    base = dict(zip(isl, np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    plan = network.run(reg, "1-MP", 0, base, base)
    lines, _ = build_lines(reg, load_network_tables(), plan, base)
    return reg, base, next(ln for ln in lines if ln.role == "principal")


def test_vessel_fixed_gives_calls_and_fleet(line_a3):
    reg, dem, line = line_a3
    fus = fo.VesselSpec("f", "Fusión", "multiproposito", 4924.0, 9.12)
    peak = 1 + reg.get("ops.design.peak_z") * reg.get("ops.sptmf.r12.payload_cv")
    d = fo.solve_for_vessel(line, dem, fus, reg.get("ops.loadprod.principal.caraguay.G0.t_per_day"), 0.85, peak, 13.0)
    assert d.calls_year == math.ceil(365 / 13)                  # hoy manda el intervalo, no la capacidad
    assert d.binding.startswith("intervalo")
    assert d.fleet == 2                                         # sin la espera en Guayaquil bastan 2 buques
    assert d.rotation_days == pytest.approx(d.load_days + d.sea_days + d.stop_days)
    small = fo.solve_for_vessel(line, dem, fo.VesselSpec("s", "1.000 t", "multiproposito", 1000.0, 9.12),
                                545.0, 0.85, peak, 13.0)
    assert small.binding.startswith("capacidad") and small.calls_year > d.calls_year


def test_calls_fixed_gives_required_capacity(line_a3):
    reg, dem, line = line_a3
    need = fo.required_capacity(line, dem, 52.0, 0.85, 1.2)
    D = sum(dem[i] for i in line.patterns[0].islands)
    assert need == pytest.approx(D / 52 * 1.2 / 0.85)
    cat = [fo.VesselSpec("a", "a", "c", need * 0.9, 9.0), fo.VesselSpec("b", "b", "c", need * 1.1, 9.0), fo.VesselSpec("c", "c", "c", need * 2, 9.0)]
    _, d = fo.solve_for_calls(line, dem, 52.0, cat, 545.0, 0.85, 1.2, 13.0)
    assert d.vessel == "b"


def test_transshipment_profile_matches_b2(line_a3):
    reg, dem, line = line_a3
    tp = fo.transshipment_profile(line, dem, 28.0, 11.4, 2.0, {"sc_fondeo": 0.833, "itabaca_fondeo": 0.833},
                                  {"sc_fondeo": 1, "itabaca_fondeo": 1}, {"sc_fondeo", "itabaca_fondeo"})
    sc = next(r for r in tp if r["node"] == "sc_fondeo")
    assert sc["barge_trips_per_call"] == pytest.approx(dem["san_cristobal"] / 28 / 11.4 / 2)
    assert sum(r["vessel_days_year"] for r in tp) == pytest.approx(28 * sum(r["stay_days"] for r in tp))


def test_frontier_without_feasible_combination(line_a3):
    """Si nada cumple (capacidades demasiado pequeñas), la exploración no rompe y nadie es óptimo."""
    reg, dem, line = line_a3
    rows = fo.frontier(line, dem, [fo.VesselSpec("x", "x", "c", 10.0, 9.0)], range(12, 20), 545.0, 0.85, 1.2, 13.0)
    assert rows and not any(r["optimal"] for r in rows) and not any(r["feasible"] for r in rows)
    rows = fo.frontier(line, dem, [fo.VesselSpec("y", "y", "c", float("nan"), 9.0)], range(12, 20), 545.0, 0.85, 1.2, 13.0)
    assert rows == []


def test_discharge_rate_reproduces_calibration(setup):
    """Los componentes (gabarra, camiones, horas) reproducen las productividades observadas con la calibración del
    24/11/2026 (11,4 t por contenedor, 20,7 h en San Cristóbal y 13,6 h en Santa Cruz, 6 camiones a 140 min). Con los datos
    de Javi del 16/12/2026 (13,8 t, 12 h) la descomposición ya no cuadra con lo observado: se conserva lo observado."""
    reg = setup[0]
    sc = fo.discharge_rate(1, 2, 11.4, 50, float("nan"), float("nan"), 20.7)
    sz = fo.discharge_rate(1, 2, 11.4, 50, 6, 140, 13.6)
    assert sc["t_per_day"] == pytest.approx(reg.get("ops.prod.principal.sc_fondeo.offshore_actual.t_per_day"), rel=0.01)
    assert sz["t_per_day"] == pytest.approx(reg.get("ops.prod.principal.itabaca_fondeo.offshore_actual.t_per_day"), rel=0.01)
    assert sc["bottleneck"] == "gabarra" and sz["truck_t_per_h"] > sz["barge_t_per_h"]
    slow = fo.discharge_rate(1, 2, 11.4, 50, 2, 140, 12)
    assert slow["bottleneck"] == "camiones"


def test_ruta3_origin_follows_decision():
    from gls.config.network_tables import load_network_tables
    from gls.network.engine import evaluate
    tb = load_network_tables()
    cfg = {**tb.preset("4-RORO"), "ruta3": "actual_paletizada", "origen_ruta3": "caraguay"}   # RoRo en PuertoGal con Ruta 3
    ev = evaluate(tb, cfg)
    assert ev.origin_r3 == "caraguay" and "L_pg_cg" in ev.active_links
    assert not evaluate(tb, {**cfg, "origen_ruta3": "mismo_terminal"}).feasible         # RoRo en PuertoGal: sin paletizada
    assert tb.ends("L_or_flf", ev.origin, ev.origin_r3)[0] == "caraguay"
    assert tb.ends("L_or_scm", ev.origin, ev.origin_r3)[0] == "gye_terminal_nueva"
    ev2 = evaluate(tb, {**tb.preset("4-MP"), "ruta3": "actual_paletizada", "origen_ruta3": "mismo_terminal"})   # multipropósito: misma terminal
    assert ev2.origin_r3 is None and tb.ends("L_or_flf", ev2.origin, ev2.origin_r3)[0] == "gye_terminal_nueva"


def test_min_wait_mode_reduces_idle_time(line_a3):
    """Modo mínima espera: no usa más buques que el modo buque fijado y deja menos días de buque parado."""
    reg, dem, line = line_a3
    fus = fo.VesselSpec("f", "Fusión", "multiproposito", 4924.0, 9.12)
    peak = 1 + reg.get("ops.design.peak_z") * reg.get("ops.sptmf.r12.payload_cv")
    lp = reg.get("ops.loadprod.principal.caraguay.G0.t_per_day")
    a = fo.solve_for_vessel(line, dem, fus, lp, 0.85, peak, 13.0)
    b = fo.solve_min_wait(line, dem, fus, lp, 0.85, peak, 13.0)
    assert b.fleet <= a.fleet and b.idle_days_year <= a.idle_days_year + 1e-9
    assert b.wait_origin_days == pytest.approx(max(0.0, b.fleet * b.headway_days - b.rotation_days))
    c = fo.evaluate(line, dem, fus, b.calls_year, lp, 0.85, peak, 13.0, unload_t_per_day=lp)   # con descarga del retorno
    assert c.unload_days == pytest.approx(b.cargo_per_call_t / lp) and c.load_days == pytest.approx(b.load_days + c.unload_days)


def test_current_fleet_mode(line_a3):
    """Flota actual: buques y calendario fijados; la espera es buques × intervalo − rotación."""
    reg, dem, line = line_a3
    v = fo.VesselSpec("f", "Fusión + Isla de la Plata", "multiproposito", float("nan"), 9.12)
    d = fo.evaluate_fleet(line, dem, v, 365 / 13, 2.0, reg.get("ops.loadprod.principal.caraguay.G0.t_per_day"), 0.85, 1.2, 13.0)
    assert d.fleet == 2 and d.feasible_capacity                 # capacidad desconocida: no se juzga
    assert d.wait_origin_days == pytest.approx(max(0.0, 2 * 13 - d.rotation_days))
    short = fo.evaluate_fleet(line, dem, v, 365 / 5, 1.0, 545.0, 0.85, 1.2, 13.0)
    assert not short.feasible_service                           # un buque cada 5 días no da


def test_loading_time_follows_cargo_per_voyage(setup):
    """Con productividad de carga, cada viaje carga lo acumulado ÷ productividad: más productividad, menos días cargando."""
    reg, _, go = setup
    lp = "ops.loadprod.principal.caraguay.G0.t_per_day"
    _, base = go("1-MP")
    _, fast = go("1-MP", reg.with_overrides({lp: 4 * reg.get(lp)}))
    cb = pd.DataFrame(base.calibration).groupby("line").mean(numeric_only=True)
    cf = pd.DataFrame(fast.calibration).groupby("line").mean(numeric_only=True)
    assert cf.loc["principal", "load_days"] == pytest.approx(cb.loc["principal", "load_days"] / 4, rel=0.15)
    assert cb.loc["principal", "load_days"] == pytest.approx(cb.loc["principal", "t_per_call"] / reg.get(lp), rel=0.1)


def test_hub_feeders_are_simulated(setup):
    """Con hub en Baltra, el buque principal descarga todo en el hub y un feeder único reparte en recorrido triangular:
    la carga del feeder es la que deja el buque principal (no la demanda diaria) y su plazo incluye la espera en el hub."""
    from gls.config.network_tables import load_network_tables
    from gls.config.registry import Param, Registry

    reg, d, _ = setup
    hub = "baltra_hub.baltra_multiproposito"
    ov = {"net.vessel.multiproposito.capacity_t": 6000.0, "net.vessel.multiproposito.payload_t": 3500.0,
          "net.vessel.multiproposito.speed_kn": 11.0, "ops.loadprod.principal.gye_terminal_nueva.G2.t_per_day": 1500.0,
          "ops.reception.principal.gye_terminal_nueva.G2.days": 8.0, f"ops.prod.principal.{hub}.t_per_day": 2000.0,
          "net.vessel.feeder.capacity_t": 2500.0, "net.vessel.feeder.payload_t": 900.0, "net.vessel.feeder.speed_kn": 10.0,
          f"ops.loadprod.feeder.{hub}.t_per_day": 800.0, f"ops.sched.feeder.{hub}.headway_days": 7.0}
    for node, opt in (("sc_muelle", "directo_muelle"), ("puerto_villamil", "feeder_desde_hub"), ("puerto_velasco_ibarra", "feeder_desde_hub")):
        ov[f"ops.prod.feeder.{node}.{opt}.t_per_day"] = 500.0
    r = Registry(list(reg.params) + [Param(id=k, base=v) for k, v in ov.items()])
    isl = d.fields["t"].coords["island"]
    base = dict(zip(isl, np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(r, d, "2-MP", 90)
    cfg = {**load_network_tables().preset("2-MP"), "guayaquil": "G2", "family": "2"}   # hub multipropósito, terminal de PuertoGal
    plan = network.run(r, "2-MP", 0, base, des.design_demand_t_year, config=cfg)
    ops = operations.run(r, plan, des, d)
    roles = {ln["role"] for ln in ops.lines}
    assert roles == {"principal", "feeder"}
    fd = next(ln for ln in ops.lines if ln["role"] == "feeder")
    assert set(fd["patterns"][0]["stops"]) == {"sc_muelle", "puerto_villamil", "puerto_velasco_ibarra"}   # atraque directo (Javi 16/12/2026)
    assert fd["patterns"][0]["stops"] == ["sc_muelle", "puerto_velasco_ibarra", "puerto_villamil"]     # el de menor distancia
    assert not any("Feeders desde el hub: no simulados" in n for n in ops.notes)
    e2e = dict(zip(isl, np.nanmean(ops.fields["e2e_days"].values, axis=0)))
    assert all(np.isfinite(e2e[i]) for i in ("san_cristobal", "isabela", "santa_cruz"))
    assert e2e["san_cristobal"] > e2e["santa_cruz"]                     # el feeder añade la espera en el hub y su viaje
    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    # feeder sincronizado (ops.feeder.sync = 1, Javi 16/12/2026): sale una vez por cada llegada del troncal al hub
    assert c.loc["feeder", "departures"] == pytest.approx(c.loc["principal", "departures"], abs=1)
    # sin sincronizar, sale por su propio calendario (cada 7 d)
    r0 = Registry(list(r.params) + [Param(id="ops.feeder.sync", base=0.0)])
    ops0 = operations.run(r0, plan, des, d)
    c0 = pd.DataFrame(ops0.calibration).groupby("line").mean(numeric_only=True)
    assert c0.loc["feeder", "departures"] == pytest.approx(365 / 7, abs=2)
    e2e0 = dict(zip(isl, np.nanmean(ops0.fields["e2e_days"].values, axis=0)))
    assert e2e["san_cristobal"] < e2e0["san_cristobal"]             # conectar con el troncal acorta la espera en el hub


def test_hub_islands_are_supplied_by_the_feeder(setup):
    """La carga que el troncal deja en el hub no abastece a su isla: en la traza del visor, la escala del troncal en el
    hub solo abastece a Santa Cruz (cruce del canal) y San Cristóbal, Isabela y Floreana se abastecen en las escalas
    del feeder, después de que el troncal descargue en el hub (Javi 16/12/2026)."""
    from gls.config.network_tables import load_network_tables
    from gls.config.registry import Param, Registry

    reg, d, _ = setup
    hub = "baltra_hub.baltra_multiproposito"
    ov = {"net.vessel.multiproposito.capacity_t": 6000.0, "net.vessel.multiproposito.payload_t": 3500.0,
          "net.vessel.multiproposito.speed_kn": 11.0, f"ops.prod.principal.{hub}.t_per_day": 2000.0,
          "ops.sched.principal.caraguay.G0.headway_days": 13.0, "ops.sched.principal.caraguay.G0.fleet": 2.0,
          "net.vessel.feeder.capacity_t": 2500.0, "net.vessel.feeder.payload_t": 900.0, "net.vessel.feeder.speed_kn": 10.0,
          f"ops.loadprod.feeder.{hub}.t_per_day": 800.0, f"ops.sched.feeder.{hub}.headway_days": 13.0}
    for node, opt in (("sc_muelle", "directo_muelle"), ("puerto_villamil", "feeder_desde_hub"), ("puerto_velasco_ibarra", "feeder_desde_hub")):
        ov[f"ops.prod.feeder.{node}.{opt}.t_per_day"] = 500.0
    r = Registry([p for p in reg.params if p.id not in ov] + [Param(id=k, base=v) for k, v in ov.items()])
    isl = d.fields["t"].coords["island"]
    base = dict(zip(isl, np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(r, d, "2-MP", 90)
    cfg = {**load_network_tables().preset("2-MP"), "family": "2"}
    plan = network.run(r, "2-MP", 0, base, des.design_demand_t_year, config=cfg)
    ops = operations.run(r, plan, des, d, n_sims=1)
    tr = [x for x in ops.trace if x["stage"].startswith("Escala ") and "islands" in x]
    at_hub = [x for x in tr if x["line"] == "principal" and x["node"] == "baltra_hub"]
    assert at_hub and all(set(filter(None, x["islands"].split(";"))) <= {"santa_cruz"} for x in at_hub)
    assert all({"san_cristobal", "isabela"} <= set(x["hub_islands"].split(";")) for x in at_hub if x["t"] > 0)
    fd = [x for x in tr if x["line"] == "feeder"]
    got = {i for x in fd for i in x["islands"].split(";") if i}
    assert {"san_cristobal", "isabela", "floreana"} <= got
    # cada viaje del feeder sale después de una descarga del troncal en el hub (los del calentamiento quedan fuera de la traza)
    hub_end = sorted(x["end_dis"] for x in at_hub)
    later = [x for x in fd if x["islands"] and x["start_dis"] > hub_end[0]]
    assert later and all(any(h <= x["start_dis"] for h in hub_end) for x in later)


def test_feeder_routes_have_all_distances(setup):
    """En cualquier configuración con hub (cualquier operación en San Cristóbal), el recorrido del feeder tiene todas
    sus distancias: antes faltaba muelle de San Cristóbal – Isabela/Floreana y la rotación salía vacía."""
    from gls.config.network_tables import load_network_tables
    from gls.network.engine import evaluate

    reg, d, _ = setup
    tb = load_network_tables()
    isl = d.fields["t"].coords["island"]
    base = dict(zip(isl, np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    for hub in ("baltra_lolo", "baltra_roro", "baltra_multiproposito"):
        for op_sc in ("offshore_actual", "directo_muelle"):
            cfg = {**tb.preset("2-MP"), "guayaquil": "G2", "hub": hub, "op_sc": op_sc}
            if not evaluate(tb, cfg).feasible:
                continue
            plan = network.run(reg, "x", 0, base, base, config={**cfg, "family": "2"})
            lines, _ = build_lines(reg, tb, plan, base)
            fd = next(ln for ln in lines if ln.role == "feeder")
            assert not any(math.isnan(s.nm_from_prev) for s in fd.patterns[0].stops), (hub, op_sc)
            assert not math.isnan(fd.patterns[0].nm_return), (hub, op_sc)
