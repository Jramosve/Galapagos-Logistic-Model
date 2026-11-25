"""Datos de diseño de las opciones de la red (buques tipo, terminales, descarga en las islas, hub y feeder).

Los parámetros se definen una vez por opción, no por escenario: cualquier combinación de B2 los reutiliza y B3 calcula
escalas, flota y tiempos. El tamaño de buque no se pide: B3 lo calcula para cada solución con la carga proyectada, el
intervalo máximo y la ocupación de diseño, y elige entre los buques candidatos de su tipo que caben en sus puertos.
La lista vive en `data/inputs/design_data_request.csv`; los buques candidatos, en `data/inputs/operations/buques_tipo.csv`.

Uso:
  python -m gls.config.sources.design_data plantilla [salida.xlsx]   → Excel para rellenar (docs/datos_diseno_opciones.xlsx)
  python -m gls.config.sources.design_data cargar <rellenado.xlsx>    → escribe en el registro y en el catálogo de buques

Al cargar: solo las filas con valor numérico; con rango bajo y alto la distribución es triangular. Las filas de la flota
actual (`catalogo:<buque>.capacity_t`) van a `data/inputs/operations/buques_tipo.csv`. Si el ritmo de descarga con las
gabarras nuevas queda vacío pero están su capacidad, número y ciclo, se calcula con los camiones y las horas de trabajo
de hoy (`operations.fleet_opt.discharge_rate`) y se marca como estimado. Nada se rellena por defecto.
"""
from __future__ import annotations

import csv
import io
import math
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from gls.config.paths import DATA_DIR, PROJECT_ROOT

REQUEST = DATA_DIR / "inputs" / "design_data_request.csv"
REGISTRY = DATA_DIR / "inputs" / "input_registry.csv"
CATALOG = DATA_DIR / "inputs" / "operations" / "buques_tipo.csv"
TEMPLATE = PROJECT_ROOT / "docs" / "datos_diseno_opciones.xlsx"
INPUT_COLS = ["valor", "rango bajo", "rango alto", "fuente del dato", "año del dato", "tipo de dato", "seguimiento", "comentario"]


TYPES = {"roro": "RoRo", "multiproposito": "Multipropósito con grúas", "lolo": "Portacontenedores sin grúas (LoLo)",
         "feeder": "Feeder interislas", "convencional": "Carga general con medios propios (flota actual)", "ruta3": "Ruta 3 (paletizada)"}
CAND_COLS = ["Tipo", "Nombre", "Capacidad (t)", "Capacidad (TEU o unidades)", "Velocidad (nudos)", "Calado (m)", "Eslora (m)",
             "Fuente", "Año", "Tipo de dato", "Comentario", "Id"]


def _candidates() -> pd.DataFrame:
    """Catálogo actual (flota de hoy con lo que falta en blanco) y huecos para candidatos por tipo."""
    cat = pd.read_csv(CATALOG, dtype=str, keep_default_na=False)
    rows = [{"Tipo": r.type, "Nombre": r.label, "Capacidad (t)": r.capacity_t, "Capacidad (TEU o unidades)": r.capacity_teu,
             "Velocidad (nudos)": r.speed_kn, "Calado (m)": r.draft_m, "Eslora (m)": r.loa_m, "Fuente": r.source, "Año": "",
             "Tipo de dato": r.status, "Comentario": r.notes, "Id": r.id} for r in cat.itertuples()]
    for t in ("roro", "multiproposito", "lolo", "feeder"):
        rows += [{"Tipo": t, **{c: "" for c in CAND_COLS if c != "Tipo"}} for _ in range(3)]
    return pd.DataFrame(rows, columns=CAND_COLS)


