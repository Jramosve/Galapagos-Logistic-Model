"""Checks del escenario: overrides, gobierno de percentiles y decisiones abiertas."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.config.scenario import PERCENTILE_PARAMS, Scenario
from gls.config.vocab import ALTERNATIVES

from .base import CheckResult, Status, from_issues


def check_overrides(sc: Scenario, base: Registry) -> CheckResult:
    issues, warns = [], []
    for pid, v in sc.overrides.items():
        if pid not in base:
            issues.append(f"{pid}: no existe en el registro")
            continue
        p = base.param(pid)
        if p.editable_by != "cliente":
            warns.append(f"{pid}: input ALG bloqueado (editable_by={p.editable_by}); override solo para sensibilidad interna")
        if p.low is not None and p.high is not None and not (p.low <= v <= p.high):
            warns.append(f"{pid}: override {v} fuera del rango [{p.low}; {p.high}]")
    if issues:
        return CheckResult("escenario.overrides", Status.FAIL, "Overrides no válidos", issues + warns)
    return from_issues("escenario.overrides", warns, level=Status.WARN, ok_message=f"{len(sc.overrides)} override(s) válidos")


def check_percentiles(sc: Scenario, reg: Registry) -> CheckResult:
    issues = []
    for f, pid in PERCENTILE_PARAMS.items():
        v = getattr(sc.percentiles, f)
        p = reg.param(pid)
        if not (p.low <= v <= p.high):
            issues.append(f"{f} = P{v:g} fuera del rango gobernado P{p.low:g}–P{p.high:g} ({pid})")
    pc = sc.percentiles
    if not (pc.lenders < pc.base_case < pc.capacity):
        issues.append("Debe cumplirse P_financiadores < P_base < P_capacidad")
    return from_issues("escenario.percentiles", issues)


def check_alternatives(sc: Scenario) -> CheckResult:
    """Cada alternativa es una configuración predefinida (alternatives.csv) o propia del escenario,
    completa, con familia A–D y compatible."""
    from gls.config.network_tables import load_network_tables
    from gls.network.engine import complete, evaluate

    tables = load_network_tables(sc.network_tables_path())
    t_issues = tables.validate()
    if t_issues:
        return CheckResult("escenario.alternativas", Status.FAIL, "Tablas de red no válidas", t_issues)
    issues, warns = [], []
    if not sc.alternatives or len(set(sc.alternatives)) != len(sc.alternatives):
        issues.append(f"Lista de alternativas vacía o con duplicados: {sc.alternatives}")
    for a in sc.alternatives:
        if a not in tables.preset_ids and a not in sc.network_configs:
            issues.append(f"{a}: no está en alternatives.csv ni en network_configs del escenario")
            continue
        try:
            cfg = sc.network_config(a, tables)
        except KeyError as e:
            issues.append(f"{a}: {e}")
            continue
        fam = (cfg or {}).get("family", tables.preset_family(a) if cfg is None else None)
        if fam not in ALTERNATIVES:
            issues.append(f"{a}: familia '{fam}' no válida (A–D)")
        cfg = {k: v for k, v in (cfg or tables.preset(a)).items() if k != "family"}
        _, miss = complete(tables, cfg)
        if miss:
            issues += [f"{a}: {m}" for m in miss]
            continue
        ev = evaluate(tables, cfg)
        if not ev.feasible:
            issues += [f"{a} inviable: {v}" for v in ev.violations]
        if ev.redundant:
            warns.append(f"{a}: inversiones sin uso ({', '.join(ev.redundant)})")
    if issues:
        return CheckResult("escenario.alternativas", Status.FAIL, "Alternativas no válidas", issues + warns)
    return from_issues("escenario.alternativas", warns, level=Status.WARN,
                       ok_message=f"Alternativas {', '.join(sc.alternatives)}")


def check_open_decisions(sc: Scenario, reg: Registry) -> CheckResult:
    """Decisiones abiertas de la spec v0.2 §9 que afectan a los resultados."""
    warns = []
    if sc.perimeter is None:
        warns.append("Perímetro APP sin definir (concesionario frente a OPG: MIT y D&O)")
    for pid in ("fin.horizon.start_year", "fin.horizon.years"):
        if reg.param(pid).status == "supuesto":
            warns.append(f"{pid} = {reg.get(pid):g} es un supuesto por defecto (D&O: plazo de la concesión)")
    if "pesaje" in reg.param("dem.cargo.in.2025.total").pending_request.lower():
        warns.append("Base de pesaje (neto/bruto) de la carga base pendiente")
    if any(p.status == "supuesto" for p in reg.select("dem.cargo.island.share.")):
        warns.append("Reparto de la carga por isla provisional (input pendiente de incorporar)")
    return from_issues("escenario.decisiones_abiertas", warns, level=Status.WARN,
                       message=f"{len(warns)} decisión(es) abierta(s)")


def run(sc: Scenario, base: Registry, resolved: Registry) -> list[CheckResult]:
    return [check_overrides(sc, base), check_percentiles(sc, resolved), check_alternatives(sc),
            check_open_decisions(sc, resolved)]
