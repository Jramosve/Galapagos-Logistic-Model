"""B7 — abanicos de demanda (percentiles sobre simulaciones). Único sitio donde se calculan."""
from __future__ import annotations

import numpy as np
import pandas as pd

from gls.contracts import DemandCube


def _fan(arr: np.ndarray, pcts: list[float]) -> np.ndarray:
    """arr [sim, ...] → [len(pcts), ...]; NaN si todo es NaN."""
    with np.errstate(all="ignore"):
        if np.isnan(arr).all():
            return np.full((len(pcts), *arr.shape[1:]), np.nan)
        return np.nanpercentile(arr, pcts, axis=0)


def fans(d: DemandCube, pcts: list[float]) -> dict[str, pd.DataFrame]:
    t = d.fields["t"]
    c = t.coords
    v = np.asarray(t.values, dtype=np.float64)                 # [sim, year, month, island, cat, dir]
    lab = [f"P{p:g}" for p in pcts]
    out = {}
    annual = v.sum(axis=2)                                     # [sim, year, island, cat, dir]
    for direction in ("in", "out"):
        k = c["direction"].index(direction)
        a = annual[..., k]
        if np.isnan(a).all():
            continue
        tag = "entradas" if direction == "in" else "salidas"
        f = _fan(a.sum(axis=(2, 3)), pcts)                     # [p, year]
        out[f"{tag}_total"] = pd.DataFrame(f.T, index=pd.Index(c["year"], name="year"), columns=lab)
        f = _fan(a.sum(axis=2), pcts)                          # [p, year, cat]
        out[f"{tag}_categoria"] = pd.concat(
            {l: pd.DataFrame(f[i], index=pd.Index(c["year"], name="year"), columns=c["category"]) for i, l in enumerate(lab)},
            axis=1).swaplevel(axis=1).sort_index(axis=1, level=0, sort_remaining=False)
        f = _fan(a.sum(axis=3), pcts)                          # [p, year, island]
        out[f"{tag}_isla"] = pd.concat(
            {l: pd.DataFrame(f[i], index=pd.Index(c["year"], name="year"), columns=c["island"]) for i, l in enumerate(lab)},
            axis=1).swaplevel(axis=1).sort_index(axis=1, level=0, sort_remaining=False)
    for key, tag in (("residents", "residentes"), ("visitors", "turistas")):
        if key in d.fields:
            cb = d.fields[key]
            out[tag] = pd.DataFrame(_fan(np.asarray(cb.values, float), pcts).T,
                                    index=pd.Index(cb.coords["year"], name="year"), columns=lab)
    # mes punta: P de la ratio mes máximo / mes medio, por año (entradas)
    mon = v[..., c["direction"].index("in")].sum(axis=(3, 4))  # [sim, year, month]
    peak = mon.max(axis=2) / mon.mean(axis=2)
    out["factor_punta_mensual"] = pd.DataFrame(_fan(peak, pcts).T, index=pd.Index(c["year"], name="year"), columns=lab)
    return out


def write(d: DemandCube, pcts: list[float], path, meta: dict[str, str]) -> None:
    tabs = fans(d, pcts)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        info = pd.DataFrame({"campo": list(meta) + ["notas del modelo"] * len(d.notes),
                             "valor": list(meta.values()) + d.notes})
        info.to_excel(xw, sheet_name="LEEME", index=False)
        for name, df in tabs.items():
            df.round(1).to_excel(xw, sheet_name=name[:31])
