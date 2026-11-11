"""Checks del libro de parámetros de demanda y de sus valores."""
from __future__ import annotations

from gls.config.registry import Registry
from gls.config.scenario import Scenario

from .base import CheckResult, Status, from_issues


def check_workbook_format(reg: Registry) -> CheckResult:
    return from_issues("demanda.libro_formato", reg.load_issues, ok_message="Libro de demanda leído sin incidencias")


def check_values(reg: Registry) -> CheckResult:
    issues = []
    for p in reg.select("dem.growth."):
        if p.base is not None and p.base <= -1:
            issues.append(f"{p.id}: crecimiento ≤ −100%")
    for p in reg.select("dem.season."):
        if p.base is not None and p.base <= 0:
            issues.append(f"{p.id}: índice estacional ≤ 0")
    for p in reg.select("dem.density."):
        if p.base is not None and p.base <= 0:
            issues.append(f"{p.id}: densidad ≤ 0")
    for p in reg.select("dem.out_coef.") + reg.select("dem.int.rel."):
        if p.base is not None and p.base < 0:
            issues.append(f"{p.id}: negativo")
    for p in reg.select("dem.event."):
        k = p.id.rsplit(".", 1)[1]
        if k == "impact" and p.base <= -1:
            issues.append(f"{p.id}: impacto ≤ −100%")
        if k == "rate" and p.base < 0:
            issues.append(f"{p.id}: tasa negativa")
        if k == "duration" and p.base < 1:
            issues.append(f"{p.id}: duración < 1 mes")
    for p in reg.select("dem.mc."):
        if p.base is not None and p.base <= 0:
            issues.append(f"{p.id}: debe ser > 0")
    for k in ("residents", "visitors", "construction", "agro"):
        if f"dem.growth.{k}" not in reg:
            issues.append(f"dem.growth.{k}: falta (obligatorio para proyectar)")
    for k in ("residents", "land", "onboard", "friends"):
        if f"dem.int.rel.{k}" not in reg:
            issues.append(f"dem.int.rel.{k}: falta (obligatorio para el consumo por segmento)")
    return from_issues("demanda.valores", issues, ok_message="Valores del libro de demanda coherentes")


def check_regime(sc: Scenario, reg: Registry) -> CheckResult:
    ids = [p.id.rsplit(".", 1)[1] for p in reg.select("dem.regime.share.")]
    if sc.policy_regime != "aleatorio" and sc.policy_regime not in ids:
        return CheckResult("demanda.regimen", Status.FAIL,
                           f"Régimen '{sc.policy_regime}' no está en la hoja regimenes ({ids}) ni es 'aleatorio'")
    return from_issues("demanda.regimen", [], ok_message=f"Régimen '{sc.policy_regime}'")


def check_layers(reg: Registry, has_history: bool) -> CheckResult:
    """Avisa de las capas del Monte Carlo que están apagadas por falta de datos."""
    off = []
    if "dem.mc.dirichlet.alpha_mix" not in reg:
        off.append("Dirichlet sobre composición (sin α)")
    if "dem.mc.dirichlet.alpha_island" not in reg:
        off.append("Dirichlet sobre reparto por isla (sin α)")
    if "dem.mc.bootstrap.block_months" not in reg or not has_history:
        off.append("Block bootstrap de residuos (sin longitud de bloque o sin históricos)")
    if not reg.select("dem.event."):
        off.append("Eventos extraordinarios (hoja vacía)")
    if not reg.select("dem.season."):
        off.append("Estacionalidad (perfil plano)")
    if all(p.distribution == "fixed" for p in reg.select("dem.growth.")):
        off.append("Incertidumbre de crecimiento (todas las tasas fijas)")
    return from_issues("demanda.capas_montecarlo", off, level=Status.WARN,
                       message=f"{len(off)} capa(s) apagada(s): la dispersión del Monte Carlo está infravalorada",
                       ok_message="Todas las capas del Monte Carlo activas")


def run(sc: Scenario, reg: Registry) -> list[CheckResult]:
    hp = sc.history_path()
    return [check_workbook_format(reg), check_values(reg), check_regime(sc, reg),
            check_layers(reg, hp is not None and hp.exists())]
