"""Simulación de eventos discretos (SimPy) de un año de operación para una simulación de demanda.

Modelo (v0.1, calendario):
- Despachador por línea: zarpe k en t0 + k·intervalo ± variación. Necesita un buque libre en el origen con
  `load_days` de carga antes del zarpe; si no hay buque a tiempo, el zarpe se retrasa. Si se conoce la productividad de
  carga (`load_t_per_day`), cada viaje carga lo que se ha acumulado desde el zarpe anterior ÷ productividad: con poca
  carga el buque carga en menos días (y no ocupa el muelle de más).
- La carga de cada isla llega a diario (demanda mensual de B1 de esa simulación). En el zarpe se embarca lo
  acumulado desde el zarpe anterior que sirvió a esa isla; si supera la capacidad del buque, el exceso espera
  al siguiente (cola en Guayaquil).
- Feeder desde un hub (`source_hub`): reparte la carga que el troncal deja en el hub; una isla servida por feeder no
  se abastece hasta que el feeder descarga en ella. Con `sync_hub` (`ops.feeder.sync` = 1, Javi 16/12/2026) el feeder
  empieza a cargar en cuanto el troncal termina de descargar carga nueva en el hub (más la verificación ABG y la
  desratización si el hub es insular) y zarpa al acabar, nunca antes del intervalo desde su zarpe anterior; con 0, sale
  por su propio calendario (cada intervalo) con lo que haya en el hub.
- Cada escala es un recurso de capacidad 1 (un buque descargando a la vez); la descarga dura
  max(estancia mínima, t / productividad) y después la permanencia (vacíos). La escala de retorno para vacíos
  se suma antes del regreso.
- Extremo a extremo de la carga de un viaje en una isla:
  media = espera en el patio de origen + (inicio de descarga − zarpe) + descarga/2 + camión, donde la espera es la de la
  regla de recepción por tipo de carga en la terminal nueva (`reception`) y recepción/2 en el resto;
  máxima = recepción + (fin de descarga − zarpe) + camión.
"""
from __future__ import annotations

import math

import numpy as np

from .patterns import Line


def _isnan(x) -> bool:
    return isinstance(x, float) and math.isnan(x)


