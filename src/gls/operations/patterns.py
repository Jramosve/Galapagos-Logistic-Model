"""Traducción del plan de servicio de B2 a «líneas» simulables por B3.

Una línea es un servicio de buques de un mismo rol (principal, ruta3) que zarpa del puerto de origen según
un calendario (intervalo entre zarpes) con una flota dada y recorre uno o varios patrones de escalas
(p. ej. multiescala San Cristóbal → Santa Cruz, o punto a punto). Todos los parámetros se leen del registro;
si falta alguno queda en NaN y en `pending`.

Ids que usa (rol, nodo de origen, opción de la decisión que gobierna el nodo):
- ops.sched.<rol>.<origen>.<opción>.headway_days / .fleet   (si faltan: intervalo y flota derivados de la demanda)
- ops.load.<rol>.<origen>.<opción>.days, ops.reception.<rol>.<origen>.<opción>.days (en la terminal nueva, la regla
  de recepción por tipo de carga `ops.recv.*`, módulo `reception`)
- ops.prod.<rol>.<nodo>.<opción>.t_per_day                  (descarga)
- ops.dwell.<rol>.<nodo>.<opción>.days, ops.min_stay.…, ops.return_call.…   (opcionales: 0 si faltan)
- net.vessel.<tipo>.speed_kn / payload_t / capacity_t, net.dist.<a>.<b>.nm
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from gls.config.network_tables import MODE_VESSEL_ROLE, NetworkTables, split
from gls.config.registry import Registry

from . import landside

NAN = float("nan")
ROLE_MODE = {"principal": "maritimo_principal", "ruta3": "maritimo_ruta3"}


@dataclass
class Stop:
    node: str
    islands: list[str]
    option: str
    nm_from_prev: float
    prod_t_per_day: float
    dwell_days: float = 0.0
    min_stay_days: float = 0.0
    return_call_days: float = 0.0
    landside: object = None           # eslabón muelle → centro en camión (gls.operations.landside.Landside)


@dataclass
class Pattern:
    itinerary: str
    islands: list[str]
    stops: list[Stop]
    nm_return: float
    weight: float


@dataclass
class Line:
    role: str
    vessel_type: str
    origin: str
    origin_option: str
    headway_days: float
    fleet: float
    load_days: float
    reception_days: float
    speed_kn: float
    payload_t: float
    capacity_t: float
    patterns: list[Pattern]
    headway_source: str = ""
    pending: dict[str, str] = field(default_factory=dict)
    load_t_per_day: float = NAN       # productividad de carga en el origen: si se conoce, cada viaje carga su carga ÷ productividad
    origin_delay_days: float = 0.0    # retraso del zarpe porque la consolidación en PuertoGal no acaba a tiempo
    reception_mean_days: float = NAN  # espera media de la carga en el patio de origen hasta el zarpe (NaN: ventana / 2)
    source_hub: str = ""              # feeder: la carga sale del stock del hub que deja el buque principal (no de la demanda diaria)
    hub_days: float = 0.0             # feeder desde un hub insular: verificación ABG en el hub + desratización (días por viaje)
    sync_hub: bool = False            # feeder: zarpa en cuanto el troncal deja carga nueva en el hub (`ops.feeder.sync`)

    @property
    def islands(self) -> list[str]:
        return sorted({i for p in self.patterns for i in p.islands})


class _Look:
    def __init__(self, reg: Registry):
        self.reg, self.pending = reg, {}

    def __call__(self, pid: str, purpose: str, optional: bool = False, default: float = NAN) -> float:
        if pid in self.reg and self.reg.param(pid).base is not None:
            return float(self.reg.param(pid).base)
        if not optional:
            self.pending.setdefault(pid, purpose)
        return default

    def dist(self, a: str, b: str) -> float:
        from gls.config.network_tables import ROUTE_FACTOR_ID, dist_ids, straight_ids
        for pid in dist_ids(a, b):                 # directa, inversa o desde el otro punto de la bahía
            if pid in self.reg:
                return self(pid, "")
        for pid in straight_ids(a, b):             # sin derrota: línea recta × factor de ruta
            if pid in self.reg:
                return self(pid, "") * self(ROUTE_FACTOR_ID, "Factor de ruta sobre la distancia en línea recta")
        return self(f"net.dist.{a}.{b}.nm", f"Distancia {a}–{b}")


def governing(tables: NetworkTables, config: dict[str, str]) -> dict[str, str]:
    """Nodo → opción de la decisión que lo gobierna (columna stop_node de decisions.csv)."""
    out = {}
    for d in tables.decision_names:
        row = tables.option(d, config[d])
        for n in split(row["stop_node"]):
            out[n] = row["option"]
    return out


def _resolve(tables, lid, origin, origin_r3=None):
    return tables.ends(lid, origin, origin_r3)[:2]


def build_lines(reg: Registry, tables: NetworkTables, plan, annual_t: dict[str, float],
                cat_share: dict[str, float] | None = None) -> tuple[list[Line], list[str]]:
    """Líneas simulables a partir del ServicePlan. `annual_t`: t/año por isla (media de las simulaciones del año
    evaluado), solo para derivar el intervalo entre zarpes cuando el registro no lo fija. `cat_share`: peso de cada
    categoría en la carga; con él, la espera media en la terminal nueva sale de la regla de recepción por tipo."""
    from .reception import load_rule, uses_rule

    notes = []
    rule = load_rule(reg)
    gov = governing(tables, plan.config)
    r3 = getattr(plan, "origin_r3", None)
    lines = []
    for role, mode in ROLE_MODE.items():
        entries = [v for v in plan.vessels if v["role"] == role]
        if not entries:
            continue
        origin = r3 if (role == "ruta3" and r3) else plan.origin       # la Ruta 3 puede salir de otro muelle
        gopt = tables.origin_option(plan.config, origin)
        look = _Look(reg)
        vt = entries[0]["type"]
        patterns = []
        for v in entries:
            legs = v.get("legs", [])
            if not legs:
                continue
            # rutas de las islas de este patrón (claves 'isla' o 'isla|itinerario')
            itin = v.get("itinerary", "")
            node_islands: dict[str, list[str]] = {}
            for isl in v["islands"]:
                cands = [f"{isl}|{itin}", isl] + [k for k in plan.routes if k.startswith(f"{isl}|")]
                key = next((k for k in cands if k in plan.routes), None)
                path = plan.routes.get(key, []) if key else []
                arr = [(_resolve(tables, lid, plan.origin, r3)[1]) for lid in path if tables.link(lid)["mode"] == mode]
                if arr:
                    node_islands.setdefault(arr[-1], []).append(isl)
            # orden de escalas: recorrido de los tramos desde el origen
            nxt = {}
            for lid in legs:
                a, b = _resolve(tables, lid, plan.origin, r3)
                nxt.setdefault(a, b)
            stops, cur, seen, prev = [], origin, set(), origin
            while cur in nxt and nxt[cur] != origin and nxt[cur] not in seen:
                n = nxt[cur]
                seen.add(n)
                opt = gov.get(n, "sin_decision")
                stops.append(Stop(
                    node=n, islands=node_islands.get(n, []), option=opt, nm_from_prev=look.dist(prev, n),
                    prod_t_per_day=look(f"ops.prod.{role}.{n}.{opt}.t_per_day", f"Productividad de descarga en {n} ({opt})")
                    if node_islands.get(n) else NAN,
                    dwell_days=look(f"ops.dwell.{role}.{n}.{opt}.days", "", optional=True, default=0.0),
                    min_stay_days=look(f"ops.min_stay.{role}.{n}.{opt}.days", "", optional=True, default=0.0),
                    return_call_days=look(f"ops.return_call.{role}.{n}.{opt}.days", "", optional=True, default=0.0)))
                prev = cur = n
            landside.apply(reg, stops, annual_t, role)   # descarga = mín(medio de descarga, camiones)
            nm_ret = look.dist(prev, origin)
            w = v.get("calls_year", NAN)
            patterns.append(Pattern(itinerary=itin or "único", islands=list(v["islands"]), stops=stops, nm_return=nm_ret,
                                    weight=w if (isinstance(w, float) and not math.isnan(w)) else NAN))
        if len(patterns) == 1:
            patterns[0].weight = 1.0
        base = f"{role}.{origin}.{gopt}"
        payload = _payload(reg, look, vt)
        hw_id = f"ops.sched.{base}.headway_days"
        if hw_id in reg:
            headway, src = look(hw_id, ""), "itinerario (registro)"
        else:
            t_role = sum(annual_t.get(i, NAN) for i in {i for p in patterns for i in p.islands})
            headway = 365 * payload / t_role if t_role else NAN
            src = "derivado: 365 × carga por escala / demanda del año"
        lp = look(f"ops.loadprod.{base}.t_per_day", "", optional=True)
        line = Line(role=role, vessel_type=vt, origin=origin, origin_option=gopt, headway_days=headway,
                    fleet=look(f"ops.sched.{base}.fleet", "", optional=True),
                    load_days=look(f"ops.load.{base}.days", f"Días de carga del buque {role} en {origin} ({gopt})",
                                   optional=not math.isnan(lp), default=payload / lp if lp == lp and lp else NAN),
                    reception_days=(rule.window_days if uses_rule(origin)
                                    else look(f"ops.reception.{base}.days", f"Ventana de recepción de carga en {origin} ({gopt})")),
                    speed_kn=look(f"net.vessel.{vt}.speed_kn", f"Velocidad del buque {vt}"), payload_t=payload,
                    capacity_t=look(f"net.vessel.{vt}.capacity_t", f"Capacidad de carga por escala del buque {vt}"),
                    patterns=patterns, headway_source=src, load_t_per_day=lp)
        if uses_rule(origin):       # regla de recepción por tipo de carga (Javi, 16/12/2026)
            look.pending.update(rule.pending)
            line.reception_mean_days = rule.mean_wait(cat_share) if cat_share else NAN
        if role == "principal" and _island_hub(tables, plan) and hw_id not in reg:
            # Cadena 4 (Javi, 11/12/2026): sin frecuencia fijada, flota del troncal fija (1 o 2 buques) y el intervalo sale
            # de la rotación. Con frecuencia fijada (comparación homogénea, Javi 16/12/2026) manda la frecuencia.
            n = look(TRUNK_VESSELS_ID, "Número de buques del troncal (alternativa 6)")
            rot = line.load_days + sum(_pattern_days(p, line) for p in patterns) / max(1, len(patterns))
            line.fleet, line.headway_days = n, (rot / n if n and not math.isnan(n) else NAN)
            line.headway_source = f"rotación / nº de buques del troncal ({TRUNK_VESSELS_ID})"
        if math.isnan(line.fleet):
            rot = line.load_days + sum(_pattern_days(p, line) for p in patterns) / max(1, len(patterns))
            line.fleet = math.ceil(rot / line.headway_days) if not (math.isnan(rot) or math.isnan(line.headway_days)) else NAN
        line.pending = look.pending
        lines.append(line)
    lines += _feeder_lines(reg, tables, plan, gov, annual_t, notes)
    return lines, notes


TRUNK_VESSELS_ID = "ops.trunk.vessels"
HUB_ABG_ID = "ops.hub.abg_check_days"
FEEDER_DERAT_ID = "ops.feeder.deratting_days"
FEEDER_SYNC_ID = "ops.feeder.sync"


def _island_hub(tables: NetworkTables, plan) -> bool:
    """Alternativa 6: hay feeder y no hay hub en Baltra (el feeder sale de San Cristóbal o de Santa Cruz)."""
    has_feeder = any(tables.link(l)["mode"] == "maritimo_feeder" for p in plan.routes.values() for l in p)
    return has_feeder and plan.config.get("hub", "ninguno") == "ninguno"


def _feeder_lines(reg: Registry, tables: NetworkTables, plan, gov: dict, annual_t: dict, notes: list) -> list[Line]:
    """Un feeder único desde el hub que reparte por todas las islas en un recorrido triangular (ALG, 25/11/2026):
    hub → isla → isla → … → hub, en el orden de menor distancia (derrotas del KML). Su carga es la que el buque principal
    deja en el hub para cada isla. Ids: ops.sched / ops.load / ops.loadprod .feeder.<hub>.<opción del hub>;
    descarga ops.prod.feeder.<nodo>.<opción>; buque net.vessel.feeder.*."""
    import itertools

    r3 = getattr(plan, "origin_r3", None)
    dests, hub, drop = {}, None, None
    for isl, path in plan.routes.items():
        if isl.startswith("retorno") or "|" in isl:
            continue
        legs = [lid for lid in path if tables.link(lid)["mode"] == "maritimo_feeder"]
        if legs:
            hub, dest = tables.ends(legs[0], plan.origin, r3)[:2]
            dests.setdefault(dest, []).append(isl)
            main = [lid for lid in path if tables.link(lid)["mode"] == "maritimo_principal"]
            drop = tables.ends(main[-1], plan.origin, r3)[1] if main else hub   # donde el troncal deja la carga
    if not dests:
        return []
    look = _Look(reg)
    role, vt = "feeder", "feeder"
    hopt = gov.get(hub, "")
    base = f"{role}.{hub}.{hopt}"

    def tour_nm(order):
        pts = [hub, *order, hub]
        return sum(_Look(reg).dist(a, b) for a, b in zip(pts, pts[1:]))

    orders = [o for o in itertools.permutations(dests) if not math.isnan(tour_nm(o))]
    order = min(orders, key=tour_nm) if orders else tuple(dests)
    stops, prev = [], hub
    for dest in order:
        dopt = gov.get(dest, "sin_decision")
        stops.append(Stop(node=dest, islands=sorted(dests[dest]), option=dopt, nm_from_prev=look.dist(prev, dest),
                          prod_t_per_day=(look(f"ops.prod.principal.{dest}.{dopt}.t_per_day", "")   # mismo fondeo, mismo ritmo
                                          if f"ops.prod.{role}.{dest}.{dopt}.t_per_day" not in reg
                                          and f"ops.prod.principal.{dest}.{dopt}.t_per_day" in reg
                                          else look(f"ops.prod.{role}.{dest}.{dopt}.t_per_day", f"Descarga del feeder en {dest} ({dopt})")),
                          dwell_days=look(f"ops.dwell.{role}.{dest}.{dopt}.days", "", optional=True, default=0.0),
                          min_stay_days=look(f"ops.min_stay.{role}.{dest}.{dopt}.days", "", optional=True, default=0.0),
                          return_call_days=look(f"ops.return_call.{role}.{dest}.{dopt}.days", "", optional=True, default=0.0)))
        prev = dest
    isl_all = [i for d_ in order for i in sorted(dests[d_])]
    pat = Pattern(itinerary="feeder", islands=isl_all, stops=stops, nm_return=look.dist(prev, hub), weight=1.0)
    payload = _payload(reg, look, vt)
    hw_id = f"ops.sched.{base}.headway_days"
    if hw_id in reg:
        headway, src = look(hw_id, ""), "registro"
    else:
        t = sum(annual_t.get(i, NAN) for i in isl_all)
        headway = 365 * payload / t if t else NAN
        src = "derivado: 365 × carga por escala / demanda del año"
    lp = look(f"ops.loadprod.{base}.t_per_day", f"Productividad de carga del feeder en el hub ({hopt})")
    hub_days = 0.0
    if _island_hub(tables, plan):   # alternativa 6: verificación ABG en el hub y desratización del feeder
        hub_days = (look(HUB_ABG_ID, "Tiempo de verificación de la ABG en el hub (cross-dock precintado)")
                    + look(FEEDER_DERAT_ID, "Tiempo de preparación del feeder (desratización certificada)"))
    line = Line(role=role, vessel_type=vt, origin=hub, origin_option=hopt, headway_days=headway,
                fleet=look(f"ops.sched.{base}.fleet", "", optional=True),
                load_days=(payload / lp if lp == lp and lp else NAN) + hub_days, reception_days=0.0,
                speed_kn=look(f"net.vessel.{vt}.speed_kn", "Velocidad del feeder"), payload_t=payload,
                capacity_t=look(f"net.vessel.{vt}.capacity_t", "Capacidad por escala del feeder"),
                patterns=[pat], headway_source=src, load_t_per_day=lp, source_hub=drop or hub, hub_days=hub_days,
                sync_hub=look(FEEDER_SYNC_ID, "", optional=True, default=1.0) == 1)
    if math.isnan(line.fleet):
        rot = line.load_days + _pattern_days(pat, line)
        line.fleet = math.ceil(rot / line.headway_days) if not (math.isnan(rot) or math.isnan(line.headway_days)) else NAN
    line.pending = look.pending
    notes.append("Feeder único desde el hub en recorrido triangular: " + " → ".join([hub, *order, hub]) + f" ({tour_nm(order):.0f} nm)")
    if any(tables.link(l)["mode"] == "cruce_canal" for p in plan.routes.values() for l in p):
        notes.append("Cruce del canal de Itabaca desde el hub: sin tiempo propio todavía (ops.crossing.*): Santa Cruz cuenta desde la descarga en el hub")
    return [line]


def _payload(reg: Registry, look: "_Look", vt: str) -> float:
    """Carga media por escala: la del registro si existe; si no, capacidad × ocupación máxima de diseño
    (`ops.design.max_load_factor`). Solo sirve para un primer calendario: B3 la recalcula con la demanda y las escalas.
    Si falta la capacidad, queda en NaN y lo pendiente es la capacidad."""
    pid = f"net.vessel.{vt}.payload_t"
    if pid in reg and reg.param(pid).base is not None:
        return look(pid, "")
    cap = look(f"net.vessel.{vt}.capacity_t", f"Capacidad de carga por escala del buque {vt}")
    u = float(reg.get("ops.design.max_load_factor")) if "ops.design.max_load_factor" in reg else NAN
    return cap * u


def _pattern_days(p: Pattern, line: Line) -> float:
    """Rotación aproximada de un patrón (para derivar la flota cuando no la fija el registro)."""
    sea = (sum(s.nm_from_prev for s in p.stops) + p.nm_return) / line.speed_kn / 24
    port = sum(s.dwell_days + s.min_stay_days + s.return_call_days for s in p.stops)
    return sea + port + line.payload_t / max(1e-9, min((s.prod_t_per_day for s in p.stops if s.islands), default=NAN))
