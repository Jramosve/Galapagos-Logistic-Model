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
    ("principal", "cv_t_per_call", "ops.sptmf.r12.payload_cv"),
    ("ruta3", "headway", "ops.itin.r3.headway"),
    ("ruta3", "cv_t_per_call", "ops.sptmf.r3.payload_cv"),
]


def calibration_table(reg: Registry, ops) -> list[dict]:
    rows = []
    if not ops.calibration:
        return rows
    import pandas as pd

    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    for line, col, pid in TARGETS:
        if pid not in reg or line not in c.index or col not in c.columns:
            continue
        obs, mod = reg.get(pid), float(c.loc[line, col])
        rows.append({"línea": line, "indicador": reg.param(pid).name or pid, "observado": obs, "modelo": mod,
                     "desviación": mod / obs - 1 if obs else np.nan})
    return rows


def check_calibration(reg: Registry, ops_by_alt: dict, plans: dict) -> CheckResult:
    name = "B3.calibracion_itinerario"
    ref = next((a for a, p in plans.items() if p.family == "A" and not p.infra_needs and not p.stub), None)
    if ref is None or ref not in ops_by_alt or not ops_by_alt[ref].calibration:
        return CheckResult(name, Status.SKIP, "Sin comparador simulado")
    tol = 0.15
    rows = calibration_table(reg, ops_by_alt[ref])
    items = [f"{r['línea']} · {r['indicador']}: modelo {r['modelo']:.2f} frente a {r['observado']:.2f} ({r['desviación']:+.0%})"
             for r in rows if not math.isnan(r["desviación"]) and abs(r["desviación"]) > tol]
    if items:
        return CheckResult(name, Status.WARN, f"Comparador {ref}: {len(items)} indicador(es) fuera de ±{tol:.0%}", items)
    return ok(name, f"Comparador {ref}: {len(rows)} indicadores dentro de ±{tol:.0%} del itinerario y de la serie SPTMF")


def check_pending(ops_by_alt: dict) -> CheckResult:
    items = [f"{a}: {', '.join(o.notes[:1])}" for a, o in ops_by_alt.items() if not o.calibration and not o.stub]
    if items:
        return CheckResult("B3.alternativas_simuladas", Status.WARN, f"{len(items)} alternativa(s) sin simular por datos pendientes", items)
    return ok("B3.alternativas_simuladas", "Todas las alternativas simuladas")


def run(reg: Registry, run_result) -> list[CheckResult]:
    return [check_calibration(reg, run_result.ops, run_result.plans), check_pending(run_result.ops)]
