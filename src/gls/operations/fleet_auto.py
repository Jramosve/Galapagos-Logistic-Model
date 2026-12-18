"""Flota dimensionada por el modelo (sin pasar por B3): buques de hoy o buques nuevos para la carga de diseño.

Lo usan el dashboard (`app/gestion.py`) y el orquestador, para que la línea de comandos y la app den las mismas cifras
(auditoría 17/12/2026, C5 y C8). Con frecuencia fijada («escalas»), cada línea (troncal, feeder, Ruta 3) sale cada H días
y su buque se dimensiona para la carga acumulada en ese tiempo con la demanda del año de diseño de la flota
(`ops.design.fleet_year`, Javi 17/12/2026): el feeder lleva la carga de las islas que abastece, y el número de buques es
un resultado (rotación ÷ H, hacia arriba). Sin buque candidato de su tipo en el catálogo, un buque «a medida».
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from gls.config.paths import DATA_DIR
from gls.config.registry import Registry

from .fleet_opt import VesselSpec, evaluate, evaluate_fleet, port_fit, solve_for_calls

CATALOG = DATA_DIR / "inputs" / "operations" / "buques_tipo.csv"
CURRENT_FLEET = {"principal": ["fusion_actual", "isla_de_la_plata"], "ruta3": ["isabella_actual", "paola"]}   # ALG, 24/11/2026
CURRENT_TYPE = {"principal": "multiproposito", "ruta3": "ruta3"}
CV_ID = {"principal": "ops.sptmf.r12.payload_cv", "ruta3": "ops.sptmf.r3.payload_cv"}


def load_catalog(path: Path = CATALOG) -> pd.DataFrame:
    return pd.read_csv(path)


def size_lines(reg: Registry, lines, dem_y: dict[str, float], catalog: pd.DataFrame, buques: str = "nuevos",
               criterio: str = "escalas", every_days=13.0, every_days_r3: float = 14.0, speed_new: float = 9.12,
               label=lambda role: role) -> tuple[dict, list[dict], dict, list[str]]:
    """Flota de cada línea. Devuelve (overrides del registro para B3/B4, filas para la tabla, diseños por línea,
    líneas que cumplen). `dem_y`: t/año por isla con la que se dimensiona (año de diseño de la flota)."""
    g = lambda pid, d=float("nan"): float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else d
    cat = catalog
    t_teu = g("net.unit.t_per_teu")
    num = lambda v: float(v) if str(v) not in ("", "nan", "None") else float("nan")
    specs = [VesselSpec(r.id, r.label, r.type, num(r.capacity_t) if str(r.capacity_t) not in ("", "nan") else num(r.capacity_teu) * t_teu,
                           num(r.speed_kn), num(r.capacity_teu), num(r.draft_m), num(r.loa_m)) for r in cat.itertuples()]
    u, z = g("ops.design.max_load_factor"), g("ops.design.peak_z")
    ov, rows, designs, ok_lines = {}, [], {}, []
    for ln in lines:
        role = ln.role
        base_id = f"{role}.{ln.origin}.{ln.origin_option}"
        lp = ln.load_t_per_day if not math.isnan(ln.load_t_per_day) else g(f"ops.loadprod.{base_id}.t_per_day")
        peak = 1 + z * g(CV_ID.get(role, "ops.sptmf.r12.payload_cv"))
        max_h = g("ops.contour.ruta3.max_headway_days", 18.0) if role == "ruta3" else g("ops.contour.max_headway_days")
        if isinstance(every_days, dict):
            H = float(every_days.get(role, every_days_r3 if role == "ruta3" else every_days.get("principal", 7.0)))
        else:
            H = every_days_r3 if role == "ruta3" else every_days
        H = H if criterio == "escalas" else max_h
        n_calls = 365 / H if criterio == "escalas" else math.ceil(365 / max_h - 1e-9)
        nodes = [ln.origin] + [st_.node for p_ in ln.patterns for st_ in p_.stops]
        limits = {n: (g(f"net.node.{n}.draft_m"), g(f"net.node.{n}.max_loa_m")) for n in nodes}
        note = ""
        current = [v for v in specs if v.id in CURRENT_FLEET.get(role, [])]
        use_current = (buques == "actuales" and current and ln.vessel_type == CURRENT_TYPE.get(role)
                       and ln.origin_option == "G0" or (buques == "actuales" and role == "ruta3" and current and ln.vessel_type == "ruta3"))
        if buques == "actuales" and not use_current:
            note = "los buques de hoy no sirven para esta solución (otro tipo de buque o de terminal): se dimensiona uno nuevo"
        if use_current:
            caps = [v.capacity_t for v in current if not math.isnan(v.capacity_t)]
            unknown = [v.label.split(" (")[0] for v in current if math.isnan(v.capacity_t)]
            vessel = VesselSpec(current[0].id, " + ".join(v.label.split(" (")[0] for v in current), current[0].type,
                                   min(caps) if caps and not unknown else float("nan"), current[0].speed_kn)
            d = evaluate_fleet(ln, dem_y, vessel, n_calls, float(len(current)), lp, u, peak, max_h)
            if unknown:
                note = "capacidad pendiente de " + ", ".join(unknown) + ": no se comprueba si la carga cabe"
        else:
            pool = [v for v in specs if v.type == ln.vessel_type and not port_fit(v, nodes, limits)
                    and not math.isnan(v.capacity_t) and not math.isnan(v.speed_kn)]
            need, d2 = solve_for_calls(ln, dem_y, n_calls, pool, lp, u, peak, max_h)
            if d2 is not None:
                d = d2
                vessel = next(v for v in pool if v.label == d2.vessel)
            else:
                v_reg = g(f"net.vessel.{ln.vessel_type}.speed_kn", float("nan"))   # velocidad del tipo en el registro (Javi 16/12/2026)
                vessel = VesselSpec("a_medida", f"Buque a medida de {f"{need:,.0f}".replace(",", ".")} t", ln.vessel_type, need,
                                       v_reg if v_reg == v_reg else speed_new)
                d = evaluate(ln, dem_y, vessel, n_calls, lp, u, peak, max_h)
                note = (note + "; " if note else "") + "sin buque candidato de su tipo en el catálogo: buque a medida (teórico)"
        ok = d.feasible_capacity and d.feasible_service and not math.isnan(d.fleet)
        rows.append({"Línea": label(role), "Frecuencia (días)": d.headway_days, "Carga por escala (t)": d.cargo_per_call_t,
                     "Capacidad necesaria (t)": d.design_cargo_t / u if u else float("nan"), "Buque": d.vessel,
                     "Rotación (d)": d.rotation_days, "Buques": d.fleet, "Espera por viaje (d)": d.wait_origin_days,
                     "Estado": "cumple" if ok else ("no cumple: " + (d.binding or "faltan datos")), "Nota": note})
        if not ok:
            continue
        ok_lines.append(role)
        designs[label(role)] = {"modo": f"{buques} · {criterio}", **d.as_dict()}
        vt = ln.vessel_type
        for st_ in ln.patterns[0].stops:
            # ritmo del medio de descarga (el tope de los camiones se vuelve a aplicar al construir las líneas)
            prod = st_.landside.equip_t_per_day if st_.landside is not None else st_.prod_t_per_day
            if st_.islands and not math.isnan(prod):
                ov[f"ops.prod.{role}.{st_.node}.{st_.option}.t_per_day"] = prod
        ov.update({f"ops.sched.{base_id}.headway_days": d.headway_days, f"ops.sched.{base_id}.fleet": d.fleet,
                   f"ops.load.{base_id}.days": d.load_days, f"ops.loadprod.{base_id}.t_per_day": lp,
                   f"net.vessel.{vt}.capacity_t": d.capacity_t, f"net.vessel.{vt}.payload_t": d.cargo_per_call_t,
                   f"net.vessel.{vt}.speed_kn": vessel.speed_kn})
    return ov, rows, designs, ok_lines