def template(out: Path | str = TEMPLATE) -> Path:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    d = pd.read_csv(REQUEST, dtype=str, keep_default_na=False)
    for c in INPUT_COLS:
        d[c] = ""
    d["seguimiento"] = "pendiente"
    d = d.rename(columns={"n": "Nº", "grupo": "Grupo", "dato": "Dato", "unidad": "Unidad", "necesario_para": "Necesario para",
                          "prioridad": "Prioridad", "valor_hoy": "Valor de hoy (referencia)", "fuente_sugerida": "Fuente sugerida",
                          "notas": "Notas", "id": "Id del registro"})
    order = ["Nº", "Grupo", "Dato", "Unidad", "Necesario para", "Prioridad", "Valor de hoy (referencia)", *INPUT_COLS,
             "Notas", "Fuente sugerida", "Id del registro"]
    d = d[order]
    d["Nº"] = d["Nº"].astype(int)
    out = Path(out)
    fill, inp = PatternFill("solid", fgColor="0A2F5C"), PatternFill("solid", fgColor="FFF7E6")
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        pd.DataFrame({"Cómo rellenarlo": [
            "Una fila por dato de diseño de cada opción de la red (buques tipo, terminales, descarga en las islas, hub y feeder).",
            "Se definen UNA VEZ por opción, no por escenario: cualquier combinación de alternativas los reutiliza y el modelo "
            "calcula escalas, número de buques y tiempos.",
            "Rellena las columnas en amarillo: «valor» (en la unidad de la fila), si puedes «rango bajo» y «rango alto», «fuente del "
            "dato», «año del dato» y «tipo de dato» (verificado, estimado o supuesto).",
            "En «seguimiento» marca: rellenado, semana siguiente o no aplica. Lo que no tengas, «semana siguiente»: el modelo lo deja "
            "en blanco y avisa, nunca lo inventa.",
            "«Valor de hoy» es solo una referencia de la operación actual (itinerarios SPTMF y láminas de ALG), no se carga.",
            "Si un dato está en otra unidad (TEU, unidades rodadas por hora…), escríbelo en «comentario» y lo convertimos.",
            "TAMAÑO DE LOS BUQUES: no se pide. El modelo lo calcula para cada solución con la carga proyectada (B1), el intervalo "
            "máximo entre escalas y la ocupación de diseño (hoja «Datos de diseño», criterios), y elige el menor buque de la hoja "
            "«Buques candidatos» de su tipo que la cubre y que cabe en los puertos de su ruta (calado y eslora). Si no hay ninguno, "
            "usa un buque a medida (teórico).",
            "Hoja «Buques candidatos»: los buques que existen y podrían operar (2 o 3 tamaños por tipo). Arriba, la flota actual con "
            "lo que falta en blanco. Tipos: roro, multiproposito, lolo, feeder, convencional (flota actual rutas 1-2), ruta3.",
            "Para cargarlo: python -m gls.config.sources.design_data cargar <este archivo>"]}).to_excel(xw, sheet_name="Instrucciones", index=False)
        d.to_excel(xw, sheet_name="Datos de diseño", index=False)
        ws = xw.sheets["Datos de diseño"]
        for c in ws[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), fill, Alignment(wrap_text=True, vertical="center")
        widths = dict(zip("ABCDEFGHIJKLMNOPQR", [5, 14, 48, 12, 22, 10, 12, 12, 11, 11, 24, 10, 14, 16, 30, 48, 28, 52]))
        for k, v in widths.items():
            ws.column_dimensions[k].width = v
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
            for c in row[7:15]:
                c.fill = inp
        n = ws.max_row
        for col, opts in (("M", "verificado,estimado,supuesto"), ("N", "pendiente,rellenado,semana siguiente,no aplica")):
            dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}{n}")
        ws.freeze_panes, ws.auto_filter.ref = "D2", ws.dimensions
        _candidates().to_excel(xw, sheet_name="Buques candidatos", index=False)
        wc = xw.sheets["Buques candidatos"]
        for c in wc[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), fill, Alignment(wrap_text=True, vertical="center")
        for k, v in dict(zip("ABCDEFGHIJKL", [16, 34, 12, 14, 12, 10, 10, 34, 8, 12, 40, 18])).items():
            wc.column_dimensions[k].width = v
        for row in wc.iter_rows(min_row=2):
            for c in row[1:11]:
                c.fill = inp
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for col, opts in (("A", ",".join(TYPES)), ("J", "verificado,estimado,supuesto")):
            dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
            wc.add_data_validation(dv)
            dv.add(f"{col}2:{col}{wc.max_row + 20}")
        wc.freeze_panes = "C2"
        wi = xw.sheets["Instrucciones"]
        wi.column_dimensions["A"].width = 150
        for c in wi[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), fill
    return out


