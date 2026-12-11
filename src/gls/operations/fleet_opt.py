"""Dimensionamiento de flota y calendario de una línea (B3): buque tipo, escalas al año, intervalo y número de buques.

Dos modos (el usuario fija una variable y el modelo calcula la otra):
1. **Buque tipo fijado** (capacidad C):  N = max(⌈D·(1 + z·CV) / (C·u)⌉ , ⌈365 / H_max⌉)  escalas/año.
2. **Escalas fijadas** (N o intervalo H): capacidad necesaria C = D/N · (1 + z·CV) / u; se elige el menor buque
   tipo del catálogo que la cubre.
En los dos: H = 365/N; rotación R = carga en origen + navegación + Σ escalas; buques n = ⌈R / H⌉.

D = demanda de la línea en el año de diseño (t/año); u = ocupación máxima de diseño; z·CV = punta de la escala
(CV de la carga por escala de la serie SPTMF). Todo se lee del registro o lo fija el usuario; si falta un dato, NaN.

Tiempo en Guayaquil: carga = carga por escala ÷ productividad de carga; descarga del retorno (vacíos) = carga por
escala ÷ productividad de descarga en Guayaquil (en t equivalentes; si falta, 0 y se indica). Espera en Guayaquil por
viaje = buques × intervalo − rotación: el buque llega antes de su zarpe programado y espera.

3. **Mínima espera** (`solve_min_wait`): con el buque fijado, recorre las escalas al año factibles y elige la de menos
   buques y, a igualdad, la de menos días de buque parado al año (espera en Guayaquil).

La exploración (`frontier`) recorre catálogo × escalas y marca las combinaciones factibles; sin costes (B4) el
criterio es el mínimo de buques y, a igualdad, la menor capacidad total (buques × capacidad). La configuración
elegida se valida después con la simulación SimPy (B3) pasando sus valores como overrides del registro.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from .patterns import Line

NAN = float("nan")


@dataclass
class VesselSpec:
    id: str
    label: str
    type: str
    capacity_t: float
    speed_kn: float
    capacity_teu: float = NAN
    draft_m: float = NAN
    loa_m: float = NAN


def port_fit(vessel: VesselSpec, nodes: list[str], limits: dict[str, tuple[float, float]]) -> list[str]:
    """Puertos de la ruta en los que el buque no cabe (calado o eslora por encima del máximo). Un dato desconocido
    (del buque o del puerto) no descarta: queda como estudio pendiente."""
    out = []
    for n in nodes:
        dmax, lmax = limits.get(n, (NAN, NAN))
        if not (_nan(vessel.draft_m) or _nan(dmax)) and vessel.draft_m > dmax:
            out.append(f"{n}: calado {vessel.draft_m:g} m > {dmax:g} m")
        if not (_nan(vessel.loa_m) or _nan(lmax)) and vessel.loa_m > lmax:
            out.append(f"{n}: eslora {vessel.loa_m:g} m > {lmax:g} m")
    return out


@dataclass
class Design:
    vessel: str
    capacity_t: float
    calls_year: float
    headway_days: float
    cargo_per_call_t: float
    design_cargo_t: float
    load_factor_mean: float
    load_days: float
    sea_days: float
    unload_days: float
    stop_days: float
    rotation_days: float
    fleet: float
    vessel_days_used: float
    fleet_utilization: float
    feasible_capacity: bool
    feasible_service: bool
    binding: str
    wait_origin_days: float = NAN        # espera en Guayaquil por viaje (buques × intervalo − rotación)
    idle_days_year: float = NAN          # días de buque parado al año (toda la flota)

    def as_dict(self):
        return asdict(self)


def _nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def route_days(line: Line, cargo_by_island: dict[str, float], speed_kn: float, load_t_per_day: float,
               min_load_days: float = 0.0, unload_t_per_day: float = NAN) -> tuple[float, float, float]:
    """(días en Guayaquil cargando y descargando el retorno, navegación, escalas) de un viaje con esa carga.
    Usa el primer patrón de la línea."""
    p = line.patterns[0]
    cargo = sum(cargo_by_island.get(i, 0.0) for i in p.islands)
    load = max(min_load_days, cargo / load_t_per_day) if not _nan(load_t_per_day) else NAN
    load += cargo / unload_t_per_day if not _nan(unload_t_per_day) and unload_t_per_day > 0 else 0.0
    sea = (sum(s.nm_from_prev for s in p.stops) + p.nm_return) / speed_kn / 24
    stops = 0.0
    for s in p.stops:
        t_here = sum(cargo_by_island.get(i, 0.0) for i in s.islands)
        dis = max(s.min_stay_days, t_here / s.prod_t_per_day) if s.islands else s.min_stay_days
        stops += dis + s.dwell_days + s.return_call_days
    return load, sea, stops


def evaluate(line: Line, demand_t: dict[str, float], vessel: VesselSpec, calls_year: float, load_t_per_day: float,
             max_load_factor: float, peak: float, max_headway: float, unload_t_per_day: float = NAN) -> Design:
    """Indicadores de una combinación buque × escalas/año. `peak` = 1 + z·CV."""
    isl = line.patterns[0].islands
    D = sum(demand_t.get(i, NAN) for i in isl)
    cargo_call = D / calls_year
    per_isl = {i: demand_t.get(i, NAN) / calls_year for i in isl}
    load, sea, stops = route_days(line, per_isl, vessel.speed_kn, load_t_per_day, unload_t_per_day=unload_t_per_day)
    unload = cargo_call / unload_t_per_day if not _nan(unload_t_per_day) and unload_t_per_day > 0 else 0.0
    rot = load + sea + stops
    H = 365 / calls_year
    fleet = math.ceil(rot / H - 1e-9) if not (_nan(rot) or _nan(H)) else NAN
    design = cargo_call * peak
    cap_ok = (not _nan(vessel.capacity_t)) and design <= vessel.capacity_t * max_load_factor * (1 + 1e-9)
    srv_ok = _nan(max_headway) or H <= max_headway + 1e-9
    binding = "capacidad" if not cap_ok else ("servicio" if not srv_ok else "")
    return Design(vessel=vessel.label, capacity_t=vessel.capacity_t, calls_year=calls_year, headway_days=H,
                  cargo_per_call_t=cargo_call, design_cargo_t=design,
                  load_factor_mean=cargo_call / vessel.capacity_t if not _nan(vessel.capacity_t) else NAN,
                  load_days=load, sea_days=sea, unload_days=unload, stop_days=stops, rotation_days=rot, fleet=fleet,
                  vessel_days_used=calls_year * rot, fleet_utilization=calls_year * rot / (fleet * 365) if fleet else NAN,
                  feasible_capacity=cap_ok, feasible_service=srv_ok, binding=binding,
                  wait_origin_days=max(0.0, fleet * H - rot) if not _nan(fleet) else NAN,
                  idle_days_year=max(0.0, fleet * 365 - calls_year * rot) if not _nan(fleet) else NAN)


def min_calls(line: Line, demand_t: dict[str, float], vessel: VesselSpec, max_load_factor: float, peak: float,
              max_headway: float) -> tuple[float, float]:
    """(escalas mínimas por capacidad del buque, escalas mínimas por intervalo máximo)."""
    D = sum(demand_t.get(i, NAN) for i in line.patterns[0].islands)
    n_cap = math.ceil(D * peak / (vessel.capacity_t * max_load_factor)) if not (_nan(vessel.capacity_t) or _nan(D)) else NAN
    n_srv = math.ceil(365 / max_headway - 1e-9) if not _nan(max_headway) else 1
    return n_cap, n_srv


def solve_for_vessel(line: Line, demand_t: dict[str, float], vessel: VesselSpec, load_t_per_day: float,
                     max_load_factor: float, peak: float, max_headway: float, unload_t_per_day: float = NAN) -> Design:
    """Modo 1: buque fijado → escalas mínimas que cumplen capacidad y servicio."""
    n_cap, n_srv = min_calls(line, demand_t, vessel, max_load_factor, peak, max_headway)
    if _nan(n_cap):
        return evaluate(line, demand_t, vessel, float(n_srv), load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)
    d = evaluate(line, demand_t, vessel, float(max(n_cap, n_srv)), load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)
    d.binding = "capacidad del buque" if n_cap >= n_srv else "intervalo máximo (servicio)"
    return d


def solve_min_wait(line: Line, demand_t: dict[str, float], vessel: VesselSpec, load_t_per_day: float,
                   max_load_factor: float, peak: float, max_headway: float, unload_t_per_day: float = NAN,
                   extra_calls: int = 120, min_load_factor: float = 0.0) -> Design:
    """Modo 3: buque fijado → escalas al año con el mínimo de buques y, a igualdad, la mínima espera en Guayaquil
    (días de buque parado al año). Recorre desde las escalas mínimas hasta `extra_calls` más. `min_load_factor`
    evita que la espera se reduzca a base de escalas casi vacías (ocupación media mínima por escala)."""
    n_cap, n_srv = min_calls(line, demand_t, vessel, max_load_factor, peak, max_headway)
    n0 = int(max(n_srv, 1 if _nan(n_cap) else n_cap))
    best = None
    for n in range(n0, n0 + extra_calls + 1):
        d = evaluate(line, demand_t, vessel, float(n), load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)
        if not (d.feasible_capacity and d.feasible_service) or _nan(d.fleet):
            continue
        if min_load_factor and not _nan(d.load_factor_mean) and d.load_factor_mean < min_load_factor and n > n0:
            break                                       # más escalas solo vacían más el buque
        if best is None or (d.fleet, round(d.idle_days_year, 6)) < (best.fleet, round(best.idle_days_year, 6)):
            best = d
    if best is None:
        return solve_for_vessel(line, demand_t, vessel, load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)
    best.binding = "mínima espera en Guayaquil"
    return best


def required_capacity(line: Line, demand_t: dict[str, float], calls_year: float, max_load_factor: float, peak: float) -> float:
    D = sum(demand_t.get(i, NAN) for i in line.patterns[0].islands)
    return D / calls_year * peak / max_load_factor


def solve_for_calls(line: Line, demand_t: dict[str, float], calls_year: float, catalog: list[VesselSpec],
                    load_t_per_day: float, max_load_factor: float, peak: float, max_headway: float,
                    unload_t_per_day: float = NAN) -> tuple[float, Design | None]:
    """Modo 2: escalas fijadas → capacidad necesaria y menor buque tipo del catálogo que la cubre."""
    need = required_capacity(line, demand_t, calls_year, max_load_factor, peak)
    ok = sorted([v for v in catalog if not _nan(v.capacity_t) and v.capacity_t >= need], key=lambda v: v.capacity_t)
    if not ok:
        return need, None
    return need, evaluate(line, demand_t, ok[0], calls_year, load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)


def frontier(line: Line, demand_t: dict[str, float], catalog: list[VesselSpec], calls_range: range, load_t_per_day: float,
             max_load_factor: float, peak: float, max_headway: float) -> list[dict]:
    """Todas las combinaciones catálogo × escalas/año, con su factibilidad y la marca de óptimo."""
    rows = []
    for v in catalog:
        if _nan(v.capacity_t) or _nan(v.speed_kn):
            continue
        for n in calls_range:
            d = evaluate(line, demand_t, v, float(n), load_t_per_day, max_load_factor, peak, max_headway)
            rows.append({**d.as_dict(), "vessel_id": v.id, "feasible": bool(d.feasible_capacity and d.feasible_service),
                         "optimal": False})
    feas = [r for r in rows if r["feasible"] and not _nan(r["fleet"])]
    if feas:
        best = min(feas, key=lambda r: (r["fleet"], r["fleet"] * r["capacity_t"], r["calls_year"]))
        best["optimal"] = True
    return rows


def transshipment_profile(line: Line, demand_t: dict[str, float], calls_year: float, t_per_container: float,
                          containers_per_trip: float, cycle_hours: dict[str, float], barges: dict[str, float],
                          offshore_nodes: set[str]) -> list[dict]:
    """Coste operativo del transbordo en gabarra por escala en fondeo: viajes, horas, días de buque fondeado y
    manipulaciones extra, con la carga de la línea a `calls_year` escalas."""
    rows = []
    p = line.patterns[0]
    for s in p.stops:
        if s.node not in offshore_nodes or not s.islands:
            continue
        t_call = sum(demand_t.get(i, NAN) for i in s.islands) / calls_year
        cont = t_call / t_per_container
        trips = cont / containers_per_trip
        hours = trips * cycle_hours.get(s.node, NAN)
        dis = max(s.min_stay_days, t_call / s.prod_t_per_day)
        stay = dis + s.dwell_days + s.return_call_days
        rows.append({"node": s.node, "islands": s.islands, "t_per_call": t_call, "containers_per_call": cont,
                     "barge_trips_per_call": trips, "barge_hours_per_call": hours, "barges": barges.get(s.node, NAN),
                     "hours_per_day_needed": hours / (dis * barges[s.node]) if barges.get(s.node) and dis > 0 else NAN,
                     "discharge_days": dis, "stay_days": stay, "vessel_days_year": stay * calls_year,
                     "extra_handlings_per_container": 1})      # buque → gabarra → muelle (frente a buque → muelle)
    return rows


def discharge_rate(barges: float, containers_per_trip: float, t_per_container: float, barge_cycle_min: float,
                   trucks: float, truck_cycle_min: float, hours_per_day: float) -> dict:
    """Ritmo de descarga en fondeo (t/h y t/día) = mínimo entre la gabarra y los camiones, por las horas de trabajo.
    Un dato desconocido del camión (NaN) lo deja fuera del mínimo (no limita) y se indica."""
    barge_th = barges * containers_per_trip * t_per_container / (barge_cycle_min / 60)
    truck_th = trucks * t_per_container / (truck_cycle_min / 60) if not (_nan(trucks) or _nan(truck_cycle_min)) else NAN
    lim = min((x for x in (barge_th, truck_th) if not _nan(x)), default=NAN)
    return {"barge_t_per_h": barge_th, "truck_t_per_h": truck_th, "t_per_h": lim,
            "t_per_day": lim * hours_per_day, "h_per_t": 1 / lim if lim else NAN,
            "bottleneck": "gabarra" if _nan(truck_th) or barge_th <= truck_th else "camiones"}


def evaluate_fleet(line: Line, demand_t: dict[str, float], vessel: VesselSpec, calls_year: float, fleet: float,
                   load_t_per_day: float, max_load_factor: float, peak: float, max_headway: float,
                   unload_t_per_day: float = NAN) -> Design:
    """Modo 0 (flota actual): buques y calendario fijados (los de hoy). Cumple si la flota da para el calendario
    (buques × intervalo ≥ rotación) y, si se conoce la capacidad, si la carga por escala cabe en el buque."""
    d = evaluate(line, demand_t, vessel, calls_year, load_t_per_day, max_load_factor, peak, max_headway, unload_t_per_day)
    H, rot = d.headway_days, d.rotation_days
    d.fleet = fleet
    d.wait_origin_days = max(0.0, fleet * H - rot) if not _nan(rot) else NAN
    d.idle_days_year = max(0.0, fleet * 365 - calls_year * rot) if not _nan(rot) else NAN
    d.fleet_utilization = calls_year * rot / (fleet * 365) if fleet and not _nan(rot) else NAN
    fleet_ok = not _nan(rot) and fleet * H >= rot - 1e-9
    d.feasible_capacity = d.feasible_capacity or _nan(vessel.capacity_t)       # capacidad desconocida: no se juzga
    d.feasible_service = d.feasible_service and fleet_ok
    d.binding = ("" if fleet_ok else "la flota actual no da para el calendario (buques × intervalo < rotación)") or d.binding
    return d
