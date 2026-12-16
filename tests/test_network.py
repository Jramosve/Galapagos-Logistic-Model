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


def cfg(tables, base="1-MP", **kw):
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


# ------------------------------------------------- 4 cadenas × 3 buques (Javi 16/12/2026, sin transbordo en alta mar)
VIABLE = {"1-MP": "viable", "2-MP": "requiere_estudio",
          "3-MP": "requiere_estudio", "3-RORO": "requiere_estudio", "3-LOLO": "requiere_estudio",
          "4-MP": "requiere_estudio", "4-RORO": "requiere_estudio", "4-LOLO": "requiere_estudio"}
INVIABLE = ("1-RORO", "1-LOLO", "2-RORO", "2-LOLO")


def test_twelve_cases_four_chains_three_vessels(tables):
    a = tables.alternatives
    assert len(a) == 12 and sorted(set(a["alternativa"])) == ["1", "2", "3", "4"]
    assert sorted(set(a["buque"])) == ["lolo", "multiproposito", "roro"]
    assert set(VIABLE) | set(INVIABLE) == set(a["config_id"])
    assert tables.menu_ids == [c for c in a["config_id"] if c not in INVIABLE]   # menú: los 8 viables
    assert set(tables.options("buque_principal")) == {"multiproposito", "roro", "lolo"}


@pytest.mark.parametrize("cid,status", sorted(VIABLE.items()))
def test_viable_cases(tables, cid, status):
    ev = evaluate(tables, tables.preset(cid))
    assert ev.status == status, ev.violations
    assert not ev.redundant
    assert {k.split("|")[0] for k in ev.routes} >= {"santa_cruz", "san_cristobal", "isabela", "floreana"}


@pytest.mark.parametrize("cid", ["1-RORO", "1-LOLO"])
def test_roro_and_lolo_cannot_transship_at_anchor(tables, cid):
    """Sin muelles adecuados (operativa actual) la descarga es en fondeo: solo cabe el multipropósito."""
    ev = evaluate(tables, tables.preset(cid))
    assert ev.status == "inviable" and any("no puede transbordar" in v for v in ev.violations), ev.violations


@pytest.mark.parametrize("cid", ["2-RORO", "2-LOLO"])
def test_baltra_alone_keeps_guayaquil_as_today(tables, cid):
    """Alternativa 2: Guayaquil como hoy (Caraguay); RoRo y LoLo necesitan la terminal nueva de la cadena 3."""
    ev = evaluate(tables, tables.preset(cid))
    assert tables.preset(cid)["guayaquil"] == "G0"
    assert ev.status == "inviable" and any("@caraguay" in v for v in ev.violations), ev.violations


@pytest.mark.parametrize("cid", ["2-MP", "3-MP", "3-RORO", "3-LOLO"])
def test_hub_routes_every_island_through_baltra(tables, cid):
    ev = evaluate(tables, tables.preset(cid))
    for isl in ("santa_cruz", "san_cristobal", "isabela", "floreana"):
        assert ev.routes[isl][0] == "L_or_bh"


@pytest.mark.parametrize("cid", sorted(VIABLE))
def test_new_chains_never_transship_at_anchor(tables, cid):
    """Javi 16/12/2026: salvo la operativa actual, ninguna cadena descarga en fondeo (tampoco el feeder de Baltra)."""
    ev = evaluate(tables, tables.preset(cid))
    nodes = {tables.link(l)["to"] for p in ev.routes.values() for l in p}
    assert (cid == "1-MP") == any(n.endswith("_fondeo") for n in nodes), nodes


@pytest.mark.parametrize("vessel,cap", [("roro", "rampa_roro"), ("lolo", "grua_lolo")])
def test_island_berths_follow_the_vessel(tables, vessel, cap):
    """Cadena 4: la adecuación de los muelles de San Cristóbal y Santa Cruz da lo que exige el buque."""
    ev = evaluate(tables, tables.preset(f"4-{vessel.upper()}"))
    assert {f"{cap}@sc_muelle", f"{cap}@itabaca_muelle"} <= ev.required <= ev.provided
    assert ev.route_ids["santa_cruz"] == "r_sz_dd"


def test_roro_terminal_only_serves_roro(tables):
    ev = evaluate(tables, cfg(tables, "4-RORO", buque_principal="multiproposito", op_sc="directo_muelle", op_sz="directo_muelle",
                              infra_sc="mejora_muelle", infra_sz="mejora_muelle"))
    assert ev.status == "inviable" and any(v.startswith("R15") for v in ev.violations)


# ------------------------------------------------------- incompatibilidades
@pytest.mark.parametrize("changes,fragment", [
    ({"buque_principal": "roro"}, "no puede transbordar"),                          # RoRo + offshore
    ({"buque_principal": "lolo", "guayaquil": "G2"}, "no puede transbordar"),       # LoLo sin grúas + offshore
    ({"buque_principal": "multiproposito", "op_sc": "directo_muelle"}, "atraque_directo@sc_muelle"),  # sin mejora de muelle
    ({"ruta3": "feeder_desde_hub"}, "R03"),                                          # feeder sin hub
    ({"hub": "baltra_lolo", "op_sz": "offshore_actual"}, "R05"),
    ({"op_sz": "foo"}, "no es una opción"),
])
def test_incompatible_configs_are_rejected(tables, changes, fragment):
    ev = evaluate(tables, cfg(tables, "1-MP", **changes))
    assert ev.status == "inviable"
    assert any(fragment in v for v in ev.violations), ev.violations


def test_roro_needs_ramp_at_origin(tables):
    ev = evaluate(tables, cfg(tables, "4-RORO", guayaquil="G0"))
    assert any("rampa_roro@caraguay" in v for v in ev.violations)