def _num(x):
    try:
        v = float(str(x).replace(",", ".")) if str(x).strip() not in ("", "nan", "None") else math.nan
    except ValueError:
        return math.nan
    return v


def _module(pid: str) -> str:
    return "network" if pid.startswith("net.") else "operations"


def load(path: Path | str, today: date | None = None) -> list[str]:
    """Carga el Excel rellenado en el registro y en el catálogo. Devuelve el resumen de lo escrito."""
    today = today or date.today()
    x = pd.read_excel(path, sheet_name="Datos de diseño", dtype=str).fillna("")
    raw = REGISTRY.read_text(encoding="utf-8")
    rows = list(csv.reader(io.StringIO(raw)))
    head = rows[0]
    ix = {c: i for i, c in enumerate(head)}
    by_id = {r[0]: r for r in rows[1:] if r}
    cat = pd.read_csv(CATALOG, dtype=str, keep_default_na=False)
    log, values = [], {}
    for r in x.itertuples(index=False):
        rr = dict(zip(x.columns, r))
        pid, v = rr["Id del registro"], _num(rr["valor"])
        if not pid or math.isnan(v):
            continue
        values[pid] = v
        src = rr["fuente del dato"] or "ALG (datos de diseño)"
        status = rr["tipo de dato"] if rr["tipo de dato"] in ("verificado", "estimado", "supuesto") else "supuesto"
        if pid.startswith("catalogo:"):
            vid, attr = pid.split(":", 1)[1].split(".")
            m = cat["id"] == vid
            if m.any():
                cat.loc[m, attr] = f"{v:g}"
                cat.loc[m, "source"] = src
                cat.loc[m, "status"] = status
                log.append(f"catálogo · {vid}.{attr} = {v:g}")
            continue
        lo, hi = _num(rr["rango bajo"]), _num(rr["rango alto"])
        rowv = by_id.get(pid) or [""] * len(head)
        new = dict(zip(head, rowv + [""] * (len(head) - len(rowv))))
        new.update({"id": pid, "module": new["module"] or _module(pid), "name": new["name"] or rr["Dato"],
                    "description": new["description"] or rr["Dato"], "unit": rr["Unidad"], "island": "all", "category": "all",
                    "base": f"{v:g}", "low": "" if math.isnan(lo) else f"{lo:g}", "high": "" if math.isnan(hi) else f"{hi:g}",
                    "distribution": "triangular" if not (math.isnan(lo) or math.isnan(hi)) else "fixed", "source": src,
                    "year": str(int(_num(rr["año del dato"]))) if not math.isnan(_num(rr["año del dato"])) else str(today.year),
                    "status": status, "method": rr["comentario"] or ("Dato de diseño aportado por ALG" if status != "verificado" else ""),
                    "editable_by": "ALG", "capex_method": "na", "updated": today.isoformat(), "notes": rr["comentario"]})
        by_id[pid] = [new[c] for c in head]
        log.append(f"registro · {pid} = {v:g} ({status})")
    # ritmo con gabarras nuevas: calculado si falta y están sus datos (camiones y horas de hoy)
    from gls.operations.fleet_opt import discharge_rate

    def cur(pid):
        r_ = by_id.get(pid)
        return _num(r_[ix["base"]]) if r_ else math.nan

    for node, isl in (("sc_fondeo", "san_cristobal"), ("itabaca_fondeo", "santa_cruz")):
        pid = f"ops.prod.principal.{node}.offshore_optimizado.t_per_day"
        if pid in values:
            continue
        nb, cpt = values.get(f"net.barge.gabarras_nuevas.{node}.count"), values.get("net.barge.gabarras_nuevas.capacity_containers")
        cyc = values.get("ops.barge.gabarras_nuevas.cycle_hours")
        if None in (nb, cpt, cyc):
            continue
        rate = discharge_rate(nb, cpt, cur("net.unit.t_per_container"), cyc * 60, cur(f"ops.truck.{isl}.count"),
                              cur(f"ops.truck.{isl}.cycle_minutes"), cur(f"ops.work_hours.{node}.hours_per_day"))
        if math.isnan(rate["t_per_day"]):
            continue
        new = dict(zip(head, [""] * len(head)))
        new.update({"id": pid, "module": "operations", "name": f"Descarga con gabarras nuevas en {node}",
                    "description": "Ritmo de descarga en fondeo con las gabarras nuevas", "unit": "t/day", "island": "all",
                    "category": "all", "base": f"{rate['t_per_day']:.0f}", "distribution": "fixed",
                    "source": "Calculado con los datos de las gabarras nuevas (ALG)", "year": str(today.year), "status": "estimado",
                    "method": "mínimo entre gabarras (nº × contenedores × t/contenedor ÷ ciclo) y camiones de hoy, por las horas de trabajo de hoy",
                    "editable_by": "ALG", "capex_method": "na", "updated": today.isoformat(), "notes": f"Limita: {rate['bottleneck']}"})
        by_id[pid] = [new[c] for c in head]
        log.append(f"registro · {pid} = {rate['t_per_day']:.0f} (calculado)")
    # buques candidatos → catálogo (por Id si es un buque del catálogo; si no, por nombre)
    try:
        cand = pd.read_excel(path, sheet_name="Buques candidatos", dtype=str).fillna("")
    except ValueError:
        cand = pd.DataFrame(columns=CAND_COLS)
    import re as _re
    for r in cand.to_dict("records"):
        name, typ = r.get("Nombre", "").strip(), r.get("Tipo", "").strip()
        cap_t, teu = _num(r.get("Capacidad (t)")), _num(r.get("Capacidad (TEU o unidades)"))
        if not name or typ not in TYPES:
            continue
        vid = r.get("Id", "").strip() or _re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        vals = {"capacity_t": cap_t, "capacity_teu": teu, "speed_kn": _num(r.get("Velocidad (nudos)")),
                "draft_m": _num(r.get("Calado (m)")), "loa_m": _num(r.get("Eslora (m)"))}
        m = cat["id"] == vid
        if not m.any():
            if math.isnan(cap_t) and math.isnan(teu):
                continue
            cat.loc[len(cat)] = {c: "" for c in cat.columns}
            m = cat.index == len(cat) - 1
            cat.loc[m, "id"] = vid
        cat.loc[m, "label"], cat.loc[m, "type"] = name, typ
        for k, v in vals.items():
            if not math.isnan(v):
                cat.loc[m, k] = f"{v:g}"
        if r.get("Fuente"):
            cat.loc[m, "source"] = r["Fuente"]
        if r.get("Tipo de dato") in ("verificado", "estimado", "supuesto"):
            cat.loc[m, "status"] = r["Tipo de dato"]
        if r.get("Comentario"):
            cat.loc[m, "notes"] = r["Comentario"]
        log.append(f"catálogo · {vid}: " + ", ".join(f"{k} = {v:g}" for k, v in vals.items() if not math.isnan(v)))
    order = [r[0] for r in rows[1:] if r] + [k for k in by_id if k not in {r[0] for r in rows[1:] if r}]
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows([head] + [by_id[k] for k in order])
    with REGISTRY.open("w", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())
    cat.to_csv(CATALOG, index=False, lineterminator="\n")
    return log


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in ("plantilla", "cargar"):
        print(__doc__)
        return 1
    if argv[0] == "plantilla":
        print("Escrito:", template(argv[1] if len(argv) > 1 else TEMPLATE))
        return 0
    if len(argv) < 2:
        print("Falta el Excel rellenado")
        return 1
    log = load(argv[1])
    print("\n".join(log) or "Ninguna fila con valor numérico: nada que cargar")
    print(f"\n{len(log)} valor(es) cargado(s). Comprueba con: python -m gls.checks base")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
