"""B3 Simulación operativa (SimPy), v0.1.

Simula un año de operación (`ops.sim.eval_year`) por cada simulación de demanda de B1, con la red y el
calendario de la alternativa (ServicePlan de B2). Devuelve el contrato OpsResults [sim, isla] y, aparte,
la calibración con los itinerarios, la traza de la simulación 0 y los parámetros pendientes.

Lo que no se conoce queda en NaN (combustible, patio, colas de la ABG mientras falten sus parámetros).
"""
from __future__ import annotations

import math

import numpy as np

from gls.config.network_tables import load_network_tables
from gls.config.registry import Registry
from gls.contracts import DemandCube, Design, OpsResults, ServicePlan, new_cube

from .patterns import build_lines
from .reception import consolidation_delay, load_consolidation, load_rule, required_rate, uses_rule
from .sim import simulate

DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
NAN = float("nan")


def _get(reg: Registry, pid: str, default=NAN) -> float:
    return float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else default


def _daily(monthly: np.ndarray, warmup: int) -> np.ndarray:
    """t/mes (12) → t/día (365), con `warmup` días previos tomados del final del mismo año."""
    d = np.repeat(monthly / DAYS, DAYS)
    return np.concatenate([d[-warmup:], d]) if warmup else d


def fuel_rates(reg: Registry, line) -> tuple[float, float]:
    """Consumo de un buque (t/día en navegación y en puerto) según su tamaño y su velocidad (Javi 17/12/2026: un buque
    más pequeño lleva menos potencia). Ley de potencia con el buque de referencia de la flota (`ops.fuel.ref_*`):

        consumo = consumo_ref × (capacidad / capacidad_ref) ^ a × (velocidad / velocidad_ref) ^ b   (en puerto, sin b)

    `a` = `ops.fuel.size_exponent` (potencia instalada frente a tamaño, ajustada con dos buques de la flota) y
    `b` = `ops.fuel.speed_exponent` (ley del almirantazgo). Sin capacidad conocida se usa la carga por escala."""
    g = lambda pid: _get(reg, pid)
    cap = line.capacity_t if not math.isnan(line.capacity_t) else line.payload_t
    c0, v0, a, b = g("ops.fuel.ref_capacity_t"), g("ops.fuel.ref_speed_kn"), g("ops.fuel.size_exponent"), g("ops.fuel.speed_exponent")
    size = (cap / c0) ** a if cap > 0 and c0 > 0 else NAN
    speed = (line.speed_kn / v0) ** b if line.speed_kn > 0 and v0 > 0 else NAN
    return g("ops.fuel.sea_t_per_day") * size * speed, g("ops.fuel.port_t_per_day") * size


