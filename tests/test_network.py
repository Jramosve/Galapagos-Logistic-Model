"""Tests de B2 (D7): tablas, compatibilidad, rutas, flujos y fórmulas de flota."""
import math

import pytest

from gls.config.network_tables import load_network_tables
from gls.config.registry import Param, Registry, load_registry
from gls.config.scenario import load_scenario
from gls.network import run
from gls.network.engine import evaluate, explore
from gls.network.sizing import size

DEM = {"santa_cruz": 52000.0, "san_cristobal": 28000.0, "isabela": 7400.0, "floreana": 160.0}


@pytest.fixture(scope="module")
def tables():
    return load_network_tables()


@pytest.fixture(scope="module")
def reg():
    return load_registry()


def cfg(tables, base="A", **kw):
    return {**tables.preset(base), **kw}


def with_params(reg, **vals):
    extra = [Param(id=k.replace("__", "."), base=v, unit="", source="test", status="supuesto") for k, v in vals.items()]
    return Registry(reg.params + extra, reg.path, reg.columns)


# ------------------------------------------------------------------ tablas
def test_tables_validate(tables):
    assert tables.validate() == []


def test_route_paths_are_contiguous(tables):
    links = tables.links.set_index("id")
    for path in tables.routes["path"]:
        p = path.split(">")
        assert all(links.loc[a, "to"] == links.loc[b, "from"] for a, b in zip(p, p[1:])), path


# ------------------------------------------------------------ predefinidas
@pytest.mark.parametrize("cid,status", [("A", "viable"), ("A2", "viable"), ("A3", "viable"), ("A1", "condicionado_inversion"), ("C1", "requiere_estudio"),
                                        ("C2", "requiere_estudio"), ("B", "requiere_estudio"), ("B2", "requiere_estudio")])
def test_presets_status(tables, cid, status):
    ev = evaluate(tables, tables.preset(cid))
    assert ev.status == status, ev.violations
    assert not ev.redundant
    assert {k.split("|")[0] for k in ev.routes} >= {"santa_cruz", "san_cristobal", "isabela", "floreana"}


@pytest.mark.parametrize("cid", ["C1", "C2"])
def test_hub_routes_every_island_through_baltra(tables, cid):
    ev = evaluate(tables, tables.preset(cid))
    for isl in ("santa_cruz", "san_cristobal", "isabela", "floreana"):
        assert ev.routes[isl][0] == "L_or_bh"


def test_menu_has_the_six_alg_scenarios(tables):
    assert tables.menu_ids == ["A", "A1", "C1", "C2", "B", "B2"]


def test_simple_choices_reproduce_presets(tables):
    from gls.config.network_tables import compose
    sets = {"A": ("caraguay_actual", "convencional", "como_hoy"), "A1": ("caraguay_optimizado", "convencional", "como_hoy_optimizado"),
            "C1": ("caraguay_actual", "convencional", "hub_baltra"), "C2": ("puertogal_roro", "roro", "hub_baltra"),
            "B": ("puertogal_roro", "roro", "inversion_sc_sz"), "B2": ("puertogal_multi", "multiproposito", "como_hoy")}
    for cid, (g, m, p) in sets.items():
        assert compose({"guayaquil": g, "maritimo": m, "galapagos": p}) == tables.preset(cid), cid


def test_roro_terminal_only_serves_roro(tables):
    from gls.config.network_tables import compose
    ev = evaluate(tables, compose({"guayaquil": "puertogal_roro", "maritimo": "convencional", "galapagos": "como_hoy"}))
    assert ev.status == "inviable" and any(v.startswith("R15") for v in ev.violations)


