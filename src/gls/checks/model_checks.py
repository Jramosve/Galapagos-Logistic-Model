"""Checks de coherencia del modelo (spec v0.2 §7: 4a, 5–9).

Funciones puras sobre los contratos. Lo que aún no tiene dato (NaN o bloque
en stub sin cantidades) da SKIP, nunca PASS. Las tolerancias se leen del registro.
"""
from __future__ import annotations

import numpy as np

from gls.config.registry import Registry
from gls.config.vocab import DESTINATION_ISLANDS

from .base import CheckResult, Status, ok


def _skip(name, what):
    return CheckResult(name, Status.SKIP, f"Pendiente: {what}")


def check_mass_balance(reg: Registry, inflow=None, consumption=None, outflow=None, stock_delta=None) -> CheckResult:
    """Check 4a: entradas − consumo − salidas ≈ Δstock, por isla (arrays alineados)."""
    name = "4a.balance_de_masas"
    if inflow is None or any(x is None for x in (consumption, outflow, stock_delta)):
        return _skip(name, "salidas y consumo de B1 (coeficientes de retorno)")
    arrs = [np.asarray(x, float) for x in (inflow, consumption, outflow, stock_delta)]
    if not all(np.isfinite(a).all() for a in arrs):
        return _skip(name, "salidas o consumo en NaN")
    tol = reg.get("chk.tol.mass_balance")
    inflow, consumption, outflow, stock_delta = arrs
    rel = np.abs(inflow - consumption - outflow - stock_delta) / np.where(inflow > 0, inflow, 1.0)
    worst = float(rel.max()) if rel.size else 0.0
    if worst > tol:
        return CheckResult(name, Status.FAIL, f"Residuo relativo máximo {worst:.2%} > {tol:.0%}")
    return ok(name, f"Residuo relativo máximo {worst:.2%}")


def check_calibration(reg: Registry, by_island: dict[str, float] | None = None,
                      by_category: dict[str, float] | None = None, stub: bool = False) -> CheckResult:
    """Check 5: el modelo reproduce la carga de 2025 por isla y categoría dentro de la tolerancia."""
    name = "5.calibracion_ano_base"
    if by_island is None:
        return _skip(name, "carga modelizada del año base")
    tol = reg.get("chk.tol.calibration")
    total = reg.get("dem.cargo.in.2025.total")
    issues = []
    for i in DESTINATION_ISLANDS:
        tgt, m = total * reg.get(f"dem.cargo.island.share.{i}"), by_island.get(i, float("nan"))
        if not np.isfinite(m) or abs(m - tgt) / tgt > tol:
            issues.append(f"{i}: modelo {m:,.0f} t frente a {tgt:,.0f} t")
    mix = reg.select("dem.cargo.mix.share.") or reg.select("dem.cargo.mix2019.share.")
    for p in mix:
        tgt, m = total * p.base, (by_category or {}).get(p.category, float("nan"))
        if not np.isfinite(m) or abs(m - tgt) / tgt > tol:
            issues.append(f"{p.category}: modelo {m:,.0f} t frente a {tgt:,.0f} t")
    if issues:
        return CheckResult(name, Status.FAIL, f"{len(issues)} desviación(es) > {tol:.0%}", issues)
    note = " (por construcción: B1 en stub)" if stub else " (media de las simulaciones)"
    return ok(name, f"Isla y categoría dentro de ±{tol:.0%}{note}")


def check_capacity(design_t: dict[str, float] | None = None, capacity_t: dict[str, float] | None = None) -> CheckResult:
    """Check 6: capacidad de diseño ≥ demanda al percentil de capacidad."""
    name = "6.capacidad_vs_demanda_diseno"
    if not capacity_t or not all(np.isfinite(v) for v in capacity_t.values()):
        return _skip(name, "capacidad ofrecida (B2/B3)")
    short = [i for i, d in (design_t or {}).items() if capacity_t.get(i, 0) < d]
    if short:
        return CheckResult(name, Status.WARN, f"Capacidad < demanda de diseño en {', '.join(short)}")
    return ok(name, "Capacidad ≥ demanda de diseño en todas las islas")


def check_capex_double_count(df=None) -> CheckResult:
    """Check 7: ninguna partida tiene a la vez CapEx paramétrico y fijo."""
    name = "7.capex_sin_doble_computo"
    if df is None or len(df) == 0:
        return _skip(name, "partidas de CapEx (B4)")
    capex = df[df["kind"] == "capex"]
    key = ["item", "site"] if "site" in capex.columns else ["item"]
    both = capex.groupby(key)["capex_method"].apply(lambda s: {"paramétrico", "fijo"} <= set(s))
    dup = list(both[both].index)
    if dup:
        return CheckResult(name, Status.FAIL, "Partidas con CapEx paramétrico y fijo", dup)
    return ok(name, "Sin solapamiento paramétrico–fijo")


