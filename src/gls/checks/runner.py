"""Ejecuta todos los checks sobre un escenario: registro, escenario, cadena (1–3) y modelo (4–9)."""
from __future__ import annotations

from gls.config.scenario import Scenario

from . import chain_checks, demand_checks, model_checks, network_checks, operations_checks, registry_checks, scenario_checks
from .base import CheckResult, Status


def run_all(sc: Scenario, execute_chain: bool = True) -> list[CheckResult]:
    base = sc.base_registry()
    results = registry_checks.run(base) + [demand_checks.check_workbook_format(base)]
    if any(r.failed for r in results):
        return results + [CheckResult("cadena", Status.SKIP, "No se ejecuta: el registro tiene errores")]
    try:
        resolved = sc.resolved_registry()
    except KeyError as e:
        return results + [CheckResult("escenario.overrides", Status.FAIL, str(e))]
    results += scenario_checks.run(sc, base, resolved)
    results += demand_checks.run(sc, resolved)[1:]
    from gls.config.network_tables import load_network_tables

    tables = load_network_tables(sc.network_tables_path())
    if not execute_chain or any(r.failed for r in results):
        return results + network_checks.run(resolved, tables) + model_checks.run(resolved)
    from gls.orchestrator import run as orchestrate

    rr = orchestrate(sc)
    return results + chain_checks.run(rr) + network_checks.run(resolved, tables, rr) + operations_checks.run(resolved, rr) + model_checks.run(resolved, rr)


def has_failures(results: list[CheckResult]) -> bool:
    return any(r.failed for r in results)