# ------------------------------------------------------- incompatibilidades
@pytest.mark.parametrize("changes,fragment", [
    ({"buque_principal": "roro"}, "no puede transbordar"),                          # RoRo + offshore
    ({"buque_principal": "lolo", "guayaquil": "G2"}, "no puede transbordar"),       # LoLo sin grúas + offshore
    ({"buque_principal": "multiproposito", "op_sc": "directo_muelle"}, "atraque_directo@sc_muelle"),  # sin mejora de muelle
    ({"ruta3": "feeder_desde_hub"}, "R03"),                                          # feeder sin hub
    ({"op_sc": "offshore_optimizado"}, "R01"),                                       # optimizado sin gabarras nuevas
    ({"hub": "baltra_lolo", "op_sz": "offshore_actual"}, "R05"),
    ({"op_sz": "foo"}, "no es una opción"),
])
def test_incompatible_configs_are_rejected(tables, changes, fragment):
    ev = evaluate(tables, cfg(tables, "A", **changes))
    assert ev.status == "inviable"
    assert any(fragment in v for v in ev.violations), ev.violations


def test_roro_needs_ramp_at_origin(tables):
    ev = evaluate(tables, cfg(tables, "B", guayaquil="G0"))
    assert any("rampa_roro@caraguay" in v for v in ev.violations)


def test_roro_vessel_cannot_use_lolo_hub(tables):
    ev = evaluate(tables, cfg(tables, "C2", hub="baltra_lolo"))
    assert any("rampa_roro@baltra_hub" in v for v in ev.violations)


def test_unused_investment_is_flagged(tables):
    ev = evaluate(tables, cfg(tables, "A", infra_sc="rampa_roro"))
    assert ev.feasible and ev.redundant == ["infra_sc=rampa_roro"]


def test_new_combination_without_code(tables):
    """Combinación no predefinida: multipropósito con atraque directo en las dos islas."""
    ev = evaluate(tables, cfg(tables, "B2", op_sc="directo_muelle", infra_sc="mejora_muelle", op_sz="directo_muelle", infra_sz="mejora_muelle"))
    assert ev.feasible and ev.route_ids["santa_cruz"] == "r_sz_dd"
    assert any(s.startswith("S02") for s in ev.studies)


def test_explore_subset(tables):
    fixed = {k: v for k, v in tables.preset("A").items() if k not in ("op_sc", "infra_sc")}
    evs = list(explore(tables, fixed))
    combos = {(e.config["op_sc"], e.config["infra_sc"]) for e in evs}
    assert ("offshore_actual", "ninguna") in combos
    assert ("directo_muelle", "mejora_muelle") in combos and ("directo_muelle", "ninguna") not in combos
    assert all(e.feasible and not e.redundant for e in evs)


# ------------------------------------------------------------ flujos y flota
def test_flows_conserve_demand(tables, reg):
    for cid in tables.preset_ids:
        ev = evaluate(tables, tables.preset(cid))
        if ev.variants:
            continue                                      # el mixto tiene su propio test
        s = size(reg, tables, ev, DEM)
        firsts = {ev.routes[i][0] for i in DEM}          # varias islas comparten el primer enlace
        assert sum(s.link_flows_t[l] for l in firsts) == pytest.approx(sum(DEM.values())), cid


def test_calls_formula_and_nan_for_missing(tables, reg):
    ev = evaluate(tables, tables.preset("A3"))
    s = size(reg, tables, ev, DEM)
    main = next(v for v in s.vessels if v["role"] == "principal")
    assert main["calls_year"] == pytest.approx((DEM["santa_cruz"] + DEM["san_cristobal"]) / reg.get("net.vessel.convencional.payload_t"))
    assert main["vessels"] == pytest.approx(main["calls_year"] * main["rotation_days"] / 365)   # disponibilidad 100 % (Javi)
    assert not math.isnan(main["sea_days"])                              # derrotas del KML: navegación conocida
    assert "ops.offshore.work_hours_per_day" in s.pending


def test_fleet_formula_with_all_params(tables, reg):
    ev = evaluate(tables, tables.preset("A3"))
    r = with_params(reg, **{
        "net__vessel__convencional__speed_kn": 10, "net__vessel__convencional__availability": 0.9,
        "ops__time__port__principal__caraguay__G0": 4,
        "net__dist__caraguay__sc_fondeo__nm": 600, "net__dist__sc_fondeo__itabaca_fondeo__nm": 50,
        "net__dist__itabaca_fondeo__caraguay__nm": 620})
    s = size(r, tables, ev, DEM)
    main = next(v for v in s.vessels if v["role"] == "principal")
    sea = (600 + 50 + 620) / 10 / 24
    assert main["sea_days"] == pytest.approx(sea)
    port = sum(r.get(f"ops.time.port.principal.{n}") for n in ("caraguay.G0", "sc_fondeo.offshore_actual", "itabaca_fondeo.offshore_actual"))
    assert main["rotation_days"] == pytest.approx(sea + port)
    assert main["vessels"] == pytest.approx(main["calls_year"] * main["rotation_days"] / (365 * 0.9))


