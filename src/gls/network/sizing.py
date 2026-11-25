"""Flujos por enlace y necesidades preliminares de flota e infraestructura de una configuración.

Fórmulas (todas devuelven NaN si falta algún parámetro, y el id que falta queda en
`pending`; nunca se rellena con un valor plausible):

- Escalas/año de un buque = carga que transporta (t/año) / carga media por escala (t/escala).
- Rotación (días) = Σ estancias en puerto (origen y cada escala) + Σ distancias / velocidad / 24.
- Buques = escalas × rotación / (365 × disponibilidad).
- Feeders (hub): por isla, ciclo = 2 × distancia hub–isla / velocidad / 24 + estancia en hub + estancia en isla.
- Gabarras en un fondeo = ⌈(t por escala / capacidad de la gabarra) × ciclo fondeo–muelle (h)
  / (estancia del buque en el fondeo (d) × horas de trabajo al día)⌉.
- Cruce del canal: utilización = t/año / (capacidad t/día × 365).
- Capacidad requerida en cada nodo = t/año que pasan por él; disponible = `net.node.<nodo>.capacity_t_year`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from gls.config.network_tables import MODE_VESSEL_ROLE, NetworkTables
from gls.config.registry import Registry
from gls.config.vocab import DESTINATION_ISLANDS

from .engine import Evaluation

NAN = float("nan")


@dataclass
class Lookup:
    """Lectura del registro que anota lo que falta."""

    reg: Registry
    pending: dict[str, str] = field(default_factory=dict)   # id → para qué se necesita

    def __call__(self, pid: str, purpose: str) -> float:
        if pid in self.reg:
            v = self.reg.param(pid).base
            if v is not None:
                return float(v)
        self.pending.setdefault(pid, purpose)
        return NAN

    def dist(self, a: str, b: str, purpose: str) -> float:
        from gls.config.network_tables import dist_ids
        for pid in dist_ids(a, b):                 # directa, inversa o desde el otro punto de la bahía
            if pid in self.reg:
                return self(pid, purpose)
        return self(f"net.dist.{a}.{b}.nm", purpose)


def _isnan(x) -> bool:
    return isinstance(x, float) and math.isnan(x)


def _ceil(x: float) -> float:
    return NAN if _isnan(x) else float(math.ceil(x - 1e-9))


@dataclass
class Sizing:
    link_flows_t: dict[str, float]
    node_flows_t: dict[str, float]
    vessels: list[dict]
    barges: list[dict]
    crossings: list[dict]
    infra: list[dict]
    calibration: list[dict]
    violations: list[str]
    notes: list[str]
    pending: dict[str, str]


def _payload(look, reg, vt: str) -> float:
    """Carga media por escala del registro o, si falta, capacidad × ocupación máxima de diseño (lo pendiente es la capacidad)."""
    pid = f"net.vessel.{vt}.payload_t"
    if pid in reg and reg.param(pid).base is not None:
        return look(pid, "")
    u = float(reg.get("ops.design.max_load_factor")) if "ops.design.max_load_factor" in reg else float("nan")
    return look(f"net.vessel.{vt}.capacity_t", f"Capacidad de carga por escala del buque {vt}") * u


def _resolved(tables, lid, ev):
    return tables.ends(lid, ev.origin, ev.origin_r3)


def _port_time(look: Lookup, ev: Evaluation, role: str, node: str) -> float:
    dec, opt = ev.governing.get(node, ("", "sin_decision"))
    return look(f"ops.time.port.{role}.{node}.{opt}", f"Estancia del buque {role} en {node} con {dec}={opt} (rotación)")


def size(reg: Registry, tables: NetworkTables, ev: Evaluation, demand_t: dict[str, float]) -> Sizing:
    if ev.variants:
        return _size_mixed(reg, tables, ev, demand_t)
    return _size_pure(reg, tables, ev, demand_t)


def _size_mixed(reg: Registry, tables: NetworkTables, ev: Evaluation, demand_t: dict[str, float]) -> Sizing:
    """Itinerario mixto: una fracción f de la carga de la ruta principal va en viajes que hacen las dos
    islas (multiescala) y el resto en viajes a una sola isla (punto a punto). Se dimensiona cada
    itinerario con su parte de la carga y se suman flujos, escalas y buques-día.
    Las escalas totales no dependen de f (misma carga por escala); la rotación y la flota sí."""
    look = Lookup(reg)
    f = look("net.itinerary.multistop_share", "Fracción de la carga de la ruta principal que va en viajes que hacen las dos islas (itinerario mixto)")
    share = {"multiescala": f, "punto_a_punto": 1 - f}
    parts = {}
    for o, e in ev.variants.items():
        # Solo la carga de la ruta principal se reparte; la Ruta 3 se dimensiona una vez (en el multiescala).
        w = share.get(o, NAN)
        d = {i: q * w if i in ("santa_cruz", "san_cristobal") else (q if o == "multiescala" else 0.0) for i, q in demand_t.items()}
        parts[o] = _size_pure(reg, tables, e, d)
    full = _size_pure(reg, tables, ev.variants["multiescala"], demand_t)     # escalas y calibración (independientes de f)
    out = Sizing({}, {}, [], [], [], full.infra, full.calibration, [], [], {**full.pending, **look.pending})
    for o, sz in parts.items():
        for k, v in sz.link_flows_t.items():
            out.link_flows_t[k] = out.link_flows_t.get(k, 0.0) + v
        for k, v in sz.node_flows_t.items():
            out.node_flows_t[k] = out.node_flows_t.get(k, 0.0) + v
        out.vessels += [{**v, "itinerary": o if v["role"] == "principal" else ""} for v in sz.vessels if v["t_year"] != 0]
        out.barges += [{**b, "itinerary": o} for b in sz.barges]
        out.crossings += sz.crossings
        out.violations += sz.violations
        out.notes += sz.notes
        out.pending.update(sz.pending)
    out.notes.append("Itinerario mixto: escalas totales = carga / carga por escala; rotación y flota ponderadas por f "
                     "(net.itinerary.multistop_share)")
    return out


def _size_pure(reg: Registry, tables: NetworkTables, ev: Evaluation, demand_t: dict[str, float]) -> Sizing:
    look = Lookup(reg)
    notes, violations = [], []
    t_isl = {i: float(demand_t.get(i, NAN)) for i in DESTINATION_ISLANDS}

    # ---------------------------------------------------------------- flujos
    link_flows: dict[str, float] = {}
    node_flows: dict[str, float] = {}
    by_role: dict[str, dict[str, float]] = {}      # rol de buque → isla → t/año
    for key, path in ev.routes.items():
        is_return = key.startswith("retorno:")
        q = NAN if is_return else t_isl[key]
        for lid in path:
            f, t, mode = _resolved(tables, lid, ev)
            link_flows[lid] = link_flows.get(lid, 0.0) + q      # NaN se propaga
            if not is_return:
                node_flows[t] = node_flows.get(t, 0.0) + q
                role = MODE_VESSEL_ROLE.get(mode)
                if role:
                    by_role.setdefault(role, {})[key] = q
    # Acceso terrestre al puerto de origen (p. ej. porteo PuertoGal → Caraguay): no está en las rutas por isla, que
    # empiezan en el muelle; lleva toda la carga que embarca en ese muelle.
    for lid in ev.active_links:
        f, t, mode = _resolved(tables, lid, ev)
        if lid in link_flows or mode != "terrestre" or t not in (ev.origin, ev.origin_r3):
            continue
        link_flows[lid] = sum(t_isl[k] for k, path in ev.routes.items()
                              if not k.startswith("retorno:") and path and _resolved(tables, path[0], ev)[0] == t)
        node_flows[t] = node_flows.get(t, 0.0) + link_flows[lid]
    if any(k.startswith("retorno:") for k in ev.routes):
        look.pending.setdefault("dem.out_coef.*", "Coeficientes de salida por categoría de B1 (vacíos, residuos, retorno): flujos de retorno")
        notes.append("Flujos de retorno (vacíos, residuos, reciclables) en NaN hasta tener los coeficientes de salida de B1")

    # ------------------------------------------------------- buques de línea
    # Multiescala: un bucle con todas las islas del rol. Punto a punto: un bucle por isla
    # (cada viaje sirve una sola isla y vuelve desde ella).
    itin = tables.decisions_with_role("itinerary")
    p2p = bool(itin) and tables.option(itin[0], ev.config[itin[0]])["transfer"] == "punto_a_punto"
    returns = [p for k, p in ev.routes.items() if k.startswith("retorno:")]
    loops = {"principal": "maritimo_principal", "ruta3": "maritimo_ruta3"}
    vessels, calls_of = [], {}
    for role, mode in loops.items():
        served = by_role.get(role, {})
        if not served:
            continue
        vt = ev.vessel_types[role]
        payload = _payload(look, reg, vt)
        speed = look(f"net.vessel.{vt}.speed_kn", f"Velocidad de servicio del buque {vt}")
        avail = look(f"net.vessel.{vt}.availability", f"Disponibilidad anual del buque {vt} (fracción del año operativa)")
        groups = [[i] for i in served] if (p2p and role == "principal") else [sorted(served)]
        for g in groups:
            nodes_g = {n for i in g for lid in ev.routes[i] for n in _resolved(tables, lid, ev)[:2]}
            legs = [lid for i in g for lid in ev.routes[i] if tables.link(lid)["mode"] == mode]
            legs += [lid for p in returns for lid in p
                     if tables.link(lid)["mode"] == mode and _resolved(tables, lid, ev)[0] in nodes_g]
            legs = list(dict.fromkeys(legs))
            stops = {n for lid in legs for n in _resolved(tables, lid, ev)[:2]}
            load = sum(served[i] for i in g)
            calls = load / payload
            sea = sum(look.dist(*_resolved(tables, lid, ev)[:2], f"Distancia del tramo {lid} (rotación)") for lid in legs) / speed / 24
            port = sum(_port_time(look, ev, role, n) for n in stops)
            rotation = sea + port
            n = calls * rotation / (365 * avail)
            for i in g:
                calls_of[f"{role}:{i}"] = calls
            calls_of[role] = calls_of.get(role, 0.0) + calls
            vessels.append({"role": role, "type": vt, "islands": g, "t_year": load, "payload_t": payload,
                            "calls_year": calls, "frequency_per_month": calls / 12, "interval_days": 365 / calls if calls else NAN,
                            "port_days": port, "sea_days": sea, "rotation_days": rotation, "vessels": n, "vessels_ceil": _ceil(n),
                            "stops": sorted(stops), "legs": legs})

    # -------------------------------------------------------------- feeders
    feeder = by_role.get("feeder", {})
    if feeder:
        vt = ev.vessel_types["feeder"]
        payload = _payload(look, reg, vt)
        speed = look(f"net.vessel.{vt}.speed_kn", "Velocidad del feeder")
        avail = look(f"net.vessel.{vt}.availability", "Disponibilidad anual del feeder")
        vdays, calls_tot = 0.0, 0.0
        for isl, q in feeder.items():
            lid = next(l for l in ev.routes[isl] if tables.link(l)["mode"] == "maritimo_feeder")
            a, b, _ = _resolved(tables, lid, ev)
            c = q / payload
            cyc = 2 * look.dist(a, b, f"Distancia del feeder {a}–{b}") / speed / 24 + _port_time(look, ev, "feeder", a) + _port_time(look, ev, "feeder", b)
            calls_of[f"feeder:{b}"] = c
            vdays += c * cyc
            calls_tot += c
        n = vdays / (365 * avail)
        vessels.append({"role": "feeder", "type": vt, "islands": sorted(feeder), "t_year": sum(feeder.values()),
                        "payload_t": payload, "calls_year": calls_tot, "frequency_per_month": calls_tot / 12,
                        "interval_days": NAN, "port_days": NAN, "sea_days": NAN, "rotation_days": NAN,
                        "vessels": n, "vessels_ceil": _ceil(n), "stops": sorted({"baltra_hub", *feeder})})

    # ------------------------------------------------------------- gabarras
    fleet_dec = tables.decisions_with_role("transfer_fleet")[0]
    fleet_opt = ev.config[fleet_dec]
    # Capacidad por viaje: en t; o en contenedores × t/contenedor; o en TEU × t/TEU. Si falta la conversión, NaN.
    if f"net.barge.{fleet_opt}.capacity_t" in reg:
        cap = look(f"net.barge.{fleet_opt}.capacity_t", "")
    elif f"net.barge.{fleet_opt}.capacity_containers" in reg:
        cap = look(f"net.barge.{fleet_opt}.capacity_containers", "") * look(
            "net.unit.t_per_container", "Toneladas medias por contenedor (conversión de la capacidad de las gabarras)")
    elif f"net.barge.{fleet_opt}.capacity_teu" in reg:
        cap = look(f"net.barge.{fleet_opt}.capacity_teu", "") * look(
            "net.unit.t_per_teu", "Toneladas medias por TEU (conversión de la capacidad de las gabarras)")
    else:
        cap = look(f"net.barge.{fleet_opt}.capacity_t", f"Capacidad de carga por viaje de la gabarra ({fleet_opt})")
    hours = look("ops.offshore.work_hours_per_day", "Horas de trabajo al día en el transbordo offshore")
    barges = []
    for lid in ev.active_links:
        lk = tables.link(lid)
        if lk["mode"] != "gabarra" or lid not in link_flows:
            continue
        f, t, _ = _resolved(tables, lid, ev)
        q = link_flows.get(lid, NAN)
        # Buque que fondea en f: el del enlace marítimo que llega a f.
        arrivals = {MODE_VESSEL_ROLE.get(tables.link(x)["mode"]) for p in ev.routes.values() for x in p
                    if _resolved(tables, x, ev)[1] == f and MODE_VESSEL_ROLE.get(tables.link(x)["mode"])}
        role = sorted(arrivals)[0] if arrivals else None
        isl = next((k for k, p in ev.routes.items() if lid in p and not k.startswith("retorno:")), None)
        calls = calls_of.get(f"feeder:{f}") if role == "feeder" else calls_of.get(f"{role}:{isl}", calls_of.get(role, NAN))
        t_call = q / calls if calls else NAN
        cycle = look(f"ops.barge.{f}.cycle_hours", f"Ciclo de la gabarra {f}–{t} (carga, travesía, descarga, regreso)")
        stay = _port_time(look, ev, role or "principal", f)
        dec, opt = ev.governing.get(f, ("", "sin_decision"))
        win_id = f"ops.time.port.{role or 'principal'}.{f}.{opt}.discharge"
        if win_id in reg:          # ventana de descarga (sin la carga de vacíos)
            stay = look(win_id, "")
        need = (t_call / cap) * cycle / (stay * hours)
        avail_id = f"net.barge.{fleet_opt}.{f}.count"
        have = reg.get(avail_id) if avail_id in reg else NAN
        # horas de gabarra necesarias por escala y horas de trabajo diarias que exige la flota disponible
        hours_needed = (t_call / cap) * cycle
        barges.append({"link": lid, "anchorage": f, "berth": t, "vessel_role": role, "t_year": q, "t_per_call": t_call,
                       "trips_per_call": t_call / cap, "barge_hours_per_call": hours_needed, "barges_available": have,
                       "required_hours_per_day": hours_needed / (stay * have) if have and not _isnan(have) else NAN,
                       "barges_required": _ceil(need), "fleet_option": fleet_opt})
        if not (_isnan(have) or _isnan(_ceil(need))) and _ceil(need) > have:
            notes.append(f"Gabarras en {f}: se necesitan {_ceil(need):.0f} y hay {have:.0f}")
    if barges:
        avail = look(f"net.barge.{fleet_opt}.count", f"Número de gabarras disponibles ({fleet_opt})")
        req = sum(b["barges_required"] for b in barges)
        if not _isnan(req) and not _isnan(avail) and req > avail:
            notes.append(f"Gabarras: se necesitan {req:.0f} y hay {avail:.0f} ({fleet_opt})")

    # ------------------------------------------------------ cruce del canal
    crossings = []
    for lid in ev.active_links:
        lk = tables.link(lid)
        if lk["mode"] != "cruce_canal" or lid not in link_flows:
            continue
        f, t, _ = _resolved(tables, lid, ev)
        c = look(f"ops.crossing.{f}.{t}.capacity_t_day", f"Capacidad del cruce {f}–{t} (t/día)")
        crossings.append({"link": lid, "t_year": link_flows[lid], "capacity_t_year": c * 365,
                          "utilization": link_flows[lid] / (c * 365)})

    # ---------------------------------------------- calados (restricción física)
    for v in vessels:
        draft = look(f"net.vessel.{v['type']}.draft_m", f"Calado del buque {v['type']}")
        for n in v["stops"]:
            avail_d = look(f"net.node.{n}.draft_m", f"Calado disponible en {n} (batimetría Bloque 2)")
            if not (_isnan(draft) or _isnan(avail_d)) and draft > avail_d:
                violations.append(f"Calado: el buque {v['type']} ({draft} m) supera el disponible en {n} ({avail_d} m)")

    # ----------------------------------------------- infraestructura y capacidad
    infra = []
    for inv in ev.investments:
        nodes = sorted({c.split("@")[1] for c in inv["capabilities"]})
        infra.append({**inv, "nodes": nodes, "t_year": sum(node_flows.get(n, 0.0) for n in nodes) if nodes else NAN})
    for n, q in node_flows.items():
        cap_n = look(f"net.node.{n}.capacity_t_year", f"Capacidad actual de {n} (t/año)")
        if not (_isnan(cap_n) or _isnan(q)) and q > cap_n:
            notes.append(f"Capacidad: {n} recibe {q:,.0f} t/año y admite {cap_n:,.0f}")

    # --------------------------------------------------- calibración con 2025
    calibration = []
    for role in dict.fromkeys(v["role"] for v in vessels):
        pid = f"net.baseline.{role}.calls.2025"
        if pid in reg:
            obs = reg.get(pid)
            vs = [v for v in vessels if v["role"] == role]
            pay = f"net.baseline.{role}.payload_t"
            calibration.append({"role": role, "observed_calls_2025": obs, "model_calls": sum(v["calls_year"] for v in vs),
                                "observed_t_2025": obs * reg.get(pay) if pay in reg else NAN,
                                "model_t": sum(v["t_year"] for v in vs)})
    return Sizing(link_flows, node_flows, vessels, barges, crossings, infra, calibration, violations, notes, look.pending)
