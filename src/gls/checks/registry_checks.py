"""Checks de integridad del registro de inputs (spec §4 y checks 3, 4)."""
from __future__ import annotations

from collections import defaultdict

from gls.config.registry import COLUMNS, Registry
from gls.config.vocab import (
    CAPEX_METHODS, DESTINATION_ISLANDS, DISTRIBUTIONS, DISTRIBUTIONS_NEED_RANGE, EDITABLE_BY, ID_PREFIXES,
    ISLANDS, MODULES, STATUSES, UNITS,
)

from .base import CheckResult, Status, from_issues, ok


def check_columns(reg: Registry) -> CheckResult:
    missing = [c for c in COLUMNS if c not in reg.columns]
    extra = [c for c in reg.columns if c not in COLUMNS]
    issues = [f"falta columna '{c}'" for c in missing] + [f"columna no prevista '{c}'" for c in extra]
    return from_issues("registro.columnas", issues, ok_message=f"{len(COLUMNS)} columnas del esquema")


def check_unique_ids(reg: Registry) -> CheckResult:
    dups = reg.duplicate_ids()
    empty = [f"fila {i + 2} sin id" for i, p in enumerate(reg.params) if not p.id]
    return from_issues("registro.ids_unicos", [f"id duplicado '{d}'" for d in dups] + empty,
                       ok_message=f"{len(reg)} ids únicos")


def check_source_status(reg: Registry) -> CheckResult:
    """Regla de la spec: sin source, status o editable_by, el check falla."""
    issues = []
    for p in reg.params:
        if not p.source:
            issues.append(f"{p.id}: sin source")
        if not p.status:
            issues.append(f"{p.id}: sin status")
        elif p.status not in STATUSES:
            issues.append(f"{p.id}: status '{p.status}' no válido")
        if p.year is None:
            issues.append(f"{p.id}: sin año de la fuente")
        if not p.editable_by:
            issues.append(f"{p.id}: sin editable_by")
        elif p.editable_by not in EDITABLE_BY:
            issues.append(f"{p.id}: editable_by '{p.editable_by}' no válido")
        if p.capex_method not in CAPEX_METHODS:
            issues.append(f"{p.id}: capex_method '{p.capex_method}' no válido (paramétrico/fijo/na)")
        elif p.capex_method != "na" and p.module != "costs":
            issues.append(f"{p.id}: capex_method solo aplica al módulo costs")
    return from_issues("registro.fuente_estado_gobierno", issues)


def check_method_for_estimates(reg: Registry) -> CheckResult:
    issues = [f"{p.id}: estimado sin method" for p in reg.params if p.status == "estimado" and not p.method]
    return from_issues("registro.metodo_estimados", issues, level=Status.WARN)


def check_vocab(reg: Registry) -> CheckResult:
    issues = []
    for p in reg.params:
        if p.module not in MODULES:
            issues.append(f"{p.id}: module '{p.module}' no válido")
        elif not p.id.startswith(ID_PREFIXES[p.module]):
            issues.append(f"{p.id}: el prefijo no corresponde al módulo '{p.module}'")
        if p.island not in ISLANDS:
            issues.append(f"{p.id}: island '{p.island}' no válida")
        if not p.category:
            issues.append(f"{p.id}: sin category (usar 'all')")
    return from_issues("registro.vocabulario", issues)


def check_units(reg: Registry) -> CheckResult:
    """Check 4c (nivel registro): toda cifra lleva una unidad del vocabulario común."""
    issues = [f"{p.id}: unidad '{p.unit}' fuera del vocabulario" for p in reg.params if p.unit not in UNITS]
    return from_issues("4c.unidades_registro", issues)