def test_barge_formula(tables, reg):
    """Gabarras = ⌈(t por escala / capacidad) × ciclo / (días de descarga × horas al día)⌉."""
    ev = evaluate(tables, tables.preset("A3"))
    s0 = size(reg, tables, ev, DEM)
    assert "ops.offshore.work_hours_per_day" in s0.pending
    assert all(math.isnan(b["barges_required"]) for b in s0.barges)
    r = with_params(reg, ops__offshore__work_hours_per_day=12)
    s = size(r, tables, ev, DEM)
    b = next(x for x in s.barges if x["anchorage"] == "sc_fondeo")
    main = next(v for v in s.vessels if v["role"] == "principal")
    t_call = DEM["san_cristobal"] / main["calls_year"]
    cap = reg.get("net.barge.gabarras_actuales.capacity_containers") * reg.get("net.unit.t_per_container")
    window = reg.get("ops.time.port.principal.sc_fondeo.offshore_actual.discharge")   # ventana = días de descarga
    assert b["trips_per_call"] == pytest.approx(t_call / cap)
    assert b["barges_required"] == math.ceil(t_call / cap * reg.get("ops.barge.sc_fondeo.cycle_hours") / (window * 12))


def test_point_to_point_itinerary(tables, reg):
    """Punto a punto: un bucle por isla; las escalas totales no cambian y cada isla tiene su rotación."""
    ev = evaluate(tables, tables.preset("A2"))
    assert ev.feasible and ev.route_ids["santa_cruz"] == "r_sz_p2p_off"
    s = size(reg, tables, ev, DEM)
    main = [v for v in s.vessels if v["role"] == "principal"]
    assert sorted(v["islands"][0] for v in main) == ["san_cristobal", "santa_cruz"]
    multi = size(reg, tables, evaluate(tables, tables.preset("A3")), DEM)
    assert sum(v["calls_year"] for v in main) == pytest.approx(
        next(v for v in multi.vessels if v["role"] == "principal")["calls_year"])
    sc = next(v for v in main if v["islands"] == ["san_cristobal"])
    assert set(sc["legs"]) == {"L_or_scf", "L_scf_or"}
    assert not math.isnan(sc["sea_days"])            # 600 nm ida y vuelta conocidos
    assert evaluate(tables, cfg(tables, "C1", itinerario="punto_a_punto")).status == "inviable"


def test_draft_restriction(tables, reg):
    ev = evaluate(tables, tables.preset("A3"))
    r = with_params(reg, net__vessel__convencional__draft_m=8, net__node__sc_fondeo__draft_m=6)
    assert any("Calado" in v for v in size(r, tables, ev, DEM).violations)


# -------------------------------------------------------- bloque y escenario
def test_block_returns_plan(tables, reg):
    p = run(reg, "C1", 0, DEM, tables=tables)
    assert not p.stub and p.family == "C" and p.validate() == []
    assert {v["role"] for v in p.vessels} == {"principal", "feeder"}
    assert p.infra_needs and p.pending_inputs


def test_custom_config_in_scenario(tables, reg):
    sc = load_scenario("base")
    sc.network_configs = {"D2": {"base": "B2", "op_sz": "directo_muelle", "infra_sz": "mejora_muelle"}}
    sc.alternatives = ["A", "D2"]
    c = sc.network_config("D2", tables)
    p = run(reg, "D2", 0, DEM, config=c, tables=tables)
    assert p.family == "B" and p.status == "requiere_estudio" and p.validate() == []
    from gls.checks.scenario_checks import check_alternatives

    assert not check_alternatives(sc).failed
    sc.network_configs["D2"]["op_sz"] = "roro_rampa"
    assert check_alternatives(sc).failed


