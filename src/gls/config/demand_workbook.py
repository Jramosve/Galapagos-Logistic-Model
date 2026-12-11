"""Libro Excel de parámetros de demanda (`data/inputs/demand_parameters.xlsx`).

Es la interfaz de edición de los parámetros de B1. Cada valor se convierte en un
`Param` con los mismos metadatos que el registro (fuente, año, estado,
editable_by) y se fusiona con `input_registry.csv` al cargar el escenario. Un id
no puede estar definido en los dos sitios (check de ids únicos).

Hojas:
- `parametros`: formato largo, una fila por parámetro escalar (crecimientos,
  intensidad relativa por segmento, perillas del Monte Carlo).
- `estacionalidad`: categoría × 12 meses (índice; se normaliza a media 1).
- `islas`: reparto de cada categoría entre islas (suma 1 por fila).
- `categorias`: densidad (t/m³) y coeficiente de salidas por categoría.
- `regimenes`: regímenes de política de visitantes (probabilidad, techo, año).
- `eventos`: eventos extraordinarios (tasa de Poisson, duración, impacto).
- `sendas` (opcional): sendas anuales de drivers (p. ej. `residents`, input 1),
  una columna por driver y una fila por año; `sendas_meta` lleva la unidad y los
  metadatos de cada columna. Se convierten en `dem.path.<driver>.<año>`.

Una celda vacía significa "sin dato": el parámetro no se crea y la capa
correspondiente del modelo se desactiva con advertencia. Nunca se rellena.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from .paths import INPUTS_DIR
from .registry import Param
from .vocab import DESTINATION_ISLANDS

WORKBOOK_PATH = INPUTS_DIR / "demand_parameters.xlsx"
META = ["source", "year", "status", "method", "editable_by", "notes"]
MONTHS = [f"m{m:02d}" for m in range(1, 13)]
EVENT_GROUPS = ("consumo", "visitantes", "construccion", "agropecuario", "all")


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())


def _meta(row) -> dict:
    out = {k: ("" if _blank(row.get(k)) else row.get(k)) for k in META}
    out["updated"] = ""
    return out


def _param(pid, name, unit, base, row, island="all", category="all", **kw) -> Param:
    return Param(id=pid, module="demand", name=name, unit=unit, island=island, category=category,
                 base=base, distribution=kw.pop("distribution", "fixed"), capex_method="na", **_meta(row), **kw)


def load_demand_workbook(path: Path | str = WORKBOOK_PATH) -> tuple[list[Param], list[str]]:
    """Devuelve (parámetros, incidencias de formato). No inventa valores para celdas vacías."""
    path = Path(path)
    sheets = pd.read_excel(path, sheet_name=None, dtype=object)
    params: list[Param] = []
    issues: list[str] = []
    missing = [s for s in ("parametros", "estacionalidad", "islas", "categorias", "regimenes", "eventos") if s not in sheets]
    if missing:
        return [], [f"{path.name}: faltan hojas {missing}"]

    for _, r in sheets["parametros"].iterrows():
        if _blank(r.get("id")) or _blank(r.get("base")):
            continue
        params.append(Param(id=str(r["id"]).strip(), module="demand",
                            name="" if _blank(r.get("name")) else r["name"],
                            description="" if _blank(r.get("description")) else r["description"],
                            unit="" if _blank(r.get("unit")) else r["unit"],
                            island="all" if _blank(r.get("island")) else r["island"],
                            category="all" if _blank(r.get("category")) else r["category"],
                            base=r["base"], low=None if _blank(r.get("low")) else r["low"],
                            high=None if _blank(r.get("high")) else r["high"],
                            distribution="fixed" if _blank(r.get("distribution")) else r["distribution"],
                            capex_method="na", **_meta(r)))

    for _, r in sheets["estacionalidad"].iterrows():
        cat = r.get("category")
        vals = [r.get(m) for m in MONTHS]
        if _blank(cat) or all(_blank(v) for v in vals):
            continue
        if any(_blank(v) for v in vals):
            issues.append(f"estacionalidad/{cat}: faltan meses (rellenar los 12 o ninguno)")
            continue
        for m, v in zip(MONTHS, vals):
            params.append(_param(f"dem.season.{cat}.{m}", f"Estacionalidad {cat} {m}", "ratio", v, r, category=cat))

    for _, r in sheets["islas"].iterrows():
        cat = r.get("category")
        vals = [r.get(i) for i in DESTINATION_ISLANDS]
        if _blank(cat) or all(_blank(v) for v in vals):
            continue
        if any(_blank(v) for v in vals):
            issues.append(f"islas/{cat}: faltan islas (rellenar las 4 o ninguna; 0 si no aplica)")
            continue
        for i, v in zip(DESTINATION_ISLANDS, vals):
            params.append(_param(f"dem.island_split.{cat}.share.{i}", f"Reparto {cat} — {i}", "fraction", v, r,
                                 island=i, category=cat))

    for _, r in sheets["categorias"].iterrows():
        cat = r.get("category")
        if _blank(cat):
            continue
        if not _blank(r.get("density_t_m3")):
            params.append(_param(f"dem.density.{cat}", f"Densidad {cat}", "t/m3", r["density_t_m3"], r, category=cat))
        if not _blank(r.get("out_coef")):
            params.append(_param(f"dem.out_coef.{cat}", f"Coeficiente de salidas {cat}", "ratio", r["out_coef"], r,
                                 category=cat))

    for _, r in sheets["regimenes"].iterrows():
        rid = r.get("id")
        if _blank(rid):
            continue
        if _blank(r.get("probability")):
            issues.append(f"regimenes/{rid}: sin probabilidad")
            continue
        params.append(_param(f"dem.regime.share.{rid}", f"Probabilidad del régimen {rid}", "fraction", r["probability"], r))
        if not _blank(r.get("visitor_cap")):
            params.append(_param(f"dem.regime.{rid}.visitor_cap", f"Techo de visitantes {rid}", "visitors/year",
                                 r["visitor_cap"], r))
            if _blank(r.get("start_year")):
                issues.append(f"regimenes/{rid}: techo sin año de inicio")
            else:
                params.append(_param(f"dem.regime.{rid}.start_year", f"Inicio del régimen {rid}", "year", r["start_year"], r))

    if "sendas" in sheets:
        meta = sheets.get("sendas_meta", pd.DataFrame(columns=["driver", "unit", *META]))
        meta = {str(m["driver"]).strip(): m for _, m in meta.iterrows() if not _blank(m.get("driver"))}
        sd = sheets["sendas"]
        for drv in [c for c in sd.columns if c != "year"]:
            vals = sd[["year", drv]].dropna()
            if vals.empty:
                continue
            if drv not in meta:
                issues.append(f"sendas/{drv}: sin fila en sendas_meta (unidad y fuente)")
                continue
            m = meta[drv]
            for y, v in zip(vals["year"], vals[drv]):
                params.append(_param(f"dem.path.{drv}.{int(y)}", f"Senda {drv} {int(y)}",
                                     "" if _blank(m.get("unit")) else m["unit"], v, m))

    for _, r in sheets["eventos"].iterrows():
        eid = r.get("id")
        if _blank(eid):
            continue
        need = ("group", "rate_per_year", "duration_months", "impact")
        if any(_blank(r.get(k)) for k in need):
            issues.append(f"eventos/{eid}: faltan campos {[k for k in need if _blank(r.get(k))]}")
            continue
        g = str(r["group"]).strip()
        if g not in EVENT_GROUPS:
            issues.append(f"eventos/{eid}: grupo '{g}' no válido {EVENT_GROUPS}")
            continue
        params += [
            _param(f"dem.event.{eid}.rate", f"Tasa del evento {eid}", "events/year", r["rate_per_year"], r, category=g),
            _param(f"dem.event.{eid}.duration", f"Duración del evento {eid}", "months", r["duration_months"], r, category=g),
            _param(f"dem.event.{eid}.impact", f"Impacto del evento {eid}", "ratio", r["impact"], r, category=g),
        ]
        if not _blank(r.get("start_year")):
            params.append(_param(f"dem.event.{eid}.start_year", f"Primer año del evento {eid}", "year", r["start_year"], r,
                                 category=g))
    return params, issues


# --------------------------------------------------------------------------- plantilla
def _meta_cols(source="", year="", status="", method="", editable_by="", notes=""):
    return dict(source=source, year=year, status=status, method=method, editable_by=editable_by, notes=notes)


NEUTRAL = dict(source="Valor neutro provisional (acta 26/10/2026: demanda plana)", year=2026, status="supuesto",
               editable_by="cliente", notes="Sustituir por la hipótesis del escenario")
EQUAL = dict(source="Supuesto ALG (05/11/2026)", year=2026, status="supuesto", editable_by="ALG",
             notes="Igual consumo por habitante equivalente hasta tener datos por segmento")


def build_template(path: Path | str = WORKBOOK_PATH, categories: list[str] | None = None, force: bool = False) -> Path:
    from .categories import load_categories

    path = Path(path)
    if path.exists() and not force:
        raise FileExistsError(f"{path} ya existe: no se sobrescribe (usar force=True)")
    cats = categories or list(load_categories())
    P = ["id", "name", "description", "unit", "island", "category", "base", "low", "high", "distribution"]
    rows = [
        ("dem.growth.residents", "Crecimiento de residentes", "Tasa anual de crecimiento de la población residente", "1/year", 0, NEUTRAL),
        ("dem.growth.visitors", "Crecimiento de visitantes", "Tasa anual de crecimiento de llegadas de visitantes (antes del techo)", "1/year", 0, NEUTRAL),
        ("dem.growth.construction", "Crecimiento del índice de construcción", "Tasa anual del indicador adelantado de construcción", "1/year", 0, NEUTRAL),
        ("dem.growth.agro", "Crecimiento del índice agropecuario", "Tasa anual del driver de balanceado", "1/year", 0, NEUTRAL),
        ("dem.int.rel.residents", "Intensidad relativa — residentes", "Consumo por habitante equivalente relativo al residente", "ratio", 1, EQUAL),
        ("dem.int.rel.land", "Intensidad relativa — visitante en tierra", "Consumo por noche relativo al residente", "ratio", 1, EQUAL),
        ("dem.int.rel.onboard", "Intensidad relativa — visitante a bordo", "Consumo por noche relativo al residente", "ratio", 1, EQUAL),
        ("dem.int.rel.friends", "Intensidad relativa — casas de familiares", "Consumo por noche relativo al residente", "ratio", 1, EQUAL),
        ("dem.mc.dirichlet.alpha_mix", "Concentración Dirichlet — composición", "Vacío = desactivado. Se estima con los históricos", "ratio", None, {}),
        ("dem.mc.dirichlet.alpha_island", "Concentración Dirichlet — reparto por isla", "Vacío = desactivado. Se estima con los históricos", "ratio", None, {}),
        ("dem.mc.bootstrap.block_months", "Longitud de bloque del bootstrap", "Vacío = desactivado. Requiere históricos mensuales", "months", None, {}),
    ]
    parametros = pd.DataFrame([{**dict(zip(P, (i, n, d, u, "all", "all", b, None, None, "fixed"))), **_meta_cols(**m)}
                               for i, n, d, u, b, m in rows])
    est = pd.DataFrame([{"category": c, **{m: None for m in MONTHS}, **_meta_cols()} for c in cats])
    isl = pd.DataFrame([{"category": c, **{i: None for i in DESTINATION_ISLANDS}, **_meta_cols()} for c in cats])
    cat = pd.DataFrame([{"category": c, "density_t_m3": None, "out_coef": None, **_meta_cols()} for c in cats])
    reg = pd.DataFrame([{"id": "actual", "name": "Situación actual, sin techo de visitantes", "probability": 1,
                         "visitor_cap": None, "start_year": None,
                         **_meta_cols("Escenario base", 2026, "supuesto", "", "cliente", "")}])
    ev = pd.DataFrame(columns=["id", "name", "group", "rate_per_year", "duration_months", "impact", "start_year", *META])
    sendas = pd.DataFrame(columns=["year", "residents"])
    sendas_meta = pd.DataFrame(columns=["driver", "unit", *META])
    readme = pd.DataFrame({"Instrucciones": [
        "Parámetros de demanda (B1). Cada fila lleva fuente, año, estado (verificado/estimado/supuesto) y editable_by (cliente/ALG).",
        "Celda vacía = sin dato: la capa se desactiva con aviso. No rellenar con valores plausibles.",
        "parametros: distribución fixed / triangular (low = mín, high = máx) / normal y lognormal (low/high = P5/P95).",
        "estacionalidad: índice mensual por categoría (se normaliza a media 1). Los 12 meses o ninguno.",
        "islas: reparto de cada categoría entre islas (suma 1). Vacío = reparto de la carga total por isla.",
        "categorias: densidad en t/m³ (para m³) y coeficiente de salidas (t de salida por t de entrada).",
        "regimenes: probabilidades que suman 1; techo de visitantes/año desde start_year. El escenario elige un id o 'aleatorio'.",
        f"eventos: grupo en {list(EVENT_GROUPS)}; tasa anual de Poisson; duración en meses; impacto = variación relativa (−0,3 = −30%).",
        "sendas: una columna por driver (p. ej. residents) y una fila por año del horizonte; sendas_meta: unidad y fuente de cada columna.",
        "Si hay senda de residentes, no usar dem.growth.residents (se definiría dos veces).",
        "Turistas por escenario: dem.vis.<escenario>.target_elast (× dem.vis.target_growth hasta dem.vis.target_until) y dem.vis.<escenario>.gdp_elast (× PIB, senda gdp_growth); ruido dem.vis.noise_sd.",
        "Históricos de carga y manifiestos: NO aquí. Van a data/raw/ (no versionado).",
    ]})
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in [("LEEME", readme), ("parametros", parametros), ("estacionalidad", est), ("islas", isl),
                         ("categorias", cat), ("regimenes", reg), ("eventos", ev), ("sendas", sendas),
                         ("sendas_meta", sendas_meta)]:
            df.to_excel(xw, sheet_name=name, index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 70)
            ws.freeze_panes = "B2" if ws.title != "LEEME" else None
    return path


if __name__ == "__main__":
    print(build_template(force="--force" in sys.argv))