def test_roro_vessel_cannot_use_lolo_hub(tables):
    ev = evaluate(tables, cfg(tables, "3-RORO", hub="baltra_lolo"))
    assert any("rampa_roro@baltra_hub" in v for v in ev.violations)


def test_unused_investment_is_flagged(tables):
    ev = evaluate(tables, cfg(tables, "1-MP", infra_sc="rampa_roro"))
    assert ev.feasible and ev.redundant == ["infra_sc=rampa_roro"]


def test_island_berths_need_study(tables):
    """Alternativa 4 con multipropósito: atraque directo en las dos islas, sujeto a batimetría y autorización DPNG."""
    ev = evaluate(tables, tables.preset("4-MP"))
    assert ev.feasible and ev.route_ids["santa_cruz"] == "r_sz_dd"
    assert any(s.startswith("S02") for s in ev.studies)


def test_explore_subset(tables):
    fixed = {k: v for k, v in tables.preset("1-MP").items() if k not in ("op_sc", "infra_sc")}
    evs = list(explore(tables, fixed))
    combos = {(e.config["op_sc"], e.config["infra_sc"]) for e in evs}
    assert ("offshore_actual", "ninguna") in combos
    assert ("directo_muelle", "mejora_muelle") in combos and ("directo_muelle", "ninguna") not in combos
    assert all(e.feasible and not e.redundant for e in evs)


# ------------------------------------------------------------ flujos y flota
def test_flows_conserve_demand(tables, reg):
    for cid in tables.preset_ids:
        ev = evaluate(tables, tables.preset(cid))
        if not ev.feasible:
            continue
        s = size(reg, tables, ev, DEM)
        firsts = {ev.routes[i][0] for i in DEM}          # varias islas comparten el primer enlace
        assert sum(s.link_flows_t[l] for l in firsts) == pytest.approx(sum(DEM.values())), cid


def test_calls_formula_and_nan_for_missing(tables, reg):
    ev = evaluate(tables, tables.preset("1-MP"))
    s = size(reg, tables, ev, DEM)
    main = next(v for v in s.vessels if v["role"] == "principal")
    assert main["calls_year"] == pytest.approx((DEM["santa_cruz"] + DEM["san_cristobal"]) / reg.get("net.vessel.multiproposito.payload_t"))
    assert main["vessels"] == pytest.approx(main["calls_year"] * main["rotation_days"] / 365)   # disponibilidad 100 % (Javi)
    assert not math.isnan(main["sea_days"])                              # derrotas del KML: navegación conocida
    assert "ops.offshore.work_hours_per_day" in s.pending


def test_fleet_formula_with_all_params(tables, reg):
    ev = evaluate(tables, tables.preset("1-MP"))
    r = with_params(reg, **{
        "net__vessel__multiproposito__speed_kn": 10, "net__vessel__multiproposito__availability": 0.9,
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
    ev = evaluate(tables, tables.preset("1-MP"))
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


def test_draft_restriction(tables, reg):
    ev = evaluate(tables, tables.preset("1-MP"))
    r = with_params(reg, net__vessel__multiproposito__draft_m=8, net__node__sc_fondeo__draft_m=6)
    assert any("Calado" in v for v in size(r, tables, ev, DEM).violations)


# -------------------------------------------------------- bloque y escenario
def test_block_returns_plan(tables, reg):
    p = run(reg, "2-MP", 0, DEM, tables=tables)
    assert not p.stub and p.family == "2" and p.validate() == []
    assert {v["role"] for v in p.vessels} == {"principal", "feeder"}
    assert p.infra_needs and p.pending_inputs


def test_scenario_only_accepts_the_twelve_cases(tables):
    from gls.checks.scenario_checks import check_alternatives

    sc = load_scenario("base")
    assert set(sc.alternatives) == {k for k, v in VIABLE.items()}
    assert not check_alternatives(sc).failed
    sc.alternatives = ["1-MP", "A1"]
    assert check_alternatives(sc).failed
    sc.alternatives = ["1-MP", "2-RORO"]                     # inviable
    assert check_alternatives(sc).failed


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
    legs = {l["link"]: l["t_year_base"] for l in run(reg, "1-MP", 0, d, d).legs}
    assert legs["L_pg_cg"] == pytest.approx(sum(d.values()))
    legs = {l["link"]: l["t_year_base"] for l in run(reg, "4-RORO", 0, d, d).legs}  # RoRo en PuertoGal, sin Ruta 3 ni Caraguay
    assert legs["L_pg_gn"] == pytest.approx(sum(d.values())) and legs.get("L_pg_cg", 0.0) == 0.0


@pytest.mark.parametrize("cid", ["4-MP", "4-RORO", "4-LOLO"])
def test_alt6_ships_isabela_and_floreana_through_san_cristobal(tables, cid):
    """Cadena 4 (Javi, 11/12/2026; antes alternativa 6): sin Ruta 3; la carga de Isabela y Floreana se descarga en San Cristóbal y sigue en feeder con atraque directo."""
    ev = evaluate(tables, tables.preset(cid))
    for isl, leg in (("isabela", "L_scm_pv"), ("floreana", "L_scm_pvi")):
        assert ev.routes[isl][:2] == ["L_or_scm", leg]
    assert "almacen@sc_muelle" in ev.required
    assert not any(tables.link(l)["mode"] == "maritimo_ruta3" for p in ev.routes.values() for l in p)


def test_alt6_needs_the_san_cristobal_berth(tables):
    ev = evaluate(tables, cfg(tables, "1-MP", ruta3="feeder_desde_sc"))
    assert ev.status == "inviable" and any("atraque_directo@sc_muelle" in v for v in ev.violations)
