"""Estructura de costes de B4 (CBS): partidas de CapEx y OpEx con su cantidad, driver, emplazamiento, actor y naturaleza.

Fuente única: `data/inputs/costs/{capex_structure,opex_structure,cost_sites}.csv`. Aquí solo hay estructura, sin cifras:
los costes unitarios irán al registro (`cost.*`) con fuente y estado cuando ALG los revise.

- CapEx: Infraestructura, Equipamiento, Terreno y Costes indirectos (recargos sobre la base). Sin CapEx de flota: el tramo
  marítimo lleva un margen de operación del armador (`cost.maritime.margin`) que cubre fletamento o amortización. Cada partida lleva
  su cantidad (salida del modelo o cantidad fija de ingeniería), emplazamientos, condición de activación y vida útil.
- OpEx: tramos continente, marítimo e islas con COGS (Personnel expenses, Repair and maintenance, Utilities & fuel,
  Other operating expenses) y Overheads por sociedad (actor), repartidos entre tramos con una clave. Cada línea es fija,
  semifija o variable con su driver, y se marca como coste real o transferencia entre actores (la transferencia no se
  suma en la lente de sistema).

Uso: python -m gls.config.sources.cost_structure [salida.xlsx]  → docs/b4_estructura_costes.xlsx para revisión.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from gls.config.paths import DATA_DIR, PROJECT_ROOT
from gls.contracts import ACTORS

DIR = DATA_DIR / "inputs" / "costs"
OUT = PROJECT_ROOT / "docs" / "b4_estructura_costes.xlsx"
CAPEX_CATS = ("Infraestructura", "Equipamiento", "Terreno", "Costes indirectos")
# resumen de la inversión para el cliente (Javi 17/12/2026): infraestructura / equipos × muelle / tierra, más indirectos
CAPEX_SUMMARY = ("Infraestructura de muelle", "Infraestructura de tierra", "Equipos de muelle", "Equipos de tierra",
                 "Costes indirectos y contingencias")
OPEX_PARTIDAS = ("Personnel expenses", "Repair and maintenance", "Utilities & fuel", "Other operating expenses", "Overheads")
TRAMOS = ("continente", "maritimo", "islas", "sociedad", "general")   # general: la línea del margen
REVIEW = ["¿Aplica? (sí/no)", "Cambio propuesto", "Comentario ALG"]


def capex_summary_map(t: dict[str, pd.DataFrame] | None = None) -> dict[str, str]:
    """Partida de CapEx (id) → grupo del resumen («Infraestructura de muelle», …)."""
    cx = (t or load())["capex"]
    return dict(zip(cx["id"], cx["resumen"])) if "resumen" in cx else {}


def load() -> dict[str, pd.DataFrame]:
    read = lambda n: pd.read_csv(DIR / f"{n}.csv", dtype=str, keep_default_na=False)
    return {"capex": read("capex_structure"), "opex": read("opex_structure"), "sites": read("cost_sites")}


def validate(t: dict[str, pd.DataFrame] | None = None) -> list[str]:
    t = t or load()
    cx, ox, st = t["capex"], t["opex"], t["sites"]
    issues = []
    for name, df in (("capex", cx), ("opex", ox)):
        if df["id"].duplicated().any():
            issues.append(f"{name}: ids repetidos")
        bad = set(df["actor"]) - set(ACTORS)
        if bad:
            issues.append(f"{name}: actores no válidos {sorted(bad)}")
    if set(cx["categoria"]) - set(CAPEX_CATS):
        issues.append(f"capex: categorías no válidas {sorted(set(cx['categoria']) - set(CAPEX_CATS))}")
    if "resumen" in cx and set(cx["resumen"]) - set(CAPEX_SUMMARY):
        issues.append(f"capex: resumen no válido {sorted(set(cx['resumen']) - set(CAPEX_SUMMARY))}")
    if "resumen" in cx and ((cx["categoria"] == "Equipamiento") != cx["resumen"].str.startswith("Equipos")).any():
        issues.append("capex: el resumen de los equipos debe ser «Equipos de …» (y solo el de los equipos)")
    if set(cx["metodo"]) - {"paramétrico", "fijo"}:
        issues.append("capex: método distinto de paramétrico/fijo")
    sites = set(st["site"])
    used = {s for v in cx["sitios"] for s in v.split(";") if s}
    if used - sites:
        issues.append(f"capex: emplazamientos sin definir {sorted(used - sites)}")
    if set(ox["partida"]) - set(OPEX_PARTIDAS) - {"Operating margin"}:
        issues.append("opex: partida fuera de las cinco de ALG")
    if set(ox["tramo"]) - set(TRAMOS):
        issues.append("opex: tramo no válido")
    if ((ox["bloque"] == "Margen") != (ox["tramo"] == "general")).any():
        issues.append("opex: el margen va en una sola línea (tramo general) y el tramo general solo lleva el margen")
    if "margen" in ox and (set(ox["margen"]) - {"0", "1"}):
        issues.append("opex: la columna margen solo admite 0 o 1")
    if "margen" in ox and (ox.loc[ox["naturaleza"] == "transferencia", "margen"] == "1").any():
        issues.append("opex: una transferencia no lleva margen")
    if ((ox["partida"] == "Overheads") != (ox["tramo"] == "sociedad")).any():
        issues.append("opex: los overheads van por sociedad (actor), no por tramo")
    if set(ox["naturaleza"]) - {"coste real", "transferencia"}:
        issues.append("opex: naturaleza distinta de coste real/transferencia")
    if set(ox["comportamiento"]) - {"fijo", "semifijo", "variable"}:
        issues.append("opex: comportamiento no válido")
    return issues


def template(out: Path = OUT) -> Path:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    t = load()
    head = {"capex": {"id": "Id", "categoria": "Categoría", "grupo": "Grupo", "tipo": "Tipo", "partida": "Partida",
                      "partida_en": "Item (EN)", "unidad": "Unidad", "cantidad": "Cantidad (de dónde sale)", "metodo": "Método",
                      "sitios": "Emplazamientos", "requiere": "Se activa con", "vida_util": "Vida útil", "actor": "Actor", "notas": "Notas"},
            "opex": {"id": "Id", "tramo": "Tramo", "bloque": "Bloque", "partida": "Partida", "subpartida": "Subpartida",
                     "subpartida_en": "Sub-item (EN)", "comportamiento": "Fijo / variable", "driver": "Driver",
                     "unidad_coste": "Unidad del coste unitario", "naturaleza": "Coste real o transferencia", "actor": "Actor",
                     "notas": "Notas"}}
    intro = pd.DataFrame({"Estructura de costes de B4 (para revisión de ALG)": [
        "Solo estructura: todavía no hay cifras. Los costes unitarios se pedirán después partida a partida.",
        "CapEx: Infraestructura, Equipamiento, Terreno y Costes indirectos (recargos en %). Sin CapEx de flota: el tramo marítimo lleva un margen de operación del armador (30–40 %) sobre su coste, que cubre el fletamento o la amortización del buque. Cada partida dice de dónde sale su cantidad: "
        "un resultado del modelo (B1, B2, B3 o el diseño de B4) o una cantidad fija de ingeniería por alternativa.",
        "OpEx: tramos continente, marítimo e islas con COGS (Personnel expenses, Repair and maintenance, Utilities & fuel, Other operating expenses). "
        "Los Overheads van por sociedad (concesionario, armador) y se reparten entre tramos con una clave, para no triplicarlos.",
        "Coste real frente a transferencia: el canon, las tasas portuarias o los permisos cobrados por otro actor del sistema son transferencias; "
        "no se suman en la lente de sistema, sí en la del actor que las paga.",
        "Fijo / semifijo / variable: el driver dice qué resultado del modelo mueve la partida, para que el OpEx cambie entre alternativas.",
        "Cómo revisar: en las tres últimas columnas, marca si la partida aplica, propone el cambio (nombre, unidad, driver) y añade comentarios. "
        "Añade filas al final para partidas que falten (deja el Id vacío).",
        "Emplazamientos: la hoja «Emplazamientos» dice cuándo se activa la inversión en cada sitio según las decisiones de la red (B2)."]})
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        intro.to_excel(xw, sheet_name="Instrucciones", index=False)
        for key, sheet in (("capex", "CapEx"), ("opex", "OpEx")):
            df = t[key].rename(columns=head[key])
            for c in REVIEW:
                df[c] = ""
            df.to_excel(xw, sheet_name=sheet, index=False)
        t["sites"].to_excel(xw, sheet_name="Emplazamientos", index=False)
        wb = xw.book
        wb["Instrucciones"].column_dimensions["A"].width = 160
        for row in wb["Instrucciones"].iter_rows(min_row=2):
            row[0].alignment = Alignment(wrap_text=True, vertical="top")
        for ws in (wb["CapEx"], wb["OpEx"], wb["Emplazamientos"]):
            ws.freeze_panes = "B2"
            ws.auto_filter.ref = ws.dimensions
            n = ws.max_column
            for j, cell in enumerate(ws[1], 1):
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="F2B134" if cell.value in REVIEW else "1F3864")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                width = max(len(str(c.value or "")) for c in ws[get_column_letter(j)])
                ws.column_dimensions[get_column_letter(j)].width = min(max(10, width + 2), 55)
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if ws.cell(1, cell.column).value in REVIEW:
                        cell.fill = PatternFill("solid", fgColor="FFF4D6")
            ws.row_dimensions[1].height = 32
    return out


if __name__ == "__main__":
    issues = validate()
    if issues:
        sys.exit("\n".join(issues))
    print(template(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
