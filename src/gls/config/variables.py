"""Diccionario de variables: cada parámetro del registro, en su bloque (B1–B7) y grupo, con nombre legible.

- `data/inputs/blocks.csv`: qué pregunta responde cada bloque y qué hace.
- `data/inputs/variable_groups.csv`: prefijo de id → categoría, bloque y grupo (gana el prefijo más largo). La
  categoría es la puerta de entrada para el usuario: Demanda, Operación, CapEx, OpEx o Calibración y ajustes
  (ALG 11/12/2026). `tipo` separa los **Inputs** (datos de partida: series históricas, fuentes oficiales, red y flota
  actuales) de los **Assumptions ALG** (criterios, benchmarks y costes unitarios de ALG) (ALG 14/12/2026). Las series
  (`series_label` no vacío: sendas anuales, estacionalidad mensual) se resumen en una fila por serie.
Toda variable nueva debe caer en algún prefijo (check `registro.variables_agrupadas`).
"""
from __future__ import annotations

import pandas as pd

from .paths import DATA_DIR
from .registry import Registry

BLOCKS = DATA_DIR / "inputs" / "blocks.csv"
GROUPS = DATA_DIR / "inputs" / "variable_groups.csv"
CATEGORIES = ("Demanda", "Operación", "CapEx", "OpEx", "Calibración y ajustes")   # orden de presentación
TYPES = ("Input", "Assumption ALG")


def load_blocks() -> pd.DataFrame:
    return pd.read_csv(BLOCKS, keep_default_na=False)


def load_groups() -> pd.DataFrame:
    g = pd.read_csv(GROUPS, keep_default_na=False)
    g["series_label"] = g["series_label"].fillna("")
    return g


def classify(pid: str, groups: pd.DataFrame) -> dict | None:
    best = None
    for r in groups.itertuples():
        if pid == r.prefix or pid.startswith(r.prefix + ".") or pid.startswith(r.prefix):
            if best is None or len(r.prefix) > len(best.prefix):
                best = r
    return None if best is None else {"categoria": best.categoria, "block": best.block, "group": best.group, "order": int(best.order),
                                      "series_label": best.series_label, "prefix": best.prefix,
                                      "tipo": getattr(best, "tipo", "") or "Assumption ALG"}


def dictionary(reg: Registry) -> pd.DataFrame:
    """Una fila por variable (o por serie), con bloque, grupo y metadatos del registro."""
    groups = load_groups()
    rows, series = [], {}
    for p in reg.params:
        c = classify(p.id, groups)
        if c is None:
            rows.append({"categoria": "?", "tipo": "", "block": "?", "group": "Sin clasificar", "order": 999, "id": p.id, "name": p.name or p.id,
                         "value": p.base, "unit": p.unit, "low": p.low, "high": p.high, "status": p.status,
                         "editable_by": p.editable_by, "source": p.source, "notes": p.notes, "n": 1})
            continue
        if c["series_label"]:
            key = p.id.rsplit(".", 1)[0] if c["prefix"] != "dem.season" else ".".join(p.id.split(".")[:3])
            s = series.setdefault(key, {**c, "ids": [], "values": [], "unit": p.unit, "status": p.status,
                                        "editable_by": p.editable_by, "source": p.source})
            s["ids"].append(p.id)
            if p.base is not None:
                s["values"].append(p.base)
            continue
        rows.append({"categoria": c["categoria"], "tipo": c["tipo"], "block": c["block"], "group": c["group"], "order": c["order"], "id": p.id, "name": p.name or p.id,
                     "value": p.base, "unit": p.unit, "low": p.low, "high": p.high, "status": p.status,
                     "editable_by": p.editable_by, "source": p.source, "notes": p.notes, "n": 1})
    for key, s in series.items():
        tail = key.split(".")[-1]
        label = s["series_label"] + (f" — {tail}" if s["prefix"] == "dem.season" else "")
        rng = (min(s["values"]), max(s["values"])) if s["values"] else (None, None)
        rows.append({"categoria": s["categoria"], "tipo": s["tipo"], "block": s["block"], "group": s["group"], "order": s["order"], "id": key + ".*", "name": label,
                     "value": None, "unit": s["unit"], "low": rng[0], "high": rng[1], "status": s["status"],
                     "editable_by": s["editable_by"], "source": s["source"], "notes": f"Serie de {len(s['ids'])} valores",
                     "n": len(s["ids"])})
    df = pd.DataFrame(rows)
    return df.sort_values(["block", "order", "group", "name"]).reset_index(drop=True)


def by_category(reg: Registry) -> pd.Series:
    """Número de entradas del diccionario por categoría (una serie anual o mensual cuenta como una)."""
    d = dictionary(reg)
    return d["categoria"].value_counts().reindex(list(CATEGORIES), fill_value=0)


def bad_categories() -> list[str]:
    """Prefijos de variable_groups.csv con una categoría fuera de CATEGORIES o un tipo fuera de TYPES."""
    g = load_groups()
    return ([f"{r.prefix}: '{r.categoria}'" for r in g.itertuples() if r.categoria not in CATEGORIES]
            + [f"{r.prefix}: tipo '{r.tipo}'" for r in g.itertuples() if r.tipo not in TYPES])


def unclassified(reg: Registry) -> list[str]:
    g = load_groups()
    return [p.id for p in reg.params if classify(p.id, g) is None]