def run(reg: Registry, plan: ServicePlan, design: Design, demand: DemandCube, n_sims: int | None = None,
        year: int | None = None, tables=None) -> OpsResults:
    t = demand.fields["t"]
    sims, islands = t.coords["sim"], t.coords["island"]
    coords = {"sim": sims, "island": islands}
    out = OpsResults.empty(coords, alternative=plan.alternative, stub=False)
    for k, c in out.fields.items():
        out.fields[k] = new_cube(c.dims, coords, c.unit, values=np.full(tuple(len(coords[d]) for d in c.dims), np.nan))
    year = int(year or _get(reg, "ops.sim.eval_year", t.coords["year"][0]))
    out.year = year
    if plan.stub or plan.status == "inviable":
        out.notes.append(f"Plan {plan.alternative} {'en stub' if plan.stub else 'inviable'}: B3 no simula")
        return out
    tables = tables or load_network_tables()
    yi = t.coords["year"].index(year)
    v = t.sel(direction="in")[:, yi]                           # [sim, month, island, category]
    monthly = np.sum(v, axis=3)                                # [sim, month, island]; NaN de entrada → NaN, no cero
    annual_mean = dict(zip(islands, monthly.sum(axis=1).mean(axis=0)))
    by_cat = np.nansum(v, axis=(0, 1, 2))                       # t por categoría (todas las simulaciones e islas)
    cat_share = dict(zip(t.coords["category"], by_cat / by_cat.sum())) if by_cat.sum() > 0 else None
    lines, notes = build_lines(reg, tables, plan, annual_mean, cat_share)
    out.notes += notes
    _consolidation(reg, out, lines, annual_mean, cat_share)
    out.pending = {k: v for ln in lines for k, v in ln.pending.items()}
    out.lines = [{"role": ln.role, "origin": ln.origin, "type": ln.vessel_type, "headway_days": ln.headway_days, "headway_source": ln.headway_source,
                  "fleet": ln.fleet, "load_days": ln.load_days, "reception_days": ln.reception_days, "islands": ln.islands,
                  "patterns": [{"itinerary": p.itinerary, "stops": [s.node for s in p.stops], "weight": p.weight} for p in ln.patterns]}
                 for ln in lines]
    ok = [ln for ln in lines if not any(math.isnan(x) for x in (ln.headway_days, ln.fleet,
                                                                     ln.load_days if math.isnan(ln.load_t_per_day) else ln.load_t_per_day,
                                                                     ln.reception_days, ln.origin_delay_days,
                                                                     ln.speed_kn) + tuple(s.prod_t_per_day for p in ln.patterns
                                                                                          for s in p.stops if s.islands))]
    for ln in lines:
        if ln not in ok:
            out.notes.append(f"Línea {ln.role}: parámetros pendientes, sin simular ({', '.join(sorted(ln.pending)) or 'flota/intervalo'})")
    if not ok:
        return out
    try:
        import simpy  # noqa: F401
    except ImportError:
        out.notes.insert(0, "SimPy no está instalado en este equipo (python -m pip install simpy): la operación no se simula")
        return out

    warm = int(_get(reg, "ops.sim.warmup_days", 60))
    jitter = _get(reg, "ops.sched.departure_jitter_days", 0.0)
    contour = _get(reg, "ops.contour.e2e_max_days")
    autonomy = _get(reg, "ops.res.autonomy.perishable")
    t_cont = _get(reg, "net.unit.t_per_container")
    cont_trip = _get(reg, "net.barge.gabarras_actuales.capacity_containers")
    road = {"santa_cruz": _get(reg, "ops.road.itabaca_puerto_ayora.trip_minutes", 0.0) / 1440}
    served = {i for ln in ok for i in ln.islands}
    offshore_nodes = {n for n in tables.nodes["id"] if tables.node(n)["kind"] == "fondeo"}

    n = len(sims) if n_sims is None else min(n_sims, len(sims))
    seed = int(_get(reg, "ops.sim.seed", 20261124))
    rng = np.random.default_rng(seed)
    out.notes.append(f"Semilla de B3: {seed} (ops.sim.seed), independiente de la de demanda: todas las alternativas ven "
                     "los mismos números aleatorios en la operación")
    res = {k: np.full((len(sims), len(islands)), np.nan) for k in ("e2e", "e2e_max", "freq", "port_h", "occ", "moves")}
    sail = np.full(len(sims), np.nan)
    vdays = np.full((len(sims), 2), np.nan)                       # días de buque en navegación y en puerto (incl. espera)
    fuel = np.full((len(sims), 2), np.nan)                        # t de combustible en navegación y en puerto
    rates = {ln.role: fuel_rates(reg, ln) for ln in ok}
    island_nodes = {}
    for ln in ok:
        for p_ in ln.patterns:
            for s_ in p_.stops:
                for i_ in s_.islands:
                    island_nodes.setdefault(i_, set()).add(s_.node)
    trans = np.full(len(sims), np.nan)
    vocc = np.full(len(sims), np.nan)
    comp = np.full(len(sims), np.nan)
    pgap = np.full(len(sims), np.nan)
    cal_rows = []
    for si in range(n):
        daily = {i: _daily(monthly[si, :, j], warm) for j, i in enumerate(islands) if i in served}
        r = simulate(ok, daily, warm, rng, jitter, road, record_trace=(si == 0))
        y0, y1 = warm, warm + 365
        dl = [d for d in r["deliveries"] if y0 <= d["depart"] < y1]
        st = [s for s in r["stops"] if y0 <= s["arrive"] < y1]
        vy = [x for x in r["voyages"] if y0 <= x["depart"] < y1]
        for j, i in enumerate(islands):
            di = [d for d in dl if d["island"] == i]
            if i not in served:
                continue
            w = np.array([d["t"] for d in di])
            if w.sum() > 0:
                res["e2e"][si, j] = np.average([d["e2e_mean"] for d in di], weights=w)
                res["e2e_max"][si, j] = max(d["e2e_max"] for d in di)
            res["freq"][si, j] = len(di) / 12
            # escalas de la propia isla (antes: todas las escalas de los viajes que la servían, con lo que un viaje que
            # abastecía a dos islas contaba sus escalas dos veces; auditoría 16/12/2026)
            nodes_i = island_nodes.get(i, set())
            ph = sum((s["leave"] - s["start"]) * 24 for s in st if s["node"] in nodes_i)
            res["port_h"][si, j] = ph
            res["occ"][si, j] = ph / 8760
            res["moves"][si, j] = w.sum() / t_cont if not math.isnan(t_cont) else np.nan
        sail[si] = sum(x.get("sea_days", np.nan) for x in vy) * 24
        # días de buque y combustible: cada escala y cada viaje cuentan una vez; consumo según el tamaño del buque
        sea_d = port_d = f_sea = f_port = 0.0
        for x in vy:
            fr = rates[x["line"]]
            p_d = sum(s["leave"] - s["arrive"] for s in st if s["voyage"] == x["voyage"])
            p_d += np.nan_to_num(x["load_days"]) + np.nan_to_num(x["wait_origin"])
            sea_d += x.get("sea_days", np.nan)
            port_d += p_d
            f_sea += x.get("sea_days", np.nan) * fr[0]
            f_port += p_d * fr[1]
        vdays[si, :] = (sea_d, port_d)
        fuel[si, :] = (f_sea, f_port)
        off_t = sum(s["t"] for s in st if s["node"] in offshore_nodes)
        trans[si] = off_t / (cont_trip * t_cont) if not (math.isnan(t_cont) or math.isnan(cont_trip)) else np.nan
        caps = {ln.role: ln.capacity_t for ln in ok}
        loads = [x["t"] / caps[x["line"]] for x in vy if not math.isnan(caps[x["line"]])]
        vocc[si] = np.mean(loads) if loads else np.nan
        if not math.isnan(contour):
            tt = sum(d["t"] for d in dl)
            comp[si] = sum(d["t"] for d in dl if d["e2e_max"] <= contour) / tt if tt else np.nan
        if not math.isnan(autonomy):
            gaps = []
            for i in served:
                ends = sorted(d["end"] for d in r["deliveries"] if d["island"] == i and y0 <= d["end"] < y1)
                gaps += list(np.diff(ends))
            pgap[si] = float(np.mean(np.array(gaps) > autonomy)) if gaps else np.nan
        for ln in ok:
            vv = [x for x in vy if x["line"] == ln.role]
            cyc = []
            for vessel in {x["vessel"] for x in vv}:
                a = sorted(x["arrive_origin"] for x in r["voyages"] if x["line"] == ln.role and x["vessel"] == vessel and x["arrive_origin"] >= 0)
                cyc += list(np.diff(a))
            ss = [s for s in st if s["line"] == ln.role]
            loads_t = np.array([x["t"] for x in vv])
            cal_rows.append({"sim": si, "line": ln.role, "departures": len(vv),
                             "headway": float(np.mean(np.diff(sorted(x["depart"] for x in vv)))) if len(vv) > 1 else np.nan,
                             "rotation": float(np.mean(cyc)) if cyc else np.nan,
                             "wait_origin": float(np.nanmean([x["wait_origin"] for x in vv])) if vv else np.nan,
                             "load_days": float(np.mean([x["load_days"] for x in vv])) if vv else np.nan,
                             "t_per_call": float(loads_t.mean()) if len(loads_t) else np.nan,
                             "cv_t_per_call": float(loads_t.std(ddof=1) / loads_t.mean()) if len(loads_t) > 1 and loads_t.mean() else np.nan,
                             "backlog_t": float(np.mean([x["backlog_t"] for x in vv])) if vv else np.nan,
                             "queue_days": float(np.mean([s["queue_days"] for s in ss])) if ss else np.nan,
                             **{f"stay_{s_node}": float(np.mean([s["leave"] - s["arrive"] for s in ss if s["node"] == s_node]))
                                for s_node in {s["node"] for s in ss}}})
        if si == 0:
            out.trace = [{**x, **{k: x[k] - warm for k in ("start", "end", "start_dis", "end_dis") if k in x}} for x in r["trace"]
                         if x["end"] >= warm and x["start"] < warm + 365]
    F = out.fields
    F["e2e_days"].values[:] = res["e2e"]
    F["frequency_per_month"].values[:] = res["freq"]
    F["port_hours"].values[:] = res["port_h"]
    F["berth_occupancy"].values[:] = res["occ"]
    F["moves"].values[:] = res["moves"]
    F["sailing_hours"].values[:] = sail
    F["transshipments"].values[:] = trans
    F["vessel_occupancy"].values[:] = vocc
    F["contour_compliance"].values[:] = comp
    F["p_gap_gt_autonomy"].values[:] = pgap
    F["fuel_t"].values[:] = fuel.sum(axis=1)
    out.extras["e2e_max_days"] = res["e2e_max"]
    out.extras["vessel_sea_days"], out.extras["vessel_port_days"] = vdays[:, 0], vdays[:, 1]
    out.extras["fuel_sea_t"], out.extras["fuel_port_t"] = fuel[:, 0], fuel[:, 1]
    out.extras["fuel_rates"] = {k: {"sea_t_per_day": a, "port_t_per_day": b} for k, (a, b) in rates.items()}
    _reception(reg, out, ok, monthly, islands, cat_share, design)
    out.calibration = cal_rows
    out.n_simulated = n
    if n < len(sims):
        out.notes.append(f"Simuladas {n} de {len(sims)} simulaciones (resto en NaN)")
    for k in ("abg_queue_hours",) + (() if out.extras.get("reception") else ("yard_inventory_peak_t", "dwell_days")):
        out.notes.append(f"{k}: pendiente (faltan parámetros: consumos, permanencia en patio, tiempos de inspección)")
    return out


