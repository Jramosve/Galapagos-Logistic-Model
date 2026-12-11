"""Calibración de B1 con los históricos de carga (formato de gls.config.history).

Produce, para revisión de ALG antes de pasarlo al libro de parámetros:
composición, reparto por isla, estacionalidad, residuos mensuales (bootstrap)
y concentraciones Dirichlet (método de momentos sobre la variabilidad anual).

Uso: python -m gls.demand.calibration data/raw/historicos.xlsx [--exclude 2020-2021] [--out data/raw/calibracion.xlsx]
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from gls.config.paths import PROJECT_ROOT
from gls.config.vocab import DESTINATION_ISLANDS

MONTHS = [f"m{m:02d}" for m in range(1, 13)]


@dataclass
class Calibration:
    years: list[int]
    weight_basis: str
    source: str
    totals: pd.Series                      # t/año por año
    mix: pd.Series                         # categoría → fracción (años completos)
    island_split: pd.DataFrame             # categoría × isla
    season: pd.DataFrame                   # categoría × m01..m12 (media 1)
    residuals: pd.DataFrame                # (año, mes) × categoría, log
    alpha_mix: float | None
    alpha_island: float | None
    warnings: list[str] = field(default_factory=list)


def complete_years(df: pd.DataFrame) -> list[int]:
    m = df.groupby("year")["month"].nunique()
    return sorted(int(y) for y in m[m == 12].index)


def _alpha(shares: pd.DataFrame) -> float | None:
    """Concentración Dirichlet por momentos: α = m(1−m)/v − 1, mediana entre componentes."""
    if len(shares) < 3:
        return None
    m, v = shares.mean(), shares.var(ddof=1)
    ok = (v > 0) & (m > 0) & (m < 1)
    if not ok.any():
        return None
    a = (m[ok] * (1 - m[ok]) / v[ok] - 1)
    a = a[a > 0]
    return float(a.median()) if len(a) else None


def season_profile(df: pd.DataFrame, cats: list[str]) -> pd.DataFrame:
    g = df.groupby(["year", "month", "category"])["t"].sum().unstack("category").reindex(columns=cats)
    share = g / g.groupby(level="year").transform("sum")
    prof = share.groupby(level="month").mean().T * 12
    prof.columns = MONTHS
    return prof


def residuals(df: pd.DataFrame, cats: list[str], exclude: tuple[int, int] | None = None) -> pd.DataFrame:
    """log(observado / (total del año / 12 × estacionalidad)), archipiélago, años completos.

    Con históricos agregados (category = 'all') devuelve una sola columna 'all'.
    `exclude`: ventana de años (desde, hasta) que no entra en los residuos (p. ej. COVID).
    """
    if set(df["category"]) == {"all"}:
        cats = ["all"]
    if exclude:
        df = df[~df["year"].between(*exclude)]
    yrs = complete_years(df)
    d = df[df["year"].isin(yrs)]
    g = d.groupby(["year", "month", "category"])["t"].sum().unstack("category").reindex(columns=cats)
    season = season_profile(d, cats)
    annual = g.groupby(level="year").transform("sum")
    months = g.index.get_level_values("month")
    fitted = annual / 12 * season.T.reindex(index=[f"m{m:02d}" for m in months]).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.log(g / fitted)
    return r.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def calibrate(df: pd.DataFrame, cats: list[str], exclude: tuple[int, int] | None = None) -> Calibration:
    warns = []
    aggregate_cat = set(df["category"]) == {"all"}
    aggregate_isl = set(df["island"]) == {"all"}
    if aggregate_cat:
        cats = ["all"]
        warns.append("Históricos sin desglose por categoría: estacionalidad y residuos agregados; sin composición ni α de composición")
    if aggregate_isl:
        warns.append("Históricos sin desglose por isla: sin reparto por isla ni α de islas")
    if exclude:
        warns.append(f"Años {exclude[0]}–{exclude[1]} excluidos de estacionalidad y residuos")
        df_cal = df[~df["year"].between(*exclude)]
    else:
        df_cal = df
    yrs = complete_years(df_cal)
    if not yrs:
        raise ValueError("No hay ningún año completo (12 meses) en los históricos")
    partial = sorted(y for y in set(df["year"]) - set(yrs) if not (exclude and exclude[0] <= y <= exclude[1]))
    if partial:
        warns.append(f"Años incompletos excluidos de composición y estacionalidad: {partial}")
    d = df_cal[df_cal["year"].isin(yrs)]
    full = complete_years(df)
    totals = df[df["year"].isin(full)].groupby("year")["t"].sum()
    by_yc = d.groupby(["year", "category"])["t"].sum().unstack().reindex(columns=cats).fillna(0)
    yearly_mix = by_yc.div(by_yc.sum(axis=1), axis=0)
    mix = by_yc.sum() / by_yc.to_numpy().sum()
    by_ci = d.groupby(["category", "island"])["t"].sum().unstack().reindex(index=cats, columns=list(DESTINATION_ISLANDS)).fillna(0)
    split = by_ci.div(by_ci.sum(axis=1).replace(0, np.nan), axis=0)
    missing = [c for c in cats if by_yc[c].sum() == 0]
    if missing:
        warns.append(f"Categorías sin carga en los históricos: {missing}")
    a_isl = []
    for c in ([] if aggregate_isl else cats):
        s = d[d["category"] == c].groupby(["year", "island"])["t"].sum().unstack().reindex(columns=list(DESTINATION_ISLANDS)).fillna(0)
        s = s.div(s.sum(axis=1).replace(0, np.nan), axis=0).dropna()
        a = _alpha(s)
        if a is not None:
            a_isl.append(a)
    alpha_mix = None if aggregate_cat else _alpha(yearly_mix)
    if alpha_mix is None and not aggregate_cat:
        warns.append("Menos de 3 años completos: no se estima la concentración Dirichlet")
    if aggregate_isl:
        split = split * float("nan")
    return Calibration(
        years=yrs, weight_basis=str(df["weight_basis"].iloc[0]), source="; ".join(sorted(set(map(str, df["source"].dropna())))),
        totals=totals, mix=mix, island_split=split, season=season_profile(d, cats), residuals=residuals(df, cats, exclude),
        alpha_mix=alpha_mix, alpha_island=float(np.median(a_isl)) if a_isl else None, warnings=warns)


def write_review_workbook(cal: Calibration, path: Path, categories: list[str] | None = None) -> Path:
    """Libro con el mismo formato que demand_parameters.xlsx para revisar y copiar."""
    agg = list(cal.season.index) == ["all"]
    meta = dict(source=f"Calibrado con históricos ({cal.source})", year=max(cal.years), status="estimado",
                method=f"Años completos {cal.years[0]}–{cal.years[-1]}, peso {cal.weight_basis}"
                       + ("; perfil agregado (sin desglose por categoría)" if agg else ""), editable_by="ALG", notes="")
    season = cal.season
    if agg and categories:
        season = pd.DataFrame([cal.season.loc["all"].to_numpy()] * len(categories), index=categories, columns=MONTHS)
    est = season.round(4).rename_axis("category").reset_index().assign(**meta)
    isl = pd.DataFrame() if cal.island_split.isna().all().all() else cal.island_split.reset_index().assign(**meta)
    par = [] if agg else [{"id": f"dem.cargo.mix.share.{c}", "name": f"Composición calibrada — {c}", "unit": "fraction",
                           "category": c, "base": round(float(v), 4), "distribution": "fixed", **meta}
                          for c, v in cal.mix.items()]
    for pid, v in (("dem.mc.dirichlet.alpha_mix", cal.alpha_mix), ("dem.mc.dirichlet.alpha_island", cal.alpha_island)):
        if v is not None:
            par.append({"id": pid, "name": pid, "unit": "ratio", "category": "all", "base": round(v, 1), "distribution": "fixed", **meta})
    tot = cal.totals.rename("t").reset_index()
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"Avisos": cal.warnings or ["Sin avisos"]}).to_excel(xw, sheet_name="avisos", index=False)
        tot.to_excel(xw, sheet_name="totales_anuales", index=False)
        pd.DataFrame(par).to_excel(xw, sheet_name="parametros", index=False)
        est.to_excel(xw, sheet_name="estacionalidad", index=False)
        isl.to_excel(xw, sheet_name="islas", index=False)
    return path


def main(argv=None) -> int:
    from gls.config import load_categories
    from gls.config.history import load_history

    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    df, issues = load_history(argv[0])
    if issues:
        print("Históricos no válidos:", *issues, sep="\n  - ")
        return 1
    exclude = None
    if "--exclude" in argv:
        a, b = argv[argv.index("--exclude") + 1].split("-")
        exclude = (int(a), int(b))
    cats = list(load_categories())
    cal = calibrate(df, cats, exclude)
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else PROJECT_ROOT / "data" / "raw" / f"calibracion_demanda_{date.today():%Y%m%d}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_review_workbook(cal, out, cats)
    print(f"Años completos: {cal.years} | peso {cal.weight_basis}")
    print("Totales:", {int(k): round(float(v)) for k, v in cal.totals.items()})
    print(f"α composición: {cal.alpha_mix} | α islas: {cal.alpha_island}")
    for w in cal.warnings:
        print("  ·", w)
    print(f"Libro de revisión: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
