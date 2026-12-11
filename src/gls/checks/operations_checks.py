"""Checks de B3: calibración del comparador con los itinerarios SPTMF y la variabilidad SPTMF."""
from __future__ import annotations

import math

import numpy as np

from gls.config.registry import Registry

from .base import CheckResult, Status, from_issues, ok

# objetivo del itinerario → (línea, columna de la calibración de B3, id del registro)
TARGETS = [
    ("principal", "headway", "ops.itin.r12.headway"),
    ("principal", "rotation", "ops.itin.r12.rotation"),
    ("principal", "wait_origin", "ops.itin.r12.wait_gye"),
    ("principal", "stay_sc_fondeo", "ops.itin.r12.sc_stay"),
    ("ruta3", "headway", "ops.itin.r3.headway"),
]
# Variabilidad de la carga por escala: el «observado» es una aproximación por buque y mes (serie SPTMF mensual), no
# pesos por escala, y el modelo solo la genera a través del remuestreo del histórico mensual. Se informa aparte y sin
# aprobar ni suspender hasta tener pesos por escala (auditoría fase 1A, 25/11/2026).
PROXY_TARGETS = [
    ("principal", "cv_t_per_call", "ops.sptmf.r12.payload_cv"),
    ("ruta3", "cv_t_per_call", "ops.sptmf.r3.payload_cv"),
]


def calibration_table(reg: Registry, ops, targets=None) -> list[dict]:
    targets = TARGETS if targets is None else targets
    rows = []
    if not ops.calibration:
        return rows
    import pandas as pd

    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    for line, col, pid in targets:
        if pid not in reg or line not in c.index or col not in c.columns:
            continue
        obs, mod = reg.get(pid), float(c.loc[line, col])
        rows.append({"línea": line, "indicador": reg.param(pid).name or pid, "observado": obs, "modelo": mod,
                     "desviación": mod / obs - 1 if obs else np.nan})
    return rows


def check_calibration(reg: Registry, ops_by_alt: dict, plans: dict) -> CheckResult:
    name = "B3.calibracion_itinerario"
    ref = next((a for a, p in plans.items() if p.family == "1" and not p.infra_needs and not p.stub), None)
    if ref is None or ref not in ops_by_alt or not ops_by_alt[ref].calibration:
        return CheckResult(name, Status.SKIP, "Sin comparador simulado")
    tol = 0.15
    rows = calibration_table(reg, ops_by_alt[ref])
    items = [f"{r['línea']} · {r['indicador']}: modelo {r['modelo']:.2f} frente a {r['observado']:.2f} ({r['desviación']:+.0%})"
             for r in rows if not math.isnan(r["desviación"]) and abs(r["desviación"]) > tol]
    if items:
        return CheckResult(name, Status.WARN, f"Comparador {ref}: {len(items)} indicador(es) fuera de ±{tol:.0%}", items)
    return ok(name, f"Comparador {ref}: {len(rows)} indicadores dentro de ±{tol:.0%} del itinerario y de la serie SPTMF")


def check_load_variability(reg: Registry, ops_by_alt: dict, plans: dict, history_loaded: bool) -> CheckResult:
    """Variabilidad de la carga por escala frente a la aproximación SPTMF por buque y mes: sin calibrar."""
    name = "B3.variabilidad_por_escala"
    ref = next((a for a, p in plans.items() if p.family == "1" and not p.infra_needs and not p.stub), None)
    if ref is None or ref not in ops_by_alt or not ops_by_alt[ref].calibration:
        return CheckResult(name, Status.SKIP, "Sin comparador simulado")
    rows = calibration_table(reg, ops_by_alt[ref], PROXY_TARGETS)
    items = [f"{r['línea']}: modelo {r['modelo']:.2f} frente a {r['observado']:.2f} (aproximación por buque y mes)" for r in rows]
    items.append("Para calibrarla hacen falta pesos por escala con fecha (manifiestos SPTMF / Seporgalsa)")
    if not history_loaded:
        items.append("Sin históricos en esta máquina: el remuestreo mensual está apagado y la variabilidad sale más baja")
    return CheckResult(name, Status.WARN, "Sin calibrar: el objetivo es una aproximación, no un dato por escala", items)


def check_pending(ops_by_alt: dict) -> CheckResult:
    items = [f"{a}: {next((n for n in o.notes if 'pendientes' in n), o.notes[0] if o.notes else 'sin simular')}"
             for a, o in ops_by_alt.items() if not o.calibration and not o.stub]
    if items:
        return CheckResult("B3.alternativas_simuladas", Status.WARN, f"{len(items)} alternativa(s) sin simular por datos pendientes", items)
    return ok("B3.alternativas_simuladas", "Todas las alternativas simuladas")


# Configuración del itinerario publicado (objetivo de calibración) frente a la base del modelo (decisión ALG):
# id del parámetro de la base → id del valor del itinerario.
ITINERARY_SETUP = {"ops.sched.principal.caraguay.G0.fleet": "ops.itin.r12.fleet",
                   "ops.return_call.principal.sc_fondeo.offshore_actual.days": "ops.itin.r12.sc_return_call"}


def itinerary_ops(reg: Registry, run_result, n_sims: int = 200):
    """El comparador simulado con la flota y la escala de vacíos del itinerario SPTMF, para calibrar el simulador
    contra ese itinerario aunque la base del modelo use la configuración actual de ALG."""
    from gls import operations

    ref = next((a for a, p in run_result.plans.items() if p.family == "1" and not p.infra_needs and not p.stub), None)
    ov = {k: reg.get(v) for k, v in ITINERARY_SETUP.items() if v in reg and k in reg}
    if ref is None or not ov:
        return run_result.ops
    o = operations.run(reg.with_overrides(ov), run_result.plans[ref], run_result.designs[ref], run_result.demand, n_sims=n_sims)
    return {**run_result.ops, ref: o}


def run(reg: Registry, run_result) -> list[CheckResult]:
    it_ops = itinerary_ops(reg, run_result)
    history_loaded = not any("Históricos no disponibles" in n for n in run_result.demand.notes)
    return [check_calibration(reg, it_ops, run_result.plans),
            check_load_variability(reg, it_ops, run_result.plans, history_loaded), check_pending(run_result.ops)]
