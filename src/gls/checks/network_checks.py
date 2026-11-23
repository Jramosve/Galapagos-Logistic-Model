"""Checks de B2: tablas de red, calibración con la operación de 2025 y coherencia de tiempos."""
from __future__ import annotations

import math

from gls.config.registry import Registry

from .base import CheckResult, Status, from_issues, ok


def check_tables(tables) -> CheckResult:
    return from_issues("B2.tablas_red", tables.validate(), ok_message=(
        f"{len(tables.nodes)} nodos, {len(tables.links)} enlaces, {len(tables.decisions)} opciones en "
        f"{len(tables.decision_names)} decisiones, {len(tables.rules)} reglas, {len(tables.routes)} rutas"))


def check_calibration(reg: Registry, plans: dict) -> CheckResult:
    """La configuración comparador (familia A sin inversiones) debe reproducir las escalas de 2025."""
    name = "B2.calibracion_escalas_2025"
    tol = reg.get("chk.tol.calibration")
    ref = next((p for p in plans.values() if p.family == "A" and not p.infra_needs and not p.stub), None)
    if ref is None:
        return CheckResult(name, Status.SKIP, "Ninguna configuración comparador sin inversiones en el escenario")
    items = []
    for c in ref.calibration:
        m, o = c["model_calls"], c["observed_calls_2025"]
        if isinstance(m, float) and math.isnan(m):
            items.append(f"{c['role']}: escalas del modelo en NaN (parámetros pendientes)")
            continue
        dev = m / o - 1
        if abs(dev) > tol:
            items.append(f"{c['role']}: modelo {m:.1f} escalas ({c['model_t']:,.0f} t) frente a {o:.0f} observadas "
                         f"({c['observed_t_2025']:,.0f} t), {dev:+.0%}")
    if items:
        items.append("Posible causa: el reparto provisional por isla (Isabela 8,5 %) o carga de Isabela en la ruta principal")
        return CheckResult(name, Status.WARN, f"Configuración {ref.alternative} fuera de ±{tol:.0%}", items)
    return ok(name, f"Configuración {ref.alternative} dentro de ±{tol:.0%}")


def check_port_times(reg: Registry) -> CheckResult:
    """Estancias de Javi en las islas frente a la duración de la descarga del registro."""
    name = "B2.tiempos_en_islas"
    ids = ["ops.time.port.principal.sc_fondeo.offshore_actual", "ops.time.port.principal.itabaca_fondeo.offshore_actual"]
    if not all(i in reg for i in ids) or "ops.port.discharge_days" not in reg:
        return CheckResult(name, Status.SKIP, "Faltan tiempos")
    s = sum(reg.get(i) for i in ids)
    p = reg.param("ops.port.discharge_days")
    if p.low is not None and s < p.low:
        return CheckResult(name, Status.WARN, f"Estancias en islas {s:g} d < descarga registrada {p.low:g}–{p.high:g} d",
                           ["Pedir desglose de la rotación (espera, fondeo, descarga, vacíos, navegación)"])
    return ok(name, f"Estancias en islas {s:g} d coherentes con la descarga registrada")


def check_plans(plans: dict) -> CheckResult:
    issues, warns = [], []
    for a, p in plans.items():
        if p.stub:
            continue
        if p.status == "inviable":
            issues.append(f"{a}: inviable ({'; '.join(p.violations)})")
        if p.redundant:
            warns.append(f"{a}: inversiones sin uso {p.redundant}")
    if issues:
        return CheckResult("B2.configuraciones", Status.FAIL, "Configuraciones inviables", issues + warns)
    n = max((len(p.pending_inputs) for p in plans.values()), default=0)
    msg = f"{len(plans)} configuraciones compatibles; hasta {n} parámetros pendientes (NaN)"
    return from_issues("B2.configuraciones", warns, level=Status.WARN, ok_message=msg)


def run(reg: Registry, tables, run_result=None) -> list[CheckResult]:
    out = [check_tables(tables), check_port_times(reg)]
    if run_result is not None:
        out += [check_plans(run_result.plans), check_calibration(reg, run_result.plans)]
    return out
