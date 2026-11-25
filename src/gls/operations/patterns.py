"""Traducción del plan de servicio de B2 a «líneas» simulables por B3.

Una línea es un servicio de buques de un mismo rol (principal, ruta3) que zarpa del puerto de origen según
un calendario (intervalo entre zarpes) con una flota dada y recorre uno o varios patrones de escalas
(p. ej. multiescala San Cristóbal → Santa Cruz, o punto a punto). Todos los parámetros se leen del registro;
si falta alguno queda en NaN y en `pending`.

Ids que usa (rol, nodo de origen, opción de la decisión que gobierna el nodo):
- ops.sched.<rol>.<origen>.<opción>.headway_days / .fleet   (si faltan: intervalo y flota derivados de la demanda)
- ops.load.<rol>.<origen>.<opción>.days, ops.reception.<rol>.<origen>.<opción>.days
- ops.prod.<rol>.<nodo>.<opción>.t_per_day                  (descarga)
- ops.dwell.<rol>.<nodo>.<opción>.days, ops.min_stay.…, ops.return_call.…   (opcionales: 0 si faltan)
- net.vessel.<tipo>.speed_kn / payload_t / capacity_t, net.dist.<a>.<b>.nm
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from gls.config.network_tables import MODE_VESSEL_ROLE, NetworkTables, split
from gls.config.registry import Registry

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
        for pid in (f"net.dist.{a}.{b}.nm", f"net.dist.{b}.{a}.nm"):
            if pid in self.reg:
                return self(pid, "")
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


def build_lines(reg: Registry, tables: NetworkTables, plan, annual_t: dict[str, float]) -> tuple[list[Line], list[str]]:
    """Líneas simulables a partir del ServicePlan. `annual_t`: t/año por isla (media de las simulaciones del año
    evaluado), solo para derivar el intervalo entre zarpes cuando el registro no lo fija."""
    notes = []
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
            nm_ret = look.dist(prev, origin)
            w = v.get("calls_year", NAN)
            patterns.append(Pattern(itinerary=itin or "único", islands=list(v["islands"]), stops=stops, nm_return=nm_ret,
                                    weight=w if (isinstance(w, float) and not math.isnan(w)) else NAN))
        if len(patterns) == 1:
            patterns[0].weight = 1.0
        base = f"{role}.{origin}.{gopt}"
        payload = look(f"net.vessel.{vt}.payload_t", f"Carga media por escala del buque {vt}")
        hw_id = f"ops.sched.{base}.headway_days"
        if hw_id in reg:
            headway, src = look(hw_id, ""), "itinerario (registro)"
        else:
            t_role = sum(annual_t.get(i, NAN) for i in {i for p in patterns for i in p.islands})
            headway = 365 * payload / t_role if t_role else NAN
            src = "derivado: 365 × carga por escala / demanda del año"
        line = Line(role=role, vessel_type=vt, origin=origin, origin_option=gopt, headway_days=headway,
                    fleet=look(f"ops.sched.{base}.fleet", "", optional=True),
                    load_days=look(f"ops.load.{base}.days", f"Días de carga del buque {role} en {origin} ({gopt})"),
                    reception_days=look(f"ops.reception.{base}.days", f"Ventana de recepción de carga en {origin} ({gopt})"),
                    speed_kn=look(f"net.vessel.{vt}.speed_kn", f"Velocidad del buque {vt}"), payload_t=payload,
                    capacity_t=look(f"net.vessel.{vt}.capacity_t", f"Capacidad de carga por escala del buque {vt}"),
                    patterns=patterns, headway_source=src,
                    load_t_per_day=look(f"ops.loadprod.{base}.t_per_day", "", optional=True))
        if math.isnan(line.fleet):
            rot = line.load_days + sum(_pattern_days(p, line) for p in patterns) / max(1, len(patterns))
            line.fleet = math.ceil(rot / line.headway_days) if not (math.isnan(rot) or math.isnan(line.headway_days)) else NAN
        line.pending = look.pending
        lines.append(line)
    if any(v["role"] == "feeder" for v in plan.vessels):
        notes.append("Feeders desde el hub: no simulados en B3 v0.1 (islas servidas en feeder en NaN)")
    return lines, notes


def _pattern_days(p: Pattern, line: Line) -> float:
    """Rotación aproximada de un patrón (para derivar la flota cuando no la fija el registro)."""
    sea = (sum(s.nm_from_prev for s in p.stops) + p.nm_return) / line.speed_kn / 24
    port = sum(s.dwell_days + s.min_stay_days + s.return_call_days for s in p.stops)
    return sea + port + line.payload_t / max(1e-9, min((s.prod_t_per_day for s in p.stops if s.islands), default=NAN))