def check_sources_uses(reg: Registry, sources=None, uses=None) -> CheckResult:
    """Check 8a: fuentes = usos de financiación."""
    name = "8a.fuentes_igual_usos"
    if sources is None or not np.isfinite(np.asarray(sources, float)).all():
        return _skip(name, "B5 (fuentes y usos)")
    tol = reg.get("chk.tol.sources_uses")
    s, u = np.asarray(sources, float), np.asarray(uses, float)
    dev = float(np.max(np.abs(s - u) / np.maximum(np.abs(u), 1e-12)))
    if dev > tol:
        return CheckResult(name, Status.FAIL, f"Fuentes ≠ usos (desviación máxima {dev:.3%})")
    return ok(name, "Fuentes = usos")


def check_dscr(reg: Registry, dscr=None) -> CheckResult:
    """Check 8b: DSCR mínimo frente al covenant `fin.dscr.covenant`."""
    name = "8b.dscr_vs_covenant"
    if dscr is None or not np.isfinite(np.asarray(dscr, float)).all():
        return _skip(name, "B5 (DSCR)")
    if "fin.dscr.covenant" not in reg:
        return _skip(name, "parámetro fin.dscr.covenant en el registro")
    cov, m = reg.get("fin.dscr.covenant"), float(np.min(dscr))
    if m < cov:
        return CheckResult(name, Status.FAIL, f"DSCR mínimo {m:.2f} < covenant {cov:.2f}")
    return ok(name, f"DSCR mínimo {m:.2f} ≥ {cov:.2f}")


def scenario_growth(reg: Registry, horizon: int = 10) -> float | None:
    """Crecimiento agregado del caso base del escenario en los primeros `horizon` años.

    Residentes: senda (input 1) o dem.growth.residents. Visitantes: dem.vis.* (input 2,
    con la moda de g0) o dem.growth.visitors. Ponderado por driver y por peso en la
    población equivalente del año base.
    """
    from gls.config.categories import load_categories

    base = int(reg.get("dem.base_year"))
    if reg.select("dem.path.residents."):
        y1 = base + horizon
        if f"dem.path.residents.{y1}" not in reg:
            return None
        g_res = (reg.get(f"dem.path.residents.{y1}") / reg.get(f"dem.path.residents.{base}")) ** (1 / horizon) - 1
    elif "dem.growth.residents" in reg:
        g_res = reg.get("dem.growth.residents")
    else:
        return None
    if reg.select("dem.vis."):
        return None  # turistas ligados al PIB: el check 9 usa el crecimiento simulado
    if "dem.growth.visitors" in reg:
        g_vis = reg.get("dem.growth.visitors")
    else:
        return None
    if not all(f"dem.growth.{k}" in reg for k in ("construction", "agro")):
        return None
    drivers = load_categories()
    mix = reg.select("dem.cargo.mix.share.") or reg.select("dem.cargo.mix2019.share.")
    w = {"consumo": 0.0, "construccion": 0.0, "agropecuario": 0.0}
    for p in mix:
        w[drivers[p.category]["driver"]] += p.base
    rel = {k: reg.get(f"dem.int.rel.{k}") if f"dem.int.rel.{k}" in reg else 1.0 for k in ("residents", "land", "onboard", "friends")}
    shares = {p.id.rsplit(".", 1)[1]: p.base for p in reg.select("dem.visitors.lodging.share.")}
    R = reg.get("dem.pop.res.total") * rel["residents"]
    V = reg.get("dem.visitors.total.2025") * reg.get("dem.visitors.stay_nights") / 365 * sum(
        shares.get(k, 0) * rel[k] for k in ("land", "onboard", "friends"))
    g_cons = (R * g_res + V * g_vis) / (R + V)
    g_int = reg.get("dem.growth.intensity") if "dem.growth.intensity" in reg else 0.0
    g_cons = (1 + g_cons) * (1 + g_int) - 1
    return w["consumo"] * g_cons + w["construccion"] * reg.get("dem.growth.construction") + w["agropecuario"] * reg.get("dem.growth.agro")


def check_implied_growth(reg: Registry, model_growth: float | None = None) -> CheckResult:
    """Check 9: tasa implícita 2019–2025 frente a la hipótesis de crecimiento del escenario."""
    name = "9.crecimiento_implicito_2019_2025"
    years = int(reg.get("dem.base_year")) - 2019
    if "dem.cargo.in.2019.total_sptmf" in reg and "SPTMF" in reg.param("dem.cargo.in.2025.total").source:
        t19, t25 = reg.get("dem.cargo.in.2019.total_sptmf"), reg.get("dem.cargo.in.2025.total")
        src, caveat = "SPTMF", "Misma fuente en los dos años (SPTMF); base de pesaje desconocida pero homogénea"
    else:
        t19, t25 = reg.get("dem.cargo.in.2019.total_oim"), reg.get("dem.cargo.in.2025.total")
        src, caveat = "OIM/propuesta", "Comparación sesgada si 2019 es neto y 2025 bruto (base de pesaje pendiente)"
    g = (t25 / t19) ** (1 / years) - 1
    msg = f"Histórico 2019–2025 ({src}): {g:.1%} anual ({t25 / t19 - 1:.0%} acumulado)"
    msg_h = "escenario, primeros 10 años"
    h = model_growth if model_growth is not None else scenario_growth(reg)
    if model_growth is not None:
        msg_h = "modelo (media de las simulaciones), 2025–2035"
    if h is None:
        return CheckResult(name, Status.WARN, msg + "; sin hipótesis de crecimiento en el escenario", [caveat])
    tol = reg.get("chk.tol.growth")
    status = Status.PASS if abs(h - g) <= tol else Status.WARN
    return CheckResult(name, status, msg + f"; {msg_h}: {h:.1%} anual (tol ±{tol:.0%})",
                       [] if status is Status.PASS else [f"Diferencia de {abs(h - g):.1%} puntos: justificar la ruptura de tendencia", caveat])