def _reception(reg: Registry, out: OpsResults, lines, monthly: np.ndarray, islands: list, cat_share: dict | None,
               design: Design) -> None:
    """Patio de la terminal nueva con la regla de recepción por tipo de carga (`reception`): espera media hasta el zarpe
    (`dwell_days`) y toneladas de cada isla en el patio en la punta del ciclo (`yard_inventory_peak_t`), por simulación,
    con la carga media por escala del año (la estacionalidad la añade el factor punta del patio en B4). En `extras`,
    la tabla por línea y tipo de carga con la carga por escala de la mediana de las simulaciones, y la punta del patio con
    la demanda de diseño (`reception_lines`, para el patio de B4)."""
    rule = load_rule(reg)
    rows_ = [ln for ln in lines if uses_rule(ln.origin) and not ln.source_hub]
    if not rows_ or not rule.ok or not cat_share:
        return
    annual = monthly.sum(axis=1)                                 # [sim, isla]
    F = out.fields
    table = []
    for ln in rows_:
        H = ln.headway_days
        idx = [islands.index(i) for i in ln.islands if i in islands]
        t_call = annual[:, idx].sum(axis=1) * H / 365            # [sim]
        peak = np.array([rule.peak_t(x, H, cat_share) if x == x else np.nan for x in t_call])
        for j in idx:
            share = np.where(t_call > 0, annual[:, j] * H / 365 / np.where(t_call > 0, t_call, 1), np.nan)
            F["dwell_days"].values[:, j] = rule.mean_wait(cat_share)
            F["yard_inventory_peak_t"].values[:, j] = peak * share
        s = rule.summary(float(np.nanmedian(t_call)), H, cat_share)
        s.insert(0, "line", ln.role)
        s["window_days"], s["headway_days"] = rule.window_days, H
        table += s.to_dict("records")
        t_design = sum(design.design_demand_t_year.get(i, np.nan) for i in ln.islands) * H / 365
        out.extras.setdefault("reception_lines", []).append({"line": ln.role, "origin": ln.origin, "islands": list(ln.islands),
                                                              "headway_days": H, "t_per_call_design": t_design,
                                                              "peak_design_t": rule.peak_t(t_design, H, cat_share)})
    out.extras["reception"] = table


