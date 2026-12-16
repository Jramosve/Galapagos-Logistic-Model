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
from .reception import load_rule, uses_rule
from .sim import simulate

DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
NAN = float("nan")


def _get(reg: Registry, pid: str, default=NAN) -> float:
    return float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else default


def _daily(monthly: np.ndarray, warmup: int) -> np.ndarray:
    """t/mes (12) → t/día (365), con `warmup` días previos tomados del final del mismo año."""
    d = np.repeat(monthly / DAYS, DAYS)
    return np.concatenate([d[-warmup:], d]) if warmup else d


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
    out.pending = {k: v for ln in lines for k, v in ln.pending.items()}
    out.lines = [{"role": ln.role, "type": ln.vessel_type, "headway_days": ln.headway_days, "headway_source": ln.headway_source,
                  "fleet": ln.fleet, "load_days": ln.load_days, "reception_days": ln.reception_days, "islands": ln.islands,
                  "patterns": [{"itinerary": p.itinerary, "stops": [s.node for s in p.stops], "weight": p.weight} for p in ln.patterns]}
                 for ln in lines]
    ok = [ln for ln in lines if not any(math.isnan(x) for x in (ln.headway_days, ln.fleet,
                                                                     ln.load_days if math.isnan(ln.load_t_per_day) else ln.load_t_per_day,
                                                                     ln.reception_days,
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
            nodes_i = {s["node"] for s in st for d in di if d["voyage"] == s["voyage"]}
            ph = sum((s["leave"] - s["start"]) * 24 for s in st if s["node"] in nodes_i)
            res["port_h"][si, j] = ph
            res["occ"][si, j] = ph / 8760
            res["moves"][si, j] = w.sum() / t_cont if not math.isnan(t_cont) else np.nan
        sail[si] = sum(x.get("sea_days", np.nan) for x in vy) * 24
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
    out.extras = {"e2e_max_days": res["e2e_max"]}
    _reception(reg, out, ok, monthly, islands, cat_share, design)
    out.calibration = cal_rows
    out.n_simulated = n
    if n < len(sims):
        out.notes.append(f"Simuladas {n} de {len(sims)} simulaciones (resto en NaN)")
    for k in ("fuel_t", "abg_queue_hours") + (() if out.extras.get("reception") else ("yard_inventory_peak_t", "dwell_days")):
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
