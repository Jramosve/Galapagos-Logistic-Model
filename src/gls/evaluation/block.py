"""B7 Decisión — STUB parcial.

Único bloque que calcula percentiles de resultados (spec §4.4). Calcula los
percentiles del gobierno (`gov.pct.*`, vía escenario) de cada resultado escalar
por simulación. Sin multicriterio todavía: los pesos se fijan en el taller.
"""
from __future__ import annotations

import numpy as np

from gls.config.registry import Registry
from gls.contracts import CubeBundle, Decision


def _scalar_percentiles(bundle: CubeBundle, pcts: list[float]) -> dict[str, dict[float, float]]:
    out = {}
    for name, cube in bundle.fields.items():
        if cube.dims != ("sim",):
            continue
        v = np.asarray(cube.values, dtype=float)
        finite = v[np.isfinite(v)]
        out[name] = {p: (float(np.percentile(finite, p)) if finite.size else float("nan")) for p in pcts}
    return out


def run(reg: Registry, results: dict[str, list[CubeBundle]], pcts: list[float]) -> Decision:
    """`results`: alternativa → [OpsResults, FinResults, EnvResults]."""
    perc = {}
    for alt, bundles in results.items():
        perc[alt] = {}
        for b in bundles:
            perc[alt].update(_scalar_percentiles(b, pcts))
    return Decision(percentiles=perc, ranking=None, stub=True)