def _consolidation(reg: Registry, out: OpsResults, lines, annual_t: dict, cat_share: dict | None) -> None:
    """Consolidación de la carga suelta en contenedores en PuertoGal (Javi, 16/12/2026), con la carga media del año.

    Terminal nueva: la carga entra por tipos según la regla de recepción y se consolida desde que llega. Con
    `ops.consol.auto` = 1, cuadrillas = las que hacen falta para acabar cada escala antes del zarpe (sin retraso); con 0,
    las de hoy, repartidas entre líneas por toneladas, y el zarpe se retrasa lo que tarde en acabar. Si la carga que llega
    supera la capacidad, la línea no se puede operar (NaN y nota). Operación actual (Caraguay): solo se informa la
    utilización (la calibración con los itinerarios SPTMF ya incluye lo que tarda hoy)."""
    rule, cons = load_rule(reg), load_consolidation(reg)
    if cons.pending or not cat_share:
        for ln in lines:
            if uses_rule(ln.origin) and not ln.source_hub:
                ln.pending.update(cons.pending)
        return
    own = [ln for ln in lines if not ln.source_hub]
    rate_line = {ln.role: sum(annual_t.get(i, 0.0) for i in ln.islands) / 365 for ln in own}
    total = sum(rate_line.values())
    rows = []
    for ln in own:
        H = ln.headway_days
        t_call = rate_line[ln.role] * H
        row = {"line": ln.role, "origin": ln.origin, "t_per_day": rate_line[ln.role], "t_per_call": t_call,
               "crew_t_per_day": cons.crew_t_per_day, "crews_today": cons.crews,
               "utilization_today": total / (cons.crews * cons.crew_t_per_day)}
        if uses_rule(ln.origin) and rule.ok:
            need = required_rate(rule, cat_share, t_call, H)
            if cons.auto:
                crews = math.ceil(need / cons.crew_t_per_day - 1e-9) if need == need else np.nan
                rate = crews * cons.crew_t_per_day
            else:
                crews = cons.crews * rate_line[ln.role] / total if total else np.nan
                rate = crews * cons.crew_t_per_day
            delay = consolidation_delay(rule, cat_share, t_call, H, rate)
            row.update({"required_t_per_day": need, "crews": crews, "rate_t_per_day": rate, "delay_days": delay})
            if delay == float("inf"):
                ln.origin_delay_days = np.nan
                out.notes.append(f"Línea {ln.role}: la consolidación en PuertoGal ({cons.crew_t_per_day:.0f} t/día por cuadrilla) no da "
                                 f"abasto a {rate_line[ln.role]:.0f} t/día: la carga se acumula sin límite")
            elif delay == delay:
                ln.origin_delay_days = delay
        rows.append(row)
    out.extras["consolidation"] = rows
