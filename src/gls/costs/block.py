"""B4 Costes: CapEx y OpEx por línea, simulación y año, en USD constantes.

Cadena (ver `docs/b4_model_spec.md`):
1. Estructura activa para la configuración de red (`structure.active_items`).
2. CapEx inicial = coste unitario × cantidad por partida y emplazamiento (cantidad de ingeniería o fórmula del modelo),
   colocado en el año anterior al inicio de la operación; costes indirectos como % de su base; reposición en los
   múltiplos de la vida útil dentro del horizonte.
3. OpEx por línea = coste unitario × driver [sim, año] (× factor), o % de un CapEx o de otras líneas de OpEx;
   margen sobre el coste de operación de toda la cadena (Javi 16/12/2026).
Costes unitarios: `cost.capex.<partida>[.<sitio>]` y `cost.opex.<partida>` del registro, sorteados por simulación
según su distribución (fixed o triangular) con la semilla `cost.mc.seed`. Lo que falta queda en NaN y en `pending`.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from gls.config.paths import DATA_DIR
from gls.config.registry import Registry
from gls.contracts import COST_LINE_COLUMNS, CostFrame, DemandCube, Design, OpsResults, ServicePlan

from .quantities import NAN, Drivers, Sizing, rget
from .structure import active_items

LIFE = DATA_DIR / "inputs" / "costs" / "useful_life.csv"


def _sampler(reg: Registry, n: int):
    """Sorteo de cada coste unitario con su propio generador (semilla común + id), para que un mismo coste salga igual en
    todas las alternativas aunque cada una pida los costes en otro orden (Javi 16/12/2026: los costes comunes deben coincidir)."""
    import zlib

    seed = rget(reg, "cost.mc.seed")
    cache: dict[str, np.ndarray] = {}

    def draw(pid: str) -> np.ndarray:
        if pid not in cache:
            rng = np.random.default_rng(None if math.isnan(seed) else [int(seed), zlib.crc32(pid.encode())])
            if pid not in reg or reg.param(pid).base is None:
                cache[pid] = np.full(n, NAN)
            else:
                p = reg.param(pid)
                if p.distribution == "triangular" and p.low is not None and p.high is not None and p.low <= p.base <= p.high \
                        and p.low < p.high:
                    cache[pid] = rng.triangular(p.low, p.base, p.high, n)
                else:
                    cache[pid] = np.full(n, float(p.base))
        return cache[pid]
    return draw


def _first(reg: Registry, ids: list[str]) -> str | None:
    return next((i for i in ids if i in reg and reg.param(i).base is not None), None)


def run(reg: Registry, plan: ServicePlan, design: Design, ops: OpsResults, demand: DemandCube | None = None,
        tables=None) -> CostFrame:
    cf = CostFrame(alternative=plan.alternative, stub=True)
    if demand is None or plan.stub or plan.status == "inviable":
        cf.notes.append("Sin plan viable o sin demanda: B4 no calcula")
        return cf
    from gls.config.network_tables import load_network_tables

    tables = tables or load_network_tables()
    start, H = rget(reg, "fin.horizon.start_year"), rget(reg, "fin.horizon.years")
    t = demand.fields["t"]
    nc = rget(reg, "cost.capex.construction_years")
    n_build = int(nc) if not math.isnan(nc) and nc >= 1 else 1
    first = max(int(start) - n_build, t.coords["year"][0])
    years = [y for y in t.coords["year"] if first <= y <= start + H - 1]
    sims = list(t.coords["sim"])
    n, ny = len(sims), len(years)
    y0 = years.index(int(start) - 1) if int(start) - 1 in years else 0
    op_mask = np.array([y >= start for y in years], float)
    draw = _sampler(reg, n)
    cx, ox, notes = active_items(tables, plan.config)
    cf.notes += notes
    if math.isnan(nc):
        cf.pending["cost.capex.construction_years"] = "Años de obra antes del inicio de la operación (calendario de inversión)"
    elif int(start) - n_build < t.coords["year"][0]:
        cf.notes.append(f"Obra de {n_build} años recortada al primer año del cubo de demanda ({t.coords['year'][0]})")
    size = Sizing(reg, plan, design, ops)
    drv = Drivers(reg, plan, ops, demand, years, op_mask)
    life = pd.read_csv(LIFE, dtype=str, keep_default_na=False).set_index("vida_util")
    lines, vals = [], []

    def add(meta: dict, v: np.ndarray, why: str = ""):
        live = op_mask.astype(bool) if meta["kind"] == "opex" else (np.arange(ny) == y0)
        if not why and np.isnan(v[:, live]).all():
            why = "depende de líneas pendientes"
        status = "pendiente" if why else "ok"
        lines.append({**{c: "" for c in COST_LINE_COLUMNS}, **meta, "status": status, "pending": why})
        vals.append(v)
        if why and why != "depende de líneas pendientes":
            for w in why.split(", "):
                cf.pending.setdefault(w, f"{meta['item']} {meta['label']}")

    # ---------------------------------------------------------------- CapEx directo
    initial: dict[int, np.ndarray] = {}
    for r in cx[cx["qty_key"] != "pct"].to_dict("records") if len(cx) else []:
        q, why_q = size(r["id"], r["qty_key"], r["site"], r["node"])
        uid = _first(reg, [f"cost.capex.{r['id']}.{r['site']}", f"cost.capex.{r['id']}"]) or f"cost.capex.{r['id']}"
        u = draw(uid)
        why = ", ".join(x for x in (why_q, uid if np.isnan(u).all() else "") if x)
        v = np.zeros((n, ny))
        v[:, y0] = u * q
        meta = {"line": f"{r['id']}@{r['site']}", "item": r["id"], "kind": "capex", "tramo": r["tramo"], "site": r["site"],
                "categoria": r["categoria"], "grupo": r["grupo"], "partida": r["categoria"], "label": r["partida"],
                "label_en": r["partida_en"], "actor": r["actor"], "naturaleza": "coste real", "capex_method": r["metodo"],
                "replacement": "", "unit_cost_id": uid, "qty_key": r["qty_key"], "quantity": q, "unit": r["unidad"]}
        initial[len(lines)] = v[:, y0]
        add(meta, v, why)
        lr = life.loc[r["vida_util"]] if r["vida_util"] in life.index else None
        if lr is not None and lr["replace"] == "1":
            lid = f"net.life.{r['id']}.years" if f"net.life.{r['id']}.years" in reg else lr["registry_id"]
            L = rget(reg, lid)
            if math.isnan(L):
                cf.pending.setdefault(lid, "Vida útil para la reposición")
                continue
            rep = np.zeros((n, ny))
            k = 1
            while y0 + int(round(k * L)) < ny:
                rep[:, y0 + int(round(k * L))] = v[:, y0]
                k += 1
            if k > 1:
                add({**meta, "line": meta["line"] + "#rep", "replacement": "sí", "label": meta["label"] + " (reposición)"},
                    rep, why)

    # ---------------------------------------------------------------- costes indirectos (% de su base)
    L0 = pd.DataFrame(lines)
    for r in cx[cx["qty_key"] == "pct"].to_dict("records") if len(cx) else []:
        base_spec = r["pct_base"]
        cats, _, where = base_spec.partition("@")
        cats = [c.capitalize() for c in cats.split("+")]
        m = L0["categoria"].isin(cats) & (L0["replacement"] == "")
        if where:
            m &= L0["tramo"] == where
        idx = [i for i in np.flatnonzero(m.to_numpy()) if i in initial]
        base = np.sum([initial[i] for i in idx], axis=0) if idx else np.zeros(n)
        uid = f"cost.capex.{r['id']}"
        rate = draw(uid)
        v = np.zeros((n, ny))
        v[:, y0] = rate * base
        add({"line": f"{r['id']}@sistema", "item": r["id"], "kind": "capex", "tramo": "general", "site": "sistema",
             "categoria": r["categoria"], "grupo": r["grupo"], "partida": r["categoria"], "label": r["partida"],
             "label_en": r["partida_en"], "actor": r["actor"], "naturaleza": "coste real", "capex_method": "paramétrico",
             "replacement": "", "unit_cost_id": uid, "qty_key": f"% de {base_spec}", "quantity": NAN, "unit": "%"},
            v, uid if np.isnan(rate).all() else "")

    # ---------------------------------------------------------------- OpEx
    L0 = pd.DataFrame(lines) if lines else pd.DataFrame(columns=list(COST_LINE_COLUMNS))
    capex_init = {i: initial[i] for i in initial}

    def capex_base(cat: str, tramo: str) -> np.ndarray:
        m = (L0["kind"] == "capex") & (L0["replacement"] == "") if len(L0) else pd.Series([], dtype=bool)
        if cat == "all":
            pass
        elif cat.startswith("item:"):
            m &= L0["item"] == cat[5:]
        else:
            m &= L0["categoria"].str.lower() == cat
        if tramo != "sociedad":
            m &= L0["tramo"] == tramo
        idx = [i for i in np.flatnonzero(m.to_numpy()) if i in capex_init]
        return np.sum([capex_init[i] for i in idx], axis=0) if idx else np.zeros(n)

    staged = []
    for r in ox.to_dict("records"):
        key = r["driver_key"]
        meta = {"line": r["id"], "item": r["id"], "kind": "opex", "tramo": r["tramo"], "site": "", "categoria": r["bloque"],
                "grupo": r["bloque"], "partida": r["partida"], "label": r["subpartida"], "label_en": r["subpartida_en"],
                "actor": r["actor"], "naturaleza": r["naturaleza"], "capex_method": "na", "replacement": "",
                "unit_cost_id": r["unit_cost_id"] or f"cost.opex.{r['id']}", "qty_key": key, "quantity": NAN, "unit": r["unidad_coste"]}
        if key.startswith("pct_opex") or key == "margin":
            staged.append((r, meta))
            continue
        uid = meta["unit_cost_id"]
        if r.get("nivel_salarial"):
            # salario = medio de Guayaquil × nivel del puesto × (1 + recargo de Galápagos en las islas), mensual → anual
            ids = ["cost.wage.base_gye", f"cost.wage.level.{r['nivel_salarial']}"] + (["cost.wage.island_premium"] if r["tramo"] == "islas" else [])
            parts = [draw(i) for i in ids]
            u = parts[0] * parts[1] * ((1 + parts[2]) if len(parts) > 2 else 1) * 12
            miss = [i for i, x in zip(ids, parts) if np.isnan(x).all()]
            uid = " × ".join(ids)
            meta["unit_cost_id"] = uid
        else:
            u = draw(uid)
            miss = [uid] if np.isnan(u).all() else []
            if uid in reg and reg.param(uid).unit.endswith("/month"):
                u = u * 12                                    # coste mensual → anual
        if key == "pct_capex_equipment":
            m = (L0["kind"] == "capex") & (L0["replacement"] == "") & (L0["categoria"] == "Equipamiento") & (L0["tramo"] == r["tramo"]) \
                if len(L0) else pd.Series([], dtype=bool)
            tot = np.zeros(n)
            for i in np.flatnonzero(m.to_numpy()):
                if i in capex_init:
                    it = L0.loc[i, "item"]
                    rate = draw(f"cost.mr.{it}") if f"cost.mr.{it}" in reg else u
                    tot = tot + rate * capex_init[i]
            add(meta, tot[:, None] * op_mask[None, :], ", ".join(miss) if not m.any() and miss else "")
            continue
        if key.startswith("pct_capex"):
            spec = key.split(":", 1)[1]
            base = capex_base("item:" + spec.split(":", 1)[1] if spec.startswith("item") else spec, r["tramo"])
            v = (u * base)[:, None] * op_mask[None, :]
        else:
            if key == "reg":
                qid = f"cost.qty.{r['id']}"
                q = rget(reg, qid)
                d = np.full((n, ny), q) * op_mask[None, :]
                if r["comportamiento"] == "semifijo":
                    d = d * drv.scale
                if math.isnan(q):
                    miss.append(qid)
            else:
                d, why, _ = drv.get(key)
                if d is None:
                    d = np.full((n, ny), NAN)
                    miss.append(why)
                elif why:
                    miss.append(why)
            if r["qty_factor"]:
                inv = r["qty_factor"].startswith("1/")
                fid = r["qty_factor"][2:] if inv else r["qty_factor"]
                f = draw(fid)
                if np.isnan(f).all():
                    miss.append(fid)
                f = 1 / f if inv else f
                d = d * f[:, None]
            v = u[:, None] * d
        add(meta, v, ", ".join(miss))
    for r, meta in staged:
        L1 = pd.DataFrame(lines)
        V = np.stack(vals, axis=2)
        if r["driver_key"] == "margin":
            # margen solo sobre los servicios propios del operador (columna `margen` = 1; Javi 17/12/2026), sin transferencias
            own = set(ox.loc[ox["margen"].astype(str) == "1", "id"]) if "margen" in ox else set(ox["id"])
            m = (L1["kind"] == "opex") & (L1["naturaleza"] != "transferencia") & L1["item"].isin(own)
            uid = "cost.maritime.margin"
        else:
            spec = r["driver_key"].split(":", 1)[1]
            ids = spec.split("+") if spec.startswith("OX") else None
            m = L1["item"].isin(ids) if ids else ((L1["partida"] == spec) & (L1["tramo"] == r["tramo"]) & (L1["kind"] == "opex"))
            uid = f"cost.opex.{r['id']}"
        u = draw(uid)
        v = u[:, None] * np.sum(V[:, :, m.to_numpy()], axis=2)
        add({**meta, "unit_cost_id": uid}, v, uid if np.isnan(u).all() else "")

    # calendario de inversión: el CapEx inicial (no la reposición) se reparte a partes iguales en los años de obra
    build = list(range(max(0, y0 - n_build + 1), y0 + 1))
    for i, ln in enumerate(lines):
        if ln["kind"] == "capex" and not ln["replacement"] and len(build) > 1:
            tot = vals[i][:, y0].copy()
            vals[i][:, build] = (tot / len(build))[:, None]
    cf.notes.append(f"CapEx inicial repartido en {len(build)} año(s) de obra: {years[build[0]]}–{years[build[-1]]}; "
                    "reposiciones en el año en que vence la vida útil")
    cf.lines = pd.DataFrame(lines, columns=list(COST_LINE_COLUMNS))
    cf.values = np.stack(vals, axis=2) if vals else np.zeros((n, ny, 0))
    cf.sims, cf.years, cf.stub = sims, years, False
    k = (cf.lines["status"] == "pendiente").sum()
    cf.notes.insert(0, f"{len(cf.lines)} líneas de coste ({k} pendientes de coste unitario o cantidad)")
    return cf
