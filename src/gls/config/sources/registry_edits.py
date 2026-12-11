"""Pasar al código base los cambios de datos hechos en el dashboard («Datos y fuentes» → Descargar los cambios en Excel).

Uso: python -m gls.config.sources.registry_edits cargar <cambios.xlsx>

- Ids de `data/inputs/input_registry.csv`: se escriben los campos cambiados (valor, bajo, alto, estado, fuente, notas) y la
  fecha de actualización; si cambian bajo y alto, la distribución pasa a triangular (o a fija si se vacían).
- Ids del libro de demanda (`data/inputs/demand_parameters.xlsx`): se escriben en la hoja «parametros» si el id está allí;
  los que salen de otras hojas (estacionalidad, islas, categorías, regímenes, sendas) se listan para aplicarlos a mano.
"""
from __future__ import annotations

import csv
import io
import math
import sys
from datetime import date

import pandas as pd

from gls.config.paths import DATA_DIR

REGISTRY = DATA_DIR / "inputs" / "input_registry.csv"
WORKBOOK = DATA_DIR / "inputs" / "demand_parameters.xlsx"
FIELDS = ("base", "low", "high", "status", "source", "notes")


def _changes(path) -> dict[str, dict]:
    x = pd.read_excel(path, sheet_name="Cambios", dtype=object)
    out = {}
    for r in x.to_dict("records"):
        ch = {}
        for f in FIELDS:
            col = f"{f} (nuevo)"
            if col in r and not (isinstance(r[col], float) and math.isnan(r[col])):
                ch[f] = r[col]
            elif col in r and f in ("low", "high"):          # vaciado a propósito
                ch[f] = None
        if ch:
            out[str(r["id"])] = ch
    return out


def _fmt(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def load(path, today: date | None = None) -> list[str]:
    today = today or date.today()
    changes = _changes(path)
    rows = list(csv.reader(io.StringIO(REGISTRY.read_text(encoding="utf-8"))))
    head, log = rows[0], []
    ix = {c: i for i, c in enumerate(head)}
    done = set()
    for r in rows[1:]:
        if r and r[0] in changes:
            for f, v in changes[r[0]].items():
                r[ix[f]] = _fmt(v)
            if r[ix["low"]] and r[ix["high"]]:
                r[ix["distribution"]] = "triangular"
            elif "low" in changes[r[0]] or "high" in changes[r[0]]:
                r[ix["distribution"]] = "fixed"
            r[ix["updated"]] = today.isoformat()
            done.add(r[0])
            log.append(f"registro · {r[0]}: " + ", ".join(f"{f} = {_fmt(v)}" for f, v in changes[r[0]].items()))
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    with REGISTRY.open("w", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())
    rest = {k: v for k, v in changes.items() if k not in done}
    if rest and WORKBOOK.exists():
        from openpyxl import load_workbook

        wb = load_workbook(WORKBOOK)
        ws = wb["parametros"]
        hdr = {c.value: c.column for c in ws[1]}
        for row in ws.iter_rows(min_row=2):
            pid = row[hdr["id"] - 1].value
            if pid in rest:
                for f, v in rest[pid].items():
                    if f in hdr:
                        row[hdr[f] - 1].value = None if v is None else v
                log.append(f"libro de demanda · {pid}: " + ", ".join(f"{f} = {_fmt(v)}" for f, v in rest[pid].items()))
                done.add(pid)
        wb.save(WORKBOOK)
    for pid in changes:
        if pid not in done:
            log.append(f"A MANO · {pid}: {changes[pid]} (sale de otra hoja del libro de demanda)")
    return log


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] != "cargar":
        print(__doc__)
        return 1
    print("\n".join(load(argv[1])) or "Sin cambios")
    print("\nComprueba con: python -m gls.checks base")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
