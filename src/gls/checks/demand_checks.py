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
    for k in ("construction", "agro"):
        if f"dem.growth.{k}" not in reg:
            issues.append(f"dem.growth.{k}: falta (obligatorio para proyectar)")
    has_path = bool(reg.select("dem.path.residents."))
    if has_path and "dem.growth.residents" in reg:
        issues.append("Residentes definidos dos veces: senda (dem.path.residents.*) y dem.growth.residents")
    if not has_path and "dem.growth.residents" not in reg:
        issues.append("Residentes sin proyección: falta la senda o dem.growth.residents")
    return from_issues("demanda.valores", issues, ok_message="Valores del libro de demanda coherentes")


def check_paths(reg: Registry) -> CheckResult:
    """Sendas: cubren el horizonte, son positivas y la de residentes empieza en dem.pop.res.total."""
    drivers = sorted({p.id.split(".")[2] for p in reg.select("dem.path.")})
    if not drivers:
        return CheckResult("demanda.sendas", Status.SKIP, "Sin sendas en el libro")
    base = int(reg.get("dem.base_year"))
    end = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
    issues = []
    for d in drivers:
        rate = reg.select(f"dem.path.{d}.")[0].unit == "1/year"   # las tasas empiezan el año siguiente al base
        miss = [y for y in range(base + rate, end + 1) if f"dem.path.{d}.{y}" not in reg]
        if miss:
            issues.append(f"{d}: faltan años {miss[0]}–{miss[-1]} ({len(miss)})")
        if any(p.base is not None and p.base <= 0 for p in reg.select(f"dem.path.{d}.")):
            issues.append(f"{d}: valores ≤ 0")
    if "residents" in drivers and f"dem.path.residents.{base}" in reg:
        a, b = reg.get(f"dem.path.residents.{base}"), reg.get("dem.pop.res.total")
        if abs(a - b) / b > reg.get("chk.tol.total_vs_islands"):
            issues.append(f"Senda de residentes {base} = {a:,.0f} ≠ dem.pop.res.total = {b:,.0f}")
    return from_issues("demanda.sendas", issues, ok_message=f"Sendas completas {base}–{end}: {', '.join(drivers)}")


def check_tourism(sc: Scenario, reg: Registry) -> CheckResult:
    """Input 2: el escenario de turistas está completo (o hay tasa constante de compatibilidad)."""
    name = "demanda.turistas"
    pre = f"dem.vis.{sc.tourism_scenario}."
    if not reg.select(pre):
        if "dem.growth.visitors" in reg:
            return from_issues(name, [], ok_message="Turistas con tasa constante (dem.growth.visitors)")
        return CheckResult(name, Status.FAIL, f"Escenario de turistas '{sc.tourism_scenario}' sin parámetros ({pre}*)")
    issues = []
    if pre + "gdp_elast" not in reg:
        issues.append(f"falta {pre}gdp_elast")
    if pre + "target_elast" in reg:
        issues += [f"falta {k}" for k in ("dem.vis.target_growth", "dem.vis.target_until") if k not in reg]
    if not reg.select("dem.path.gdp_growth."):
        issues.append("falta la senda del PIB (dem.path.gdp_growth)")
    if "dem.growth.visitors" in reg:
        issues.append("Turistas definidos dos veces: dem.vis.<escenario>.* y dem.growth.visitors")
    msg = f"Escenario de turistas '{sc.tourism_scenario}'" + (" con objetivo nacional" if pre + "target_elast" in reg else "")
    return from_issues(name, issues, ok_message=msg)


def check_regime(sc: Scenario, reg: Registry) -> CheckResult:
    ids = [p.id.rsplit(".", 1)[1] for p in reg.select("dem.regime.share.")]
    if sc.policy_regime != "aleatorio" and sc.policy_regime not in ids:
        return CheckResult("demanda.regimen", Status.FAIL,
                           f"Régimen '{sc.policy_regime}' no está en la hoja regimenes ({ids}) ni es 'aleatorio'")
    return from_issues("demanda.regimen", [], ok_message=f"Régimen '{sc.policy_regime}'")


def check_intensity_driver(sc: Scenario, reg: Registry) -> CheckResult:
    name = "demanda.intensidad"
    if sc.intensity_driver == "fixed":
        g = reg.get("dem.growth.intensity") if "dem.growth.intensity" in reg else None
        sd = f"; ruido de nivel σ {reg.get('dem.int.sigma_level'):.1%}" if "dem.int.sigma_level" in reg else ""
        return from_issues(name, [], ok_message=(f"Consumo por habitante con tendencia fija de {g:.1%}/año{sd}" if g is not None
                                                 else "Sin tendencia de intensidad"))
    issues = [f"falta {k}" for k in ("dem.int.gdp.slope", "dem.int.gdp.intercept") if k not in reg]
    base = int(reg.get("dem.base_year"))
    end = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
    miss = [y for y in range(base + 1, end + 1) if f"dem.path.gdp_growth.{y}" not in reg]
    if miss:
        issues.append(f"senda dem.path.gdp_growth incompleta: faltan {len(miss)} años ({miss[0]}–{miss[-1]}); fuente: BCE/FMI")
    if issues:
        return CheckResult(name, Status.FAIL, "Escenario con intensidad ligada al PIB sin inputs completos", issues)
    return CheckResult(name, Status.WARN, "Consumo por habitante ligado al PIB (regresión ALG 2016–2025 sin 2024; n = 9; R² 0,62)",
                       ["R² muy dependiente de 2020 (0,18 sin la COVID); pendiente ± 0,48",
                        f"Constante {reg.get('dem.int.gdp.intercept'):+.2%}: el consumo por habitante cae si el PIB crece menos del "
                        f"{-reg.get('dem.int.gdp.intercept') / reg.get('dem.int.gdp.slope'):.2%}"])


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
    if all(p.distribution == "fixed" for p in reg.select("dem.growth.") + reg.select("dem.vis.")):
        off.append("Incertidumbre de crecimiento (todas las tasas fijas)")
    return from_issues("demanda.capas_montecarlo", off, level=Status.WARN,
                       message=f"{len(off)} capa(s) apagada(s): la dispersión del Monte Carlo está infravalorada",
                       ok_message="Todas las capas del Monte Carlo activas")


def run(sc: Scenario, reg: Registry) -> list[CheckResult]:
    hp = sc.history_path()
    return [check_workbook_format(reg), check_values(reg), check_paths(reg), check_regime(sc, reg),
            check_intensity_driver(sc, reg), check_tourism(sc, reg),
            check_layers(reg, hp is not None and hp.exists())]