def check_cost_coverage(cf=None) -> CheckResult:
    """Check B4.cobertura: líneas de coste con coste unitario y cantidad. Las pendientes quedan en NaN (nunca cero)."""
    name = "B4.cobertura"
    if cf is None or cf.stub or len(cf.lines) == 0:
        return _skip(name, "líneas de coste (B4)")
    pend = cf.lines[cf.lines["status"] == "pendiente"]
    if len(pend) == 0:
        return ok(name, f"{len(cf.lines)} líneas con coste")
    return CheckResult(name, Status.WARN, f"{len(pend)} de {len(cf.lines)} líneas pendientes: los totales quedan en NaN",
                       sorted({p.split(',')[0] for p in pend["pending"]})[:10])


def check_cost_structure(cf=None) -> CheckResult:
    """Check B4.estructura: un solo margen (tramo general) sobre los servicios propios (Javi 17/12/2026), overheads por sociedad
    y CapEx sin transferencias."""
    name = "B4.estructura"
    if cf is None or cf.stub or len(cf.lines) == 0:
        return _skip(name, "líneas de coste (B4)")
    L = cf.lines
    issues = []
    marg = L[L["qty_key"] == "margin"]
    if len(marg) > 1 or (marg["tramo"] != "general").any():
        issues.append("El margen debe ser una sola línea (tramo general)")
    if ((L["partida"] == "Overheads") & (L["tramo"] != "sociedad")).any():
        issues.append("Overheads asignados a un tramo en vez de a la sociedad")
    if ((L["kind"] == "capex") & (L["naturaleza"] == "transferencia")).any():
        issues.append("CapEx marcado como transferencia")
    if issues:
        return CheckResult(name, Status.FAIL, "Estructura de costes incoherente", issues)
    n_tr = int((L["naturaleza"] == "transferencia").sum())
    return ok(name, f"Un solo margen, sobre los servicios propios; overheads por sociedad; {n_tr} transferencias fuera de la lente de sistema")


def run(reg: Registry, run_result=None) -> list[CheckResult]:
    if run_result is None:
        return [check_mass_balance(reg), check_calibration(reg), check_capacity(), check_capex_double_count(),
                check_cost_coverage(), check_cost_structure(),
                check_sources_uses(reg), check_dscr(reg), check_implied_growth(reg)]
    d = run_result.demand
    t = d.fields["t"]
    base = t.sel(direction="in")[:, 0]                    # [sim, month, island, category] año base
    mean = np.nanmean(np.nansum(base, axis=1), axis=0)    # [island, category]
    by_island = dict(zip(t.coords["island"], mean.sum(axis=1)))
    by_cat = dict(zip(t.coords["category"], mean.sum(axis=0)))
    out = [check_mass_balance(reg), check_calibration(reg, by_island, by_cat, stub=d.stub)]
    for a in run_result.plans:
        des, fin = run_result.designs[a], run_result.fin[a]
        out += [
            _tag(check_capacity(des.design_demand_t_year, None), a),
            _tag(check_capex_double_count(run_result.costs[a].lines), a),
            _tag(check_cost_coverage(run_result.costs[a]), a),
            _tag(check_cost_structure(run_result.costs[a]), a),
            _tag(check_sources_uses(reg, fin.fields["sources_usd"].values, fin.fields["uses_usd"].values), a),
            _tag(check_dscr(reg, fin.fields["dscr_min"].values), a),
        ]
    ann = np.nansum(t.sel(direction="in"), axis=(2, 3, 4)).mean(axis=0)   # [year]
    yrs = t.coords["year"]
    k = min(10, len(yrs) - 1)
    out.append(check_implied_growth(reg, (ann[k] / ann[0]) ** (1 / k) - 1 if k > 0 else None))
    return _collapse(out)


def _tag(r: CheckResult, alt: str) -> CheckResult:
    r.check = f"{r.check}[{alt}]"
    return r


def _collapse(results: list[CheckResult]) -> list[CheckResult]:
    """Agrupa los resultados por alternativa cuando todos coinciden (salida más legible)."""
    groups: dict[str, list[CheckResult]] = {}
    for r in results:
        groups.setdefault(r.check.split("[")[0], []).append(r)
    out = []
    for k, rs in groups.items():
        if len(rs) > 1 and len({(r.status, r.message) for r in rs}) == 1:
            alts = ",".join(r.check.split("[")[1].rstrip("]") for r in rs)
            out.append(CheckResult(f"{k}[{alts}]", rs[0].status, rs[0].message, rs[0].items))
        else:
            out += rs
    return out