def check_values_and_ranges(reg: Registry) -> CheckResult:
    issues = []
    for p in reg.params:
        if p.base is None:
            issues.append(f"{p.id}: sin valor base")
            continue
        if p.distribution not in DISTRIBUTIONS:
            issues.append(f"{p.id}: distribution '{p.distribution}' no válida")
        if p.distribution in DISTRIBUTIONS_NEED_RANGE and (p.low is None or p.high is None):
            issues.append(f"{p.id}: distribución {p.distribution} sin low/high")
        if (p.low is None) != (p.high is None):
            issues.append(f"{p.id}: rango incompleto (solo low o solo high)")
        if p.low is not None and p.high is not None and not (p.low <= p.base <= p.high):
            issues.append(f"{p.id}: no se cumple low ≤ base ≤ high ({p.low} / {p.base} / {p.high})")
        if p.unit == "fraction" and not (0 <= p.base <= 1):
            issues.append(f"{p.id}: fracción fuera de [0, 1]")
        if p.unit == "percentile" and not (0 < p.base < 100):
            issues.append(f"{p.id}: percentil fuera de (0, 100)")
    return from_issues("registro.valores_y_rangos", issues)


def check_shares(reg: Registry) -> CheckResult:
    """Check 4b: cada grupo de repartos (`*.share.*`) suma 1."""
    tol = reg.get("chk.tol.shares")
    groups: dict[str, float] = defaultdict(float)
    for p in reg.params:
        if p.share_group and p.base is not None:
            groups[p.share_group] += p.base
    if not groups:
        return CheckResult("4b.repartos_suman_1", Status.SKIP, "No hay grupos de repartos")
    issues = [f"{g}: suma {s:.4f}" for g, s in groups.items() if abs(s - 1) > tol]
    return from_issues("4b.repartos_suman_1", issues, ok_message=f"{len(groups)} grupo(s) suman 1 (tol {tol})")


def check_totals_vs_islands(reg: Registry) -> CheckResult:
    """Un `<prefijo>.total` debe cuadrar con la suma de `<prefijo>.<isla>` si están todas las islas."""
    tol = reg.get("chk.tol.total_vs_islands")
    issues, checked = [], []
    for p in reg.params:
        if not p.id.endswith(".total") or p.base is None:
            continue
        prefix = p.id[: -len(".total")]
        parts = [f"{prefix}.{i}" for i in DESTINATION_ISLANDS]
        if not all(x in reg for x in parts):
            continue
        s = sum(reg.get(x) for x in parts)
        dev = abs(s - p.base) / p.base
        checked.append(p.id)
        if dev > tol:
            issues.append(f"{p.id}: total {p.base:,.0f} vs suma por isla {s:,.0f} ({dev:.2%})")
    if not checked:
        return CheckResult("registro.total_vs_islas", Status.SKIP, "Ningún total con desglose completo")
    return from_issues("registro.total_vs_islas", issues, ok_message=f"Cuadran: {', '.join(checked)} (tol {tol:.0%})")


def check_variables_grouped(reg: Registry) -> CheckResult:
    """Toda variable cae en una categoría (Demanda, Operación, CapEx, OpEx, Calibración y ajustes), un bloque y un grupo
    del diccionario (data/inputs/variable_groups.csv)."""
    from gls.config.variables import bad_categories, by_category, unclassified

    miss = [f"{m}: sin bloque ni grupo en variable_groups.csv" for m in unclassified(reg)]
    miss += [f"variable_groups.csv {b}: categoría no válida" for b in bad_categories()]
    n = by_category(reg) if not miss else None
    return from_issues("registro.variables_agrupadas", miss,
                       ok_message="Todas las variables tienen categoría, bloque y grupo"
                       + (": " + ", ".join(f"{k} {v}" for k, v in n.items()) if n is not None else ""))


ALL = (
    check_columns, check_unique_ids, check_source_status, check_method_for_estimates,
    check_vocab, check_units, check_values_and_ranges, check_shares, check_totals_vs_islands, check_variables_grouped,
)


def run(reg: Registry) -> list[CheckResult]:
    out = []
    for fn in ALL:
        try:
            out.append(fn(reg))
        except (KeyError, ValueError) as e:  # p. ej. falta la tolerancia en el registro
            out.append(CheckResult(fn.__name__, Status.FAIL, f"No se pudo ejecutar: {e}"))
    return out
