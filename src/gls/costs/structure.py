"""Activación de la estructura de costes para una configuración de red: qué partidas aplican y dónde.

Las condiciones vienen de los CSV de `data/inputs/costs/`:
- emplazamiento (`cost_sites.activa_si`): `decisión=op1|op2`, varias alternativas con `||`; `nunca` y `por_decidir`
  desactivan (el segundo queda anotado como decisión pendiente);
- partida (`capex_structure.requiere`): vacío u `obra nueva` → siempre que el emplazamiento esté activo; una capacidad
  de la red (`atraque`, `atraque_directo`, `rampa_roro`, `grua_lolo`, `almacen`, `paletizado`) que las decisiones
  elegidas den en el nodo del emplazamiento; `offshore` (operación con gabarras en esa isla), `hub`, `mejora_muelle`, o
  una condición `decisión=opción`. Cualquier otro texto (`por decidir`, `fuera de perímetro`, …) excluye la partida y
  queda anotado.
"""
from __future__ import annotations

import pandas as pd

from gls.config.network_tables import NetworkTables, matches, parse_when, split
from gls.config.sources.cost_structure import load as load_structure

CAPABILITIES = {"atraque", "atraque_directo", "rampa_roro", "grua_lolo", "almacen", "paletizado"}
ISLAND_OF_SITE = {"sc": "sc", "sz": "sz", "sc_off": "sc", "sz_off": "sz"}            # emplazamiento → sufijo de las decisiones op_/infra_
YARD_TYPE = {"roro": "roro", "lolo": "contenedores", "convencional": "carga_general", "multiproposito": "carga_general"}


def eval_when(expr: str, config: dict[str, str]) -> bool:
    return any(matches(parse_when(part.replace(" ", "")), config) for part in str(expr).split("||") if part.strip())


def capabilities(tables: NetworkTables, config: dict[str, str]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for d, o in config.items():
        try:
            row = tables.option(d, o)
        except KeyError:
            continue
        for p in split(row.get("provides", "")):
            cap, _, node = p.partition("@")
            out.setdefault(node, set()).add(cap)
    return out


def site_active(site: dict, config: dict[str, str]) -> tuple[bool, str]:
    cond = str(site["activa_si"]).strip()
    if cond in ("nunca", ""):
        return False, ""
    if cond == "por_decidir":
        return False, f"Inversión en {site['label']} por decidir (sin decisión en la red)"
    return eval_when(cond, config), ""


def requirement(req: str, site: str, node: str, caps: dict[str, set[str]], config: dict[str, str]) -> tuple[bool, str]:
    """¿Se cumple `requiere` en ese emplazamiento? Devuelve (activa, motivo si se excluye por algo pendiente)."""
    req = str(req).strip()
    if req in ("", "obra nueva"):
        return True, ""
    ok, reasons = False, []
    toks: list[str] = []
    for tok in (x.strip() for x in req.split("|")):
        known = tok in CAPABILITIES or tok in ("offshore", "hub", "mejora_muelle") or "=" in tok
        if toks and "=" in toks[-1] and not known:
            toks[-1] += "|" + tok                         # 'guayaquil=G1|G2': opciones de la misma decisión
        else:
            toks.append(tok)
    for tok in toks:
        if "=" in tok:
            ok |= matches(parse_when(tok), config)
        elif tok in CAPABILITIES:
            ok |= tok in caps.get(node, set())
        elif tok == "offshore":
            isl = ISLAND_OF_SITE.get(site)
            ok |= bool(isl) and str(config.get(f"op_{isl}", "")).startswith("offshore")
        elif tok == "hub":
            ok |= config.get("hub", "ninguno") != "ninguno"
        elif tok == "mejora_muelle":
            isl = ISLAND_OF_SITE.get(site)
            ok |= bool(isl) and config.get(f"infra_{isl}") == "mejora_muelle"
        else:
            reasons.append(tok)
    return ok, ("; ".join(reasons) if reasons and not ok else "")


def yard_type(config: dict[str, str]) -> str:
    return YARD_TYPE.get(config.get("buque_principal", ""), "carga_general")


def active_items(tables: NetworkTables, config: dict[str, str]) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Partidas de CapEx activas (una fila por partida × emplazamiento) y de OpEx, con las notas de lo excluido."""
    t = load_structure()
    cx, ox, sites = t["capex"], t["opex"], t["sites"].set_index("site")
    caps = capabilities(tables, config)
    notes, rows = [], []
    act = {s: site_active({**r, "site": s}, config) for s, r in sites.iterrows()}
    notes += sorted({why for _, (ok, why) in act.items() if why})
    ytype = yard_type(config)
    for r in cx.to_dict("records"):
        sl = split(r["sitios"])
        targets = [s for s in sl if act[s][0]] if sl else [""]
        for s in targets:
            node = sites.loc[s, "node"] if s else ""
            ok, why = requirement(r["requiere"], s, node, caps, config)
            if why:
                notes.append(f"{r['id']} {r['partida']}: excluida ({why})")
            if not ok:
                continue
            if r["qty_key"].startswith("yard_m2.") and r["qty_key"].split(".", 1)[1] != ytype:
                continue                                  # patio de otro tipo de carga
            tramo = sites.loc[s, "tramo"] if s else ("islas" if "islas" in r["grupo"].lower() else "general")
            rows.append({**r, "site": s or "sistema", "node": node, "tramo": tramo})
    if not any(r["site"] != "sistema" for r in rows):          # sin inversión en ningún sitio: tampoco costes indirectos
        rows = [r for r in rows if r["categoria"] != "Costes indirectos"]
    if "aplica_si" in ox.columns:                                # líneas de OpEx que solo existen con cierta operación
        ox = ox[[not c or eval_when(c, config) for c in ox["aplica_si"]]]
    return pd.DataFrame(rows, columns=list(cx.columns) + ["site", "node", "tramo"]), ox.copy(), list(dict.fromkeys(notes))
