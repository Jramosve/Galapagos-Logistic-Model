"""Tabla de categorías ABG y su driver de demanda."""
from __future__ import annotations

import csv
from pathlib import Path

from .paths import INPUTS_DIR

CATEGORIES_PATH = INPUTS_DIR / "categories.csv"
DRIVERS = frozenset({"consumo", "construccion", "agropecuario"})


def load_categories(path: Path | str = CATEGORIES_PATH) -> dict[str, dict]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}