def simulate(lines: list[Line], daily_t: dict[str, np.ndarray], start_day: int, rng, jitter: float,
             road_days: dict[str, float], record_trace: bool = False) -> dict:
    """`daily_t[isla]`: t/día para días 0..N-1 (los primeros `start_day` son de calentamiento).
    Devuelve registros de viajes, escalas y entregas del periodo evaluado."""
    import simpy  # importado aquí: el resto del modelo funciona sin SimPy instalado
    env = simpy.Environment()
    horizon = len(next(iter(daily_t.values())))
    cum = {i: np.concatenate([[0.0], np.cumsum(v)]) for i, v in daily_t.items()}

    def arrived(i, t0, t1):                       # t llegadas a la isla i entre t0 y t1 (días, interpolado)
        c = cum[i]
        f = lambda t: np.interp(min(max(t, 0), horizon), np.arange(len(c)), c)
        return float(f(t1) - f(t0))

    berths = {}
    voyages, stops, deliveries, trace = [], [], [], []
    # Hub: la carga de las islas servidas en feeder queda en el hub (lotes: disponible, t, recepción media, recepción mínima)
    hub_isl = {i: ln.source_hub for ln in lines if ln.source_hub for i in ln.islands}
    hub_batches = {i: [] for i in hub_isl}
    hub_signal = {"ev": env.event()}         # se dispara cada vez que el troncal deja carga nueva en un hub

    def wait0(line: Line) -> float:            # espera media de la carga en el patio de origen hasta el zarpe
        m = line.reception_mean_days
        return (m if not _isnan(m) else line.reception_days / 2) + line.origin_delay_days

    def voyage(line: Line, vid: int, vessel: int, pattern, cargo: dict, depart: float, store, arrived_at_origin: float,
               meta: dict | None = None):
        t = depart
        legs_nm = []
        prev = line.origin
        aboard = sum(cargo.values())
        for s in pattern.stops:
            t_leg = env.now
            yield env.timeout(s.nm_from_prev / line.speed_kn / 24)
            legs_nm.append(s.nm_from_prev)
            arr = env.now
            if record_trace:                      # tramos para el visor del sistema (no entran en los resultados)
                trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": "Tramo", "from": prev, "to": s.node,
                              "start": t_leg, "end": arr, "t": aboard})
            res = berths.setdefault(s.node, simpy.Resource(env, capacity=1))
            with res.request() as req:
                yield req
                start = env.now
                t_here = sum(cargo.get(i, 0.0) for i in s.islands)
                dis = max(s.min_stay_days, t_here / s.prod_t_per_day) if s.islands else s.min_stay_days
                yield env.timeout(dis)
                end_dis = env.now
                yield env.timeout(s.dwell_days)
                leave = env.now
            stops.append({"line": line.role, "voyage": vid, "vessel": vessel, "node": s.node, "arrive": arr, "start": start,
                          "end_discharge": end_dis, "leave": leave, "queue_days": start - arr, "t": t_here})
            to_hub = [i for i in s.islands if cargo.get(i, 0.0) > 0 and not line.source_hub and hub_isl.get(i) == s.node]
            for i in s.islands:
                if i in to_hub:
                    hub_batches[i].append([end_dis, cargo[i], depart - wait0(line), depart - line.reception_days])
                    if not hub_signal["ev"].triggered:
                        hub_signal["ev"].succeed()
                    continue
                if cargo.get(i, 0.0) > 0 and meta and i in meta:      # feeder: plazo desde la recepción en PuertoGal
                    rm, r0 = meta[i]
                    deliveries.append({"line": line.role, "voyage": vid, "island": i, "t": cargo[i], "depart": depart,
                                       "start": start, "end": end_dis,
                                       "e2e_mean": start + (end_dis - start) / 2 - rm + road_days.get(i, 0.0),
                                       "e2e_max": end_dis - r0 + road_days.get(i, 0.0)})
                    continue
                if cargo.get(i, 0.0) > 0:
                    deliveries.append({"line": line.role, "voyage": vid, "island": i, "t": cargo[i], "depart": depart,
                                       "start": start, "end": end_dis,
                                       "e2e_mean": wait0(line) + (start - depart) + (end_dis - start) / 2 + road_days.get(i, 0.0),
                                       "e2e_max": line.reception_days + line.origin_delay_days + (end_dis - depart) + road_days.get(i, 0.0)})
            if record_trace:
                trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": f"Escala {s.node}", "start": arr, "end": leave,
                              "node": s.node, "start_dis": start, "end_dis": end_dis, "t": t_here,
                              # islas abastecidas en esta escala; la carga que se queda en el hub para el feeder no abastece
                              # a su isla hasta que el feeder la descarga allí (Javi 16/12/2026)
                              "islands": ";".join(i for i in s.islands if cargo.get(i, 0.0) > 0 and i not in to_hub),
                              "hub_islands": ";".join(to_hub),
                              "delivered": {i: cargo[i] for i in s.islands if cargo.get(i, 0.0) > 0 and i not in to_hub}})
            aboard -= t_here
            prev = s.node
        ret_call = sum(s.return_call_days for s in pattern.stops)
        if ret_call:
            rc0 = env.now
            yield env.timeout(ret_call)
            if record_trace:
                rc_node = next((s.node for s in pattern.stops if s.return_call_days), prev)
                trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": "Escala de retorno (vacíos)",
                              "start": rc0, "end": env.now, "node": rc_node, "from": prev})
                prev = rc_node
        t_ret = env.now
        yield env.timeout(pattern.nm_return / line.speed_kn / 24)
        back = env.now
        if record_trace:
            trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": "Tramo", "from": prev, "to": line.origin,
                          "start": t_ret, "end": back, "t": 0.0})
            trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": "Navegación y retorno", "start": depart, "end": back})
        voyages[vid]["back"] = back
        voyages[vid]["sea_days"] = (sum(legs_nm) + pattern.nm_return) / line.speed_kn / 24
        yield store.put((vessel, back))

    def dispatcher(line: Line):
        store = simpy.Store(env)
        n_v = int(line.fleet)
        for v in range(n_v):                         # buques repartidos en la rotación al inicio
            store.put((v, -v * line.headway_days))
        last_pick = {i: 0.0 for i in line.islands}
        backlog = {i: 0.0 for i in line.islands}
        weights = np.array([p.weight for p in line.patterns], dtype=float)
        weights = weights / weights.sum()
        k = 0
        sync = bool(line.source_hub) and line.sync_hub
        hub_days = line.hub_days if not _isnan(line.hub_days) else 0.0
        seen_until, last_sched = -float("inf"), -float("inf")
        while True:
            if sync:                              # feeder sincronizado con el troncal: espera a que haya carga nueva en el hub
                while True:
                    new = [b[0] for i in line.islands for b in hub_batches[i] if b[0] > seen_until]
                    if new:
                        break
                    if env.now >= horizon:
                        return
                    hub_signal["ev"] = env.event() if hub_signal["ev"].triggered else hub_signal["ev"]
                    yield hub_signal["ev"] | env.timeout(max(1e-6, horizon - env.now))
                ready = max(min(new) + hub_days, last_sched + line.headway_days)
                if ready > env.now:
                    yield env.timeout(ready - env.now)
                seen_until = max(b[0] for i in line.islands for b in hub_batches[i])
                last_sched = ready
                if ready >= horizon:
                    return
            else:
                ready = None
            sched = ready if sync else k * line.headway_days + (rng.uniform(-jitter, jitter) if jitter else 0.0)
            if sched >= horizon:
                return
            prod = line.load_t_per_day

            def load_time(until):                 # días de carga con lo acumulado hasta `until` (tope: capacidad)
                if line.source_hub:
                    q = sum(b[1] for i in line.islands for b in hub_batches[i] if b[0] <= until)
                else:
                    q = sum(backlog[i] + arrived(i, last_pick[i], until) for i in line.islands)
                if not _isnan(line.capacity_t):
                    q = min(q, line.capacity_t)
                return q / prod

            per_voyage = not _isnan(prod) and prod > 0
            dur = load_time(sched) if per_voyage else line.load_days
            if sync:                              # carga desde que la carga está lista en el hub y zarpa al acabar
                if per_voyage:
                    for _ in range(3):
                        dur = load_time(sched + dur)
                sched = sched + dur
            wait_until = max(0.0, sched - dur)
            if env.now < wait_until:
                yield env.timeout(wait_until - env.now)
            vessel, came = yield store.get()
            load_start = max(env.now, came)
            if per_voyage:
                for _ in range(3):                # la carga sigue llegando mientras se carga
                    dur = load_time(max(sched, load_start + dur))
            load_end = load_start + dur
            depart = max(sched + line.origin_delay_days, load_end)       # la consolidación puede retrasar el zarpe
            if depart > env.now:
                yield env.timeout(depart - env.now)
            pat = line.patterns[rng.choice(len(line.patterns), p=weights)] if len(line.patterns) > 1 else line.patterns[0]
            cargo, meta = {}, None
            if line.source_hub:                   # feeder: toma del stock del hub, por orden de llegada y hasta su capacidad
                meta = {}
                room = line.capacity_t if not _isnan(line.capacity_t) else float("inf")
                for i in pat.islands:
                    taken, wsum, r0, rest = 0.0, 0.0, float("inf"), []
                    for b in hub_batches[i]:
                        if b[0] <= depart and room - taken > 1e-9:
                            q_ = min(b[1], room - taken)
                            taken += q_
                            wsum += q_ * b[2]
                            r0 = min(r0, b[3])
                            if b[1] - q_ > 1e-9:
                                rest.append([b[0], b[1] - q_, b[2], b[3]])
                        else:
                            rest.append(b)
                    hub_batches[i] = rest
                    cargo[i] = taken
                    meta[i] = (wsum / taken if taken else np.nan, r0)
                    room -= taken
                    backlog[i] = sum(b[1] for b in rest if b[0] <= depart)
            else:
                for i in pat.islands:
                    q = backlog[i] + arrived(i, last_pick[i], depart)
                    last_pick[i] = depart
                    cargo[i] = q
            tot = sum(cargo.values())
            if line.source_hub:
                pass
            elif not _isnan(line.capacity_t) and tot > line.capacity_t:
                f = line.capacity_t / tot
                for i in cargo:
                    backlog[i] = cargo[i] * (1 - f)
                    cargo[i] *= f
            else:
                for i in cargo:
                    backlog[i] = 0.0
            vid = len(voyages)
            voyages.append({"line": line.role, "voyage": vid, "vessel": vessel, "pattern": pat.itinerary, "scheduled": sched,
                            "arrive_origin": came, "load_start": load_start, "load_days": load_end - load_start, "depart": depart,
                            "wait_origin": max(0.0, load_start - max(came, 0.0)) + (depart - load_end) if came >= 0 else np.nan,
                            "delay": depart - sched, "t": sum(cargo.values()),
                            "backlog_t": sum(backlog.values())})
            if record_trace:
                where = "el hub" if line.source_hub else "Guayaquil"
                trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": f"Espera en {where}",
                              "start": max(came, 0.0), "end": load_start, "node": line.origin})
                trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": f"Carga en {where}",
                              "start": load_start, "end": load_end, "node": line.origin, "t": sum(cargo.values())})
                if depart > load_end + 1e-9:
                    trace.append({"line": line.role, "vessel": vessel, "voyage": vid, "stage": f"Espera en {where}",
                                  "start": load_end, "end": depart, "node": line.origin})
            env.process(voyage(line, vid, vessel, pat, cargo, depart, store, came, meta))
            k += 1

    for line in lines:
        env.process(dispatcher(line))
    env.run(until=horizon + 120)
    return {"voyages": voyages, "stops": stops, "deliveries": deliveries, "trace": trace, "start_day": start_day,
            "end_day": horizon}