def test_mixed_itinerary(tables, reg):
    """Mixto: f de la carga en viajes a las dos islas y 1 − f en viajes a una isla."""
    ev = evaluate(tables, tables.preset("A"))
    assert ev.status == "viable" and set(ev.variants) == {"multiescala", "punto_a_punto"}
    s0 = size(reg, tables, ev, DEM)
    assert "net.itinerary.multistop_share" not in s0.pending          # dato del itinerario SPTMF
    cal = next(c for c in s0.calibration if c["role"] == "principal")
    assert cal["model_calls"] == pytest.approx((DEM["santa_cruz"] + DEM["san_cristobal"]) / reg.get("net.vessel.convencional.payload_t"))
    r = with_params(reg, net__itinerary__multistop_share=0.6)
    s = size(r, tables, ev, DEM)
    assert s.link_flows_t["L_scf_itf"] == pytest.approx(0.6 * DEM["santa_cruz"])
    assert s.link_flows_t["L_or_itf"] == pytest.approx(0.4 * DEM["santa_cruz"])
    assert s.link_flows_t["L_or_scf"] == pytest.approx(DEM["san_cristobal"] + 0.6 * DEM["santa_cruz"])
    main = [v for v in s.vessels if v["role"] == "principal"]
    assert {v["itinerary"] for v in main} == {"multiescala", "punto_a_punto"}
    assert sum(v["calls_year"] for v in main) == pytest.approx(cal["model_calls"])
    r3 = [v for v in s.vessels if v["role"] == "ruta3"]
    assert len(r3) == 1 and r3[0]["t_year"] == pytest.approx(DEM["isabela"] + DEM["floreana"])


def test_map_geometry_starts_at_from_node():
    """Las polilíneas del mapa empiezan en el nodo de salida (el KML puede estar dibujado al revés)."""
    import pandas as pd

    from gls.config.sources.kml_network import NET, haversine_km, node_coords

    g = pd.read_csv(NET / "map_geometry.csv").sort_values(["from", "to", "seq"])
    xy = node_coords()
    for (a, b), d in g.groupby(["from", "to"]):
        first, last = (d.iloc[0]["lat"], d.iloc[0]["lon"]), (d.iloc[-1]["lat"], d.iloc[-1]["lon"])
        assert haversine_km(first, xy[a]) <= haversine_km(last, xy[a]), (a, b)
    road = g[(g["from"] == "sc_muelle") & (g["to"] == "sc_desconsolidacion")]
    assert haversine_km((road.iloc[0]["lat"], road.iloc[0]["lon"]), xy["sc_muelle"]) < 0.05


def test_new_terminal_joins_caraguay_route():
    """La terminal nueva de PuertoGal sale al río y entra en la derrota de Caraguay, sin pasar por Caraguay."""
    import pandas as pd

    from gls.config.sources.kml_network import NET, haversine_km, node_coords

    g = pd.read_csv(NET / "map_geometry.csv")
    xy = node_coords()
    d = g[(g["from"] == "gye_terminal_nueva") & (g["to"] == "sc_fondeo")].sort_values("seq")
    assert len(d) > 3
    assert all(haversine_km((r.lat, r.lon), xy["caraguay"]) > 0.5 for r in d.itertuples())


def test_drayage_to_origin_carries_all_cargo():
    """El porteo PuertoGal → Caraguay lleva toda la carga que embarca en Caraguay (antes salía a 0 t)."""
    from gls.config.scenario import load_scenario
    from gls.network import run

    reg = load_scenario("base").resolved_registry()
    d = {"santa_cruz": 52000.0, "san_cristobal": 28000.0, "isabela": 7500.0, "floreana": 180.0}
    legs = {l["link"]: l["t_year_base"] for l in run(reg, "A", 0, d, d).legs}
    assert legs["L_pg_cg"] == pytest.approx(sum(d.values()))
    legs = {l["link"]: l["t_year_base"] for l in run(reg, "B", 0, d, d).legs}       # RoRo en PuertoGal; Ruta 3 por Caraguay
    assert legs["L_pg_gn"] == pytest.approx(80000.0) and legs["L_pg_cg"] == pytest.approx(7680.0)
