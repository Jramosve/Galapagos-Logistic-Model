"""Históricos de carga (datos del cliente: viven en data/raw/, no versionado).

Formato largo, hoja `carga`: year, month, island, category, t, weight_basis, source.
- island ∈ islas de destino, o `all` en todas las filas (serie sin desglose por isla).
- category ∈ categories.csv, o `all` en todas las filas (serie sin desglose por categoría).
- month 1–12; t ≥ 0.
- weight_basis: `neto`, `bruto` o `desconocido` (una sola por archivo; `desconocido` se avisa).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .categories import load_categories
from .paths import PROJECT_ROOT
from .vocab import DESTINATION_ISLANDS

COLUMNS = ["year", "month", "island", "category", "t", "weight_basis", "source"]
TEMPLATE_PATH = PROJECT_ROOT / "data" / "templates" / "historicos_carga_plantilla.xlsx"


def load_history(path: Path | str) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(path, sheet_name="carga")
    issues = [f"falta columna '{c}'" for c in COLUMNS if c not in df.columns]
    if issues:
        return df, issues
    df = df[COLUMNS].dropna(how="all").copy()
    cats = set(load_categories())
    cat_vals, isl_vals = set(df["category"]), set(df["island"])
    bad_cat = [] if cat_vals == {"all"} else sorted(cat_vals - cats)
    bad_isl = [] if isl_vals == {"all"} else sorted(isl_vals - set(DESTINATION_ISLANDS))
    if bad_cat:
        issues.append(f"categorías desconocidas {bad_cat} (añadir a categories.csv o mapear)")
    if bad_isl:
        issues.append(f"islas desconocidas {bad_isl}")
    if not df["month"].between(1, 12).all():
        issues.append("meses fuera de 1–12")
    if (df["t"] < 0).any() or df["t"].isna().any():
        issues.append("toneladas negativas o vacías")
    bases = set(df["weight_basis"].dropna())
    if len(bases) != 1 or not bases <= {"neto", "bruto", "desconocido"}:
        issues.append(f"weight_basis debe ser una sola de neto/bruto/desconocido (hay {sorted(bases)})")
    if df.duplicated(["year", "month", "island", "category"]).any():
        issues.append("filas duplicadas por año, mes, isla y categoría")
    df["year"], df["month"] = df["year"].astype(int), df["month"].astype(int)
    return df, issues


def is_aggregate(df: pd.DataFrame) -> dict[str, bool]:
    return {"island": set(df["island"]) == {"all"}, "category": set(df["category"]) == {"all"}}


def build_history_template(path: Path | str = TEMPLATE_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    readme = pd.DataFrame({"Instrucciones": [
        "Plantilla de históricos de carga. Rellenar una fila por año, mes, isla y categoría ABG.",
        "Guardar el archivo relleno en data/raw/ (no versionado). Nunca subirlo al repositorio.",
        f"island: {list(DESTINATION_ISLANDS)}. category: ids de data/inputs/categories.csv.",
        "t: toneladas del mes. weight_basis: neto, bruto o desconocido (una sola por archivo). source: fuente (p. ej. ABG 2024).",
        "Si no hay desglose por isla o por categoría, usar 'all' en todas las filas de esa columna.",
        "Si las categorías de origen no coinciden con las ABG, añadir una hoja 'mapeo' (origen → category) y avisar.",
    ]})
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        readme.to_excel(xw, sheet_name="LEEME", index=False)
        pd.DataFrame(columns=COLUMNS).to_excel(xw, sheet_name="carga", index=False)
    return path
