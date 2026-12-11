"""Petición de costes unitarios de B4 y su carga en el registro.

Uso:
  python -m gls.config.sources.cost_inputs plantilla [salida.xlsx]  → docs/b4_costes_unitarios.xlsx
  python -m gls.config.sources.cost_inputs cargar <rellenado.xlsx>   → escribe en data/inputs/input_registry.csv

La lista sale de la estructura de costes (`data/inputs/costs/`), no de una ejecución: un id por partida de CapEx
(genérico `cost.capex.<partida>`; el de un emplazamiento, `cost.capex.<partida>.<sitio>`, lo sustituye), uno por línea de
OpEx (`cost.opex.<línea>`), las cantidades de ingeniería (`cost.qty.*`), los factores de consumo, las vidas útiles y los
parámetros de dimensionamiento. Para cada id dice en qué alternativas se usa. Al cargar: solo las filas con valor
numérico; con bajo y alto la distribución es triangular. Nada se rellena por defecto.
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
from gls.config.sources.cost_structure import load as load_structure

REGISTRY = DATA_DIR / "inputs" / "input_registry.csv"
# Datos imprescindibles para el primer total de B4; el resto puede esperar (afinan partidas menores o llegan con estudios)
PRIORITY = {"ops.yard.dwell_days", "ops.yard.peak_factor", "ops.yard.density_t_per_m2", "ops.yard.max_utilization", "ops.yard.gross_net",
            "ops.fuel.sea_t_per_day", "ops.fuel.port_t_per_day", "cost.capex.construction_years", "cost.design.berths.origen",
            "cost.design.berths.isla", "cost.design.berths.hub", "net.vessel.roro.loa_m", "net.vessel.multiproposito.loa_m",
            "ops.equip.hours_per_year", "ops.equip.max_utilization", "ops.equip.t_per_move.carga_general", "ops.equip.t_per_move.roro",
            "ops.equip.rs.moves_per_unit", "cost.qty.OX001", "cost.qty.OX002", "cost.qty.OX003", "cost.qty.OX004", "cost.qty.OX006",
            "cost.ratio.cfs_m2_per_tday", "cost.ratio.office_m2_per_tday", "cost.ratio.amenities_m2_per_tday",
            "cost.ratio.abg_m2_per_tday", "net.life.quay.years", "net.life.equipment.years"}
RATIO_UNITS = {"ratio_tday": "por t/día de diseño", "ratio_tday_n": "unidades por t/día de diseño", "ratio_site": "por emplazamiento",
               "ratio_berth": "por atraque", "ratio_barge": "por gabarra"}
OUT = PROJECT_ROOT / "docs" / "b4_costes_unitarios.xlsx"
INPUT_COLS = ["valor", "rango bajo", "rango alto", "fuente del dato", "año del dato", "tipo de dato", "comentario"]
DESIGN = [("ops.yard.dwell_days", "Permanencia media de la carga en patio", "días", "Patio = t/día × permanencia × punta / (densidad × utilización) × bruto/neto"),
          ("ops.yard.peak_factor", "Factor punta del patio", "ratio", "Patio"),
          ("ops.yard.density_t_per_m2", "Densidad de almacenamiento", "t/m²", "Patio"),
          ("ops.yard.max_utilization", "Utilización máxima del patio", "fracción", "Patio"),
          ("ops.yard.gross_net", "Relación superficie bruta / neta", "ratio", "Patio (viales y servicios)"),
          ("ops.fuel.sea_t_per_day", "Consumo del buque en navegación", "t/día", "Combustible del motor principal (OX034)"),
          ("ops.fuel.port_t_per_day", "Consumo del buque en puerto y fondeo", "t/día", "Combustible auxiliar (OX035)"),
          ("cost.mc.seed", "Semilla del sorteo de costes unitarios", "entero", "Reproducibilidad del Monte Carlo de B4"),
          ("cost.capex.construction_years", "Años de obra antes del inicio de la operación", "years", "Calendario de inversión: el CapEx inicial se reparte a partes iguales"),
          ("cost.design.berths.origen", "Atraques en la terminal de Guayaquil", "count", "Muelle, rampas, duques y defensas"),
          ("cost.design.berths.isla", "Atraques en cada isla con atraque directo", "count", "Muelle, rampas, duques y defensas"),
          ("cost.design.berths.hub", "Atraques en el hub de Baltra", "count", "Muelle, rampas, duques y defensas"),
          ("net.vessel.roro.loa_m", "Eslora del buque RoRo de diseño", "m", "Longitud de muelle = eslora × 1,25 × atraques"),
          ("net.vessel.multiproposito.loa_m", "Eslora del buque multipropósito de diseño", "m", "Longitud de muelle"),
          ("net.vessel.lolo.loa_m", "Eslora del portacontenedores de diseño", "m", "Longitud de muelle"),
          ("cost.ratio.site_area_per_yard", "Superficie total del recinto / superficie de patio", "ratio", "Vallado: perímetro = 4 × √superficie"),
          ("cost.ratio.gate_tday_per_lane", "t/día de diseño por carril de acceso", "t/day", "Carriles de la puerta y básculas"),
          ("ops.equip.hours_per_year", "Horas de operación de los equipos al año", "h/year", "Número de grúas y reach stackers"),
          ("ops.equip.max_utilization", "Utilización máxima de los equipos", "fracción", "Número de grúas y reach stackers"),
          ("ops.equip.t_per_move.carga_general", "Toneladas por movimiento en carga general / paletizada", "t/move", "Movimientos de grúa (carga no contenerizada)"),
          ("ops.equip.t_per_move.roro", "Toneladas por unidad Ro-Ro", "t/move", "Movimientos en terminal Ro-Ro"),
          ("ops.equip.rs.moves_per_unit", "Movimientos de reach stacker por unidad (entrada, salida, remociones)", "moves/unit", "Número de reach stackers"),
          ("cost.design.fender_spacing_m", "Separación entre defensas", "m", "Número de defensas (CX020, USD/ud)"),
          ("ops.equip.island.l_per_t", "Litros de gasóleo de equipos y camiones por t en las islas", "l/t", "Combustible en las islas (OX059, USD/l)"),
          ("ops.truck.crossing.t_per_truck", "Toneladas por camión en el cruce del canal de Itabaca", "t/trip", "Cruce del canal (OX064, 50 USD por camión)"),
          ("ops.truck.island.trips_per_t", "Viajes de camión por t en las islas", "trips/t", "Transporte terrestre subcontratado (OX063, USD/viaje)"),
          ("cost.vessel_value.convencional", "Valor del buque convencional (flota actual)", "USD/vessel", "Mantenimiento (OX030) y seguros (OX039) del buque"),
          ("cost.vessel_value.ruta3", "Valor del buque de la Ruta 3", "USD/vessel", "Mantenimiento y seguros del buque"),
          ("cost.vessel_value.roro", "Valor de un buque RoRo nuevo", "USD/vessel", "Mantenimiento y seguros; contraste del margen del armador"),
          ("cost.vessel_value.multiproposito", "Valor de un buque multipropósito nuevo", "USD/vessel", "Mantenimiento y seguros; contraste del margen"),
          ("cost.vessel_value.lolo", "Valor de un portacontenedores nuevo", "USD/vessel", "Mantenimiento y seguros; contraste del margen"),
          ("cost.vessel_value.feeder", "Valor del feeder interislas", "USD/vessel", "Mantenimiento y seguros"),
          ("cost.vessel_value.gabarra", "Valor de una gabarra", "USD/unit", "Mantenimiento de gabarras (OX033)")]


def _alternatives() -> dict[tuple[str, str], list[str]]:
    from gls.config.network_tables import load_network_tables
    from gls.costs.structure import active_items

    tb = load_network_tables()
    use: dict[tuple[str, str], list[str]] = {}
    for k in tb.preset_ids:
        cx, _, _ = active_items(tb, tb.preset(k))
        for r in cx.to_dict("records"):
            use.setdefault((r["id"], r["site"]), []).append(k)
            use.setdefault((r["id"], ""), []).append(k)
    return use


def request() -> pd.DataFrame:
    t = load_structure()
    sites = t["sites"].set_index("site")
    use = _alternatives()
    rows = []
    for r in t["capex"].to_dict("records"):
        alts = sorted(set(use.get((r["id"], ""), [])))
        if not alts:
            continue
        pct = r["qty_key"] == "pct"
        rows.append({"id": f"cost.capex.{r['id']}", "bloque": "CapEx", "grupo": f"{r['categoria']} · {r['grupo']}",
                     "dato": r["partida"] + (" (recargo sobre " + r["pct_base"] + ")" if pct else " — coste unitario"),
                     "unidad": "fracción" if pct else f"USD/{r['unidad']}", "emplazamiento": "todos (genérico)",
                     "alternativas": ", ".join(alts), "cantidad": r["cantidad"],
                     "nota": "Para un coste distinto por emplazamiento, añade una fila con el id terminado en .<sitio>"})
        key = r["qty_key"]
        if key == "reg":                                   # cantidad de ingeniería por emplazamiento (p. ej. dragado)
            for s_ in [x for x in r["sitios"].split(";") if x] or ["sistema"]:
                a_ = sorted(set(use.get((r["id"], s_), [])))
                if a_:
                    rows.append({"id": f"cost.qty.{r['id']}.{s_}", "bloque": "Diseño", "grupo": "Cantidades de ingeniería",
                                 "dato": f"{r['partida']}: cantidad en {sites.loc[s_, 'label'] if s_ in sites.index else 'el sistema'}",
                                 "unidad": r["unidad"], "emplazamiento": s_, "alternativas": ", ".join(a_), "cantidad": "",
                                 "nota": "Cantidad de ingeniería (estudio específico)"})
        elif key.startswith("ratio_"):
            name = key.split(":", 1)[1]
            rows.append({"id": f"cost.ratio.{name}", "bloque": "Diseño", "grupo": "Ratios de dimensionamiento",
                         "dato": f"{r['partida']}: {r['cantidad']}", "unidad": RATIO_UNITS.get(key.split(":")[0], "ratio"),
                         "emplazamiento": "todos", "alternativas": ", ".join(alts), "cantidad": "", "nota": "Un ratio para todos los emplazamientos"})
    for r in t["opex"].to_dict("records"):
        uid = r["unit_cost_id"] or f"cost.opex.{r['id']}"
        if r["driver_key"] == "margin":
            continue
        if r.get("nivel_salarial"):
            uid = f"cost.wage.level.{r['nivel_salarial']}"         # salario por fórmula (medio de Guayaquil × nivel)
        unit = "fracción" if r["driver_key"].startswith("pct") else r["unidad_coste"]
        rows.append({"id": uid, "bloque": "OpEx", "grupo": f"{r['tramo']} · {r['partida']}", "dato": r["subpartida"],
                     "unidad": unit, "emplazamiento": r["tramo"], "alternativas": "todas", "cantidad": r["driver"],
                     "nota": f"{r['comportamiento']}; {r['naturaleza']}; paga {r['actor']}"})
        if r["driver_key"] == "reg":
            rows.append({"id": f"cost.qty.{r['id']}", "bloque": "OpEx", "grupo": "Plantilla y cantidades",
                         "dato": f"{r['subpartida']}: cantidad (FTE, puestos o m³/año)", "unidad": r["driver"],
                         "emplazamiento": r["tramo"], "alternativas": "todas", "cantidad": "", "nota": r["comportamiento"]})
        if r["qty_factor"].startswith("cost.qty"):
            rows.append({"id": r["qty_factor"], "bloque": "OpEx", "grupo": "Plantilla y cantidades",
                         "dato": f"{r['subpartida']}: factor por unidad del driver", "unidad": "por buque / por viaje",
                         "emplazamiento": r["tramo"], "alternativas": "todas", "cantidad": "", "nota": ""})
    life = pd.read_csv(DATA_DIR / "inputs" / "costs" / "useful_life.csv", dtype=str, keep_default_na=False)
    for r in life.to_dict("records"):
        if r["registry_id"]:
            rows.append({"id": r["registry_id"], "bloque": "CapEx", "grupo": "Vida útil", "dato": f"Vida útil: {r['notes']}",
                         "unidad": "años", "emplazamiento": "", "alternativas": "todas", "cantidad": "", "nota": "Reposición"})
    for pid, name, unit, use_ in DESIGN:
        rows.append({"id": pid, "bloque": "Diseño", "grupo": "Dimensionamiento y consumos", "dato": name, "unidad": unit,
                     "emplazamiento": "", "alternativas": "todas", "cantidad": "", "nota": use_})
    df = pd.DataFrame(rows).drop_duplicates("id")
    reg = pd.read_csv(REGISTRY, dtype=str, keep_default_na=False).set_index("id")
    df["valor de hoy en el registro"] = [reg.loc[i, "base"] if i in reg.index else "" for i in df["id"]]
    df["prioridad"] = ["imprescindible" if i in PRIORITY else "puede esperar" for i in df["id"]]
    return df


def template(out: Path = OUT) -> Path:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    df = request()
    for c in INPUT_COLS:
        df[c] = ""
    intro = pd.DataFrame({"Costes unitarios de B4": [
        "Rellena la columna «valor» (y si puedes, rango bajo y alto: el modelo los sortea como triangular). Lo que dejes vacío queda "
        "en NaN y la partida sale como pendiente; nunca se pone a cero.",
        "USD constantes del año base de precios. «tipo de dato»: verificado, estimado o supuesto. «fuente del dato» y «año» son obligatorios.",
        "CapEx: coste unitario genérico por partida. Si un emplazamiento cuesta distinto (por ejemplo, islas frente a Guayaquil), añade "
        "una fila con el id terminado en el emplazamiento (cost.capex.CX017.sc). Las cantidades de ingeniería van por emplazamiento.",
        "OpEx: un coste unitario por línea con la unidad indicada; la cantidad la pone el modelo (B1, B2, B3) salvo en las filas "
        "«Plantilla y cantidades» (FTE, puestos, m³ de dragado).",
        "Recargos y porcentajes en fracción (0,10 = 10 %).",
        "Empieza por la hoja «Pendientes»: solo lo que falta, con los imprescindibles primero. Las cantidades salen de ratios por t/día de "
        "diseño: un ratio sirve para todos los emplazamientos.",
        "Carga: python -m gls.config.sources.cost_inputs cargar <este archivo>."]})
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        intro.to_excel(xw, sheet_name="Instrucciones", index=False)
        pend = df[df["valor de hoy en el registro"] == ""].sort_values(["prioridad", "bloque"], key=lambda c: c.map(
            {"imprescindible": 0, "puede esperar": 1}).fillna(c) if c.name == "prioridad" else c)
        pend.to_excel(xw, sheet_name="Pendientes", index=False)
        for blk in ("CapEx", "OpEx", "Diseño"):
            df[df["bloque"] == blk].drop(columns="bloque").to_excel(xw, sheet_name=blk, index=False)
        wb = xw.book
        wb["Instrucciones"].column_dimensions["A"].width = 150
        for row in wb["Instrucciones"].iter_rows(min_row=2):
            row[0].alignment = Alignment(wrap_text=True, vertical="top")
        for name in ("Pendientes", "CapEx", "OpEx", "Diseño"):
            ws = wb[name]
            ws.freeze_panes = "C2"
            ws.auto_filter.ref = ws.dimensions
            for j, cell in enumerate(ws[1], 1):
                inp = cell.value in INPUT_COLS
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="F2B134" if inp else "1F3864")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                width = max(len(str(c.value or "")) for c in ws[get_column_letter(j)])
                ws.column_dimensions[get_column_letter(j)].width = min(max(10, width + 2), 50)
                if inp:
                    for c in ws[get_column_letter(j)][1:]:
                        c.fill = PatternFill("solid", fgColor="FFF4D6")
            for row in ws.iter_rows(min_row=2):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
    return out


def _num(v) -> float:
    try:
        x = float(v)
        return x if not math.isnan(x) else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def load(path, today: date | None = None) -> list[str]:
    today = today or date.today()
    req = request().set_index("id")
    new = {}
    for sh in ("Pendientes", "CapEx", "OpEx", "Diseño"):
        try:
            x = pd.read_excel(path, sheet_name=sh, dtype=object)
        except ValueError:
            continue
        for r in x.to_dict("records"):
            v = _num(r.get("valor"))
            if math.isnan(v) or not str(r.get("id") or "").strip():
                continue
            new[str(r["id"]).strip()] = (r, v)
    txt = REGISTRY.read_text(encoding="utf-8")
    rows = list(csv.reader(io.StringIO(txt)))
    head = rows[0]
    ix = {c: i for i, c in enumerate(head)}
    log, done = [], set()

    def fill(row, r, v, pid):
        lo, hi = _num(r.get("rango bajo")), _num(r.get("rango alto"))
        f = lambda x: "" if math.isnan(x) else f"{x:g}"
        row[ix["base"]], row[ix["low"]], row[ix["high"]] = f(v), f(lo), f(hi)
        row[ix["distribution"]] = "triangular" if not (math.isnan(lo) or math.isnan(hi)) else "fixed"
        row[ix["source"]] = str(r.get("fuente del dato") or "ALG (hoja de costes unitarios)")
        yr = _num(r.get("año del dato"))
        row[ix["year"]] = "" if math.isnan(yr) else str(int(yr))
        st = str(r.get("tipo de dato") or "").strip().lower()
        row[ix["status"]] = st if st in ("verificado", "estimado", "supuesto") else "supuesto"
        row[ix["updated"]] = today.isoformat()
        if str(r.get("comentario") or "").strip() not in ("", "nan"):
            row[ix["notes"]] = str(r["comentario"])
        log.append(f"{pid} = {v:g}")

    for row in rows[1:]:
        if row and row[0] in new:
            r, v = new[row[0]]
            fill(row, r, v, row[0])
            done.add(row[0])
    for pid, (r, v) in new.items():
        if pid in done:
            continue
        meta = req.loc[pid] if pid in req.index else None
        row = [""] * len(head)
        row[ix["id"]] = pid
        row[ix["module"]] = "costs" if pid.startswith("cost.") else ("network" if pid.startswith("net.") else "operations")
        row[ix["name"]] = str(meta["dato"]) if meta is not None else pid
        row[ix["description"]] = str(meta["grupo"]) if meta is not None else ""
        row[ix["unit"]] = str(meta["unidad"]) if meta is not None else str(r.get("unidad") or "")
        row[ix["island"]], row[ix["category"]] = "all", "all"
        row[ix["editable_by"]] = "ALG"
        row[ix["capex_method"]] = "na"
        fill(row, r, v, pid)
        rows.append(row)
    b = io.StringIO()
    csv.writer(b, lineterminator="\r\n").writerows(rows)
    REGISTRY.write_bytes(b.getvalue().encode("utf-8"))
    return log


def upsert(entries: dict[str, dict], today: date | None = None) -> list[str]:
    """Escribe o actualiza parámetros en el registro (CRLF). Cada entrada: base y, opcionales, low, high, unit, name,
    description, source, year, status, method, notes, module. Con low y high la distribución es triangular."""
    today = today or date.today()
    rows = list(csv.reader(io.StringIO(REGISTRY.read_text(encoding="utf-8"))))
    head = rows[0]
    ix = {c: i for i, c in enumerate(head)}
    have = {r[0]: r for r in rows[1:] if r}
    f = lambda x: "" if x is None or (isinstance(x, float) and math.isnan(x)) else (f"{x:g}" if isinstance(x, (int, float)) else str(x))
    log = []
    for pid, e in entries.items():
        row = have.get(pid)
        if row is None:
            row = [""] * len(head)
            row[ix["id"]] = pid
            row[ix["module"]] = e.get("module") or ("costs" if pid.startswith("cost.") else
                                                    "network" if pid.startswith("net.") else "operations")
            row[ix["island"]], row[ix["category"]] = "all", "all"
            row[ix["editable_by"]], row[ix["capex_method"]] = "ALG", "na"
            rows.append(row)
        for k in ("name", "description", "unit", "source", "status", "method", "notes"):
            if e.get(k) not in (None, ""):
                row[ix[k]] = str(e[k])
        lo, hi = e.get("low"), e.get("high")
        if lo is not None and hi is not None and not (math.isnan(lo) or math.isnan(hi)):
            lo, hi = min(lo, hi), max(lo, hi)
            row[ix["distribution"]] = "triangular" if lo < hi else "fixed"
        else:
            lo = hi = None
            row[ix["distribution"]] = "fixed"
        row[ix["base"]], row[ix["low"]], row[ix["high"]] = f(e["base"]), f(lo), f(hi)
        row[ix["year"]] = f(e.get("year"))
        row[ix["updated"]] = today.isoformat()
        log.append(f"{pid} = {f(e['base'])}" + (f" ({f(lo)}–{f(hi)})" if lo is not None and lo != hi else ""))
    b = io.StringIO()
    csv.writer(b, lineterminator="\r\n").writerows(rows)
    REGISTRY.write_bytes(b.getvalue().encode("utf-8"))
    return log


def load_structure_values(path, source: str, year: int, status: str = "supuesto",
                          unit_fix: dict[str, str] | None = None) -> dict[str, dict]:
    """Valores escritos por ALG en la hoja de revisión de la estructura (columnas de valor, mínimo y máximo, en cualquier
    orden: bajo y alto se ordenan). Devuelve entradas para `upsert`."""
    unit_fix = unit_fix or {}
    x = pd.read_excel(path, sheet_name=None, dtype=object)
    out = {}
    t = load_structure()
    alias = {r["id"]: r["unit_cost_id"] for r in t["opex"].to_dict("records") if r.get("unit_cost_id")}
    for sheet, prefix, unit_col, label_col in (("CapEx", "cost.capex.", "Unidad", "Partida"),
                                               ("OpEx", "cost.opex.", "Unidad del coste unitario", "Subpartida")):
        df = x[sheet]
        vcol = next(c for c in df.columns if str(c).strip().lower().startswith("valor"))
        rng = [c for c in df.columns if str(c).strip().lower().startswith(("máximo", "maximo", "mínimo", "minimo"))]
        for r in df.to_dict("records"):
            v = _num(r.get(vcol))
            if math.isnan(v):
                continue
            a, b = (_num(r.get(c)) for c in rng[:2])
            iid = str(r["Id"]).strip()
            pid = alias.get(iid) or prefix + iid
            out[pid] = {"base": v, "low": a, "high": b, "unit": unit_fix.get(iid, str(r.get(unit_col) or "")),
                        "name": str(r.get(label_col) or ""), "description": f"B4 {sheet} {iid}", "source": source,
                        "year": year, "status": status}
    return out


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "cargar":
        for line in load(sys.argv[2]):
            print(line)
    else:
        print(template(Path(sys.argv[2]) if len(sys.argv) > 2 else OUT))
