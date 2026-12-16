"""Gestión del dashboard para el cliente: escenarios guardados (con el caso base de ALG protegido), versión del modelo,
avisos para leer los resultados y explicación de qué cambia frente al caso base.

Un escenario guarda todo lo que el usuario ha fijado en el dashboard: la solución de B2, la flota de B3 y el valor de
cada control (claves `_keep:` de `lib.sticky`), de modo que al cargarlo B2 y B3 vuelven exactamente a ese estado.
Se guardan en `outputs/escenarios/` (no versionado). El «Caso base ALG» no es un archivo: se construye con los valores
del registro y no se puede sobrescribir ni borrar.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import lib

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "outputs" / "escenarios"
BASE_ID = "caso_base_alg"
BASE_NAME = "Caso base ALG"


# ------------------------------------------------------------------ versión del modelo
@st.cache_data(ttl=300)
def model_version() -> str:
    """Commit corto y fecha del último commit (o «sin control de versiones»)."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h · %cd", "--date=format:%d/%m/%Y %H:%M"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "sin control de versiones"
    except (OSError, subprocess.SubprocessError):
        return "sin control de versiones"


# ------------------------------------------------------------------ escenarios
def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower().translate(str.maketrans("áéíóúñü", "aeiounu"))).strip("_")
    return s or "escenario"


def base_scenario() -> dict:
    return {"id": BASE_ID, "nombre": BASE_NAME, "descripcion": "Situación actual con los valores del registro aprobados por ALG: "
            "alternativa 1 (operativa actual), flota actual y escenario de demanda Base.", "bloqueado": True, "integrado": True,
            "creado": "", "actualizado": "", "version_modelo": model_version(), "widgets": {}, "reset_n": 0,
            "solucion": None, "flota": None, "sc": "base"}


def list_scenarios() -> list[dict]:
    out = [base_scenario()]
    if STORE.exists():
        for f in sorted(STORE.glob("*.json")):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
    return out


def get(sid: str) -> dict | None:
    return next((s for s in list_scenarios() if s["id"] == sid), None)


def _jsonable(v):
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    return None


def snapshot(name: str, description: str = "", based_on: str = "") -> dict:
    """Escenario con el estado actual del dashboard."""
    ss = st.session_state
    sol = ss.get("solucion")
    flota = ss.get("flota")
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    return {"id": _slug(name), "nombre": name, "descripcion": description, "bloqueado": False, "integrado": False,
            "creado": now, "actualizado": now, "version_modelo": model_version(), "basado_en": based_on,
            "widgets": {k: _jsonable(v) for k, v in ss.items() if str(k).startswith("_keep:")},
            "reset_n": int(ss.get("reset_n", 0)), "sc": (sol or {}).get("sc", "base"),
            "ediciones": _jsonable(ss.get(lib.EDITS_KEY, {})),
            "solucion": _jsonable(sol) if sol else None,
            "flota": _jsonable({k: v for k, v in flota.items() if k != "designs"} | {"designs": flota.get("designs", {})}) if flota else None}


def save(sc: dict, overwrite: bool = False) -> tuple[bool, str]:
    if sc["id"] == BASE_ID:
        return False, "El caso base de ALG está protegido: guarda tus cambios con otro nombre."
    old = get(sc["id"])
    if old and old.get("bloqueado"):
        return False, f"«{old['nombre']}» está protegido: guarda con otro nombre."
    if old and not overwrite:
        return False, f"Ya existe un escenario «{old['nombre']}»."
    if old:
        sc["creado"] = old.get("creado", sc["creado"])
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / f"{sc['id']}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    return True, f"Guardado «{sc['nombre']}»."


def delete(sid: str) -> tuple[bool, str]:
    s = get(sid)
    if s is None:
        return False, "No existe."
    if s.get("bloqueado"):
        return False, f"«{s['nombre']}» está protegido."
    (STORE / f"{sid}.json").unlink(missing_ok=True)
    if st.session_state.get("escenario_activo") == sid:
        apply(base_scenario())
    return True, f"Borrado «{s['nombre']}»."


def rename(sid: str, new_name: str) -> tuple[bool, str]:
    s = get(sid)
    if s is None or s.get("bloqueado"):
        return False, "No se puede renombrar un escenario protegido."
    new = dict(s, nombre=new_name, id=_slug(new_name), actualizado=datetime.now().strftime("%d/%m/%Y %H:%M"))
    if new["id"] != sid and get(new["id"]):
        return False, f"Ya existe un escenario «{new_name}»."
    ok, msg = save(new, overwrite=True)
    if ok and new["id"] != sid:
        (STORE / f"{sid}.json").unlink(missing_ok=True)
        if st.session_state.get("escenario_activo") == sid:
            st.session_state["escenario_activo"] = new["id"]
    return ok, msg


def set_locked(sid: str, locked: bool) -> tuple[bool, str]:
    """Proteger o desproteger un escenario guardado (solo en modo avanzado: aprobación de ALG)."""
    s = get(sid)
    if s is None or s.get("integrado"):
        return False, "El caso base de ALG siempre está protegido."
    s["bloqueado"] = locked
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / f"{sid}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return True, ("Protegido" if locked else "Desprotegido") + f" «{s['nombre']}»."


def apply(sc: dict) -> None:
    """Carga un escenario: borra el estado de los controles y pone el del escenario."""
    ss = st.session_state
    for k in [k for k in ss.keys() if str(k).startswith("_keep:")]:
        del ss[k]
    for k, v in sc.get("widgets", {}).items():
        ss[k] = tuple(v) if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) else v
    ss["reset_n"] = int(sc.get("reset_n", 0))
    for k in ("solucion", "flota"):
        ss.pop(k, None)
    if sc.get("solucion"):
        sol = dict(sc["solucion"])
        sol["name"] = sc["nombre"] if sc["id"] != BASE_ID else sol.get("name", BASE_NAME)
        ss["solucion"] = sol
    if sc.get("flota"):
        f = dict(sc["flota"])
        f["key"] = tuple(tuple(x) for x in f["key"])
        ss["flota"] = f
    lib.set_edits(sc.get("ediciones") or {})
    ss["escenario_activo"] = sc["id"]


def active() -> dict:
    sid = st.session_state.get("escenario_activo", BASE_ID)
    return get(sid) or base_scenario()


def banner() -> None:
    """Escenario activo y estado (guardado o con cambios sin guardar)."""
    sc = active()
    sol = lib.solution()
    cur = st.session_state.get("solucion")
    dirty = ((sc.get("solucion") or {}).get("cfg") != (cur or {}).get("cfg") or
             (cur is not None and cur.get("sc", "base") != sc.get("sc", "base")))
    lock = " · protegido" if sc.get("bloqueado") else ""
    st.markdown(f'<div class="gls-status">Escenario: <b>{sc["nombre"]}</b>{lock}'
                + (' · <span style="color:#C99A4B">con cambios sin guardar</span>' if dirty else "")
                + (f' · <span style="color:#C99A4B">{len(lib.current_edits())} dato(s) editado(s) en «Datos y fuentes»</span>'
                   if lib.current_edits() else "")
                + f'<br><span class="gls-note">Solución: {sol["name"]} · demanda: {lib.SCENARIO_LABEL.get(sol.get("sc", "base"), sol.get("sc"))}'
                f' · modelo {model_version()}</span></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ cifras clave de un escenario
CAPEX_PLACE = {"continente": "Guayaquil", "islas": "Galápagos", "general": "Contingencias"}
OPEX_TRAMO = {"continente": "Guayaquil", "maritimo": "Transporte marítimo", "islas": "Galápagos", "general": "Margen"}


def cost_summary(cf, year: int) -> dict:
    """CapEx inicial y OpEx del año (media de las simulaciones, lente de sistema), su reparto por tramo y la cobertura de
    las líneas de coste. El recargo insular (CX072) cuenta en Galápagos. Con alguna línea pendiente el total es NaN."""
    empty = {"capex": np.nan, "opex": np.nan, "capex_known": np.nan, "opex_known": np.nan, "n": 0, "n_ok": 0,
             "capex_by": {}, "opex_by": {}, "by_line": pd.DataFrame()}
    if cf is None or cf.stub or not len(cf.lines):
        return empty
    L = cf.lines
    init = ((L["kind"] == "capex") & (L["replacement"] == "")).to_numpy()
    real = (L["naturaleza"] != "transferencia").to_numpy()
    ok = (L["status"] == "ok").to_numpy()
    yi = cf.years.index(year) if year in cf.years else None
    cap = np.sum(cf.values[:, :, init & real], axis=(1, 2))
    capk = np.sum(np.nan_to_num(cf.values[:, :, init & real & ok]), axis=(1, 2))
    opx = (L["kind"] == "opex").to_numpy() & real
    op = np.sum(cf.values[:, yi, opx], axis=1) if yi is not None else np.full(len(cf.sims), np.nan)
    opk = np.sum(np.nan_to_num(cf.values[:, yi, opx & ok]), axis=1) if yi is not None else op
    m = lambda a: float(np.mean(a)) if np.isfinite(a).all() else np.nan
    place = np.where(L["item"] == "CX072", "islas", L["tramo"]).astype(object)
    capex_by = {lab: m(np.sum(cf.values[:, :, init & real & (place == t)], axis=(1, 2))) for t, lab in CAPEX_PLACE.items()}
    opex_by = ({lab: m(np.sum(cf.values[:, yi, opx & (L["tramo"] == t).to_numpy()], axis=1)) for t, lab in OPEX_TRAMO.items()}
               if yi is not None else {})
    # desglose end to end por partida (Javi 16/12/2026): suma de emplazamientos de la misma partida, media de simulaciones
    bl = pd.DataFrame({"Tramo": [CAPEX_PLACE.get(t, t) if k == "capex" else OPEX_TRAMO.get(t, t)
                                 for k, t in zip(L["kind"], place)],
                       "kind": L["kind"].to_numpy(), "Partida": L["label"].to_numpy(),
                       "capex": np.where(init, cf.values.sum(axis=1).mean(axis=0), 0.0),
                       "opex": (cf.values[:, yi, :].mean(axis=0) if yi is not None else np.full(len(L), np.nan))})
    bl = bl[real & (init | opx)]
    bl["valor"] = np.where(bl["kind"] == "capex", bl["capex"], bl["opex"])
    by_line = bl.groupby(["kind", "Tramo", "Partida"], sort=False, dropna=False)["valor"].sum(min_count=1).reset_index()
    return {"capex": m(cap), "opex": m(op), "capex_known": float(np.mean(capk)), "opex_known": float(np.mean(opk)),
            "n": int(len(L)), "n_ok": int(ok.sum()), "capex_by": capex_by, "opex_by": opex_by, "by_line": by_line}


def key_results(sol: dict, flota: dict | None, year: int, n_sims: int = 100) -> dict:
    """Demanda, flota, días hasta el patio y avisos de una solución (con su flota de B3 si la tiene)."""
    key_cfg = tuple(sorted(sol["cfg"].items()))
    fleet_ok = bool(flota) and tuple(tuple(x) for x in flota.get("key", ())) == key_cfg
    ov = {**sol.get("tests", {}), **(flota["overrides"] if fleet_ok else {})}
    sc = sol.get("sc", "base")
    s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                    "dem.vis.noise_sd": 0.079}.items())))
    iy = s["years"].index(year)
    r = lib.ops_sim(sc, key_cfg, sol["family"], year, n_sims, tuple(sorted({k: float(v) for k, v in ov.items()}.items())))
    reg = lib.registry_with(lib.load_scenario(sc).resolved_registry(), ov)
    dem_base = dict(zip(s["islands"], s["island"][:, 0, :].mean(axis=0)))
    dem_y = dict(zip(s["islands"], np.percentile(s["island"][:, iy, :], 50, axis=0)))
    plan = lib.plan_for(reg, sol["cfg"], sol["family"], dem_base, dem_y)
    isl = list(r["islands"])
    w = np.array([dem_y.get(i, 0.0) for i in isl])
    e2e = np.array([np.nanmean(r["e2e"][:, j]) if np.isfinite(r["e2e"][:, j]).any() else np.nan for j in range(len(isl))])
    ok_ = np.isfinite(e2e)
    fleets = {l["role"]: l["fleet"] for l in r["lines"]}
    simulated = set(r["calibration"]["line"]) if not r["calibration"].empty else set()
    cf = lib.cost_run(sc, key_cfg, sol["family"], year, 50, tuple(sorted({k: float(v) for k, v in ov.items()}.items())))
    costs = cost_summary(cf, year)
    d_y = float(np.percentile(s["total"][:, iy], 50))
    costs["opex_per_t"] = costs["opex"] / d_y if d_y else np.nan
    return {"sc": sc, "year": year, "cfg": dict(sol["cfg"]), "costs": costs, "cost_path": lib.cost_path(cf, reg), "fleet_ok": fleet_ok,
            "fleet_origin": (flota or {}).get("origen", "") if fleet_ok else "", "plan": plan, "ops": r, "reg": reg,
            "demand_2025": float(np.percentile(s["total"][:, 0], 50)),
            "demand_p50": float(np.percentile(s["total"][:, iy], 50)), "demand_p90": float(np.percentile(s["total"][:, iy], 90)),
            "e2e_by_island": dict(zip(isl, e2e)), "e2e_mean": float(np.average(e2e[ok_], weights=w[ok_])) if ok_.any() else np.nan,
            "coverage": (sum(w[ok_]) / w.sum()) if w.sum() else np.nan,
            "fleet": {k: v for k, v in fleets.items() if k in simulated}, "fleet_all": fleets,
            "lines_missing": [k for k in fleets if k not in simulated],
            "comp": float(np.nanmean(r["comp"])) if np.isfinite(r["comp"]).any() else np.nan,
            "pgap": float(np.nanmean(r["pgap"])) if np.isfinite(r["pgap"]).any() else np.nan,
            "backlog": float(r["calibration"]["backlog_t"].mean()) if not r["calibration"].empty else np.nan,
            "history": not any("Históricos no disponibles" in n for n in r["notes"])}


# ------------------------------------------------------------------ avisos inteligentes
LEVEL = {"incompleto": ("Resultado incompleto", lib.RED), "aviso": ("Aviso", lib.AMBER), "dato": ("Dato pendiente", lib.GREY)}


def diagnostics(k: dict) -> list[tuple[str, str]]:
    """Avisos en lenguaje de negocio para no leer resultados preliminares como definitivos."""
    out = []
    plan, r = k["plan"], k["ops"]
    out.append(("incompleto", "Resultados financieros (TIR, DSCR, tarifa) y emisiones aún no se calculan: los costes (CapEx y "
                              "OpEx) se comparan, pero todavía no hay ranking de alternativas."))
    if k["lines_missing"]:
        names = ", ".join(line_label(x, k.get("cfg", {})) for x in k["lines_missing"])
        out.append(("incompleto", f"Sin simular por falta de datos de diseño: {names}. Sus islas no tienen días hasta el patio."))
    if plan.status == "inviable":
        out.append(("incompleto", "La combinación elegida no es viable: " + "; ".join(lib.humanize(plan))))
    for rid, why in lib.studies(plan):
        out.append(("dato", f"Requiere estudio: {rid}" + (f" — {why}" if why else "")))
    if not math.isnan(k["comp"]) and k["comp"] < 0.9:
        out.append(("aviso", f"Solo el {k['comp']:.0%} de la carga llega al patio dentro del plazo máximo de servicio.".replace(".0%", "%")))
    if not math.isnan(k["pgap"]) and k["pgap"] > 0.25:
        out.append(("aviso", f"El {k['pgap']:.0%} de los intervalos entre llegadas a una isla supera la autonomía de los perecederos.".replace(".0%", "%")))
    if not math.isnan(k["backlog"]) and k["backlog"] > 1:
        out.append(("aviso", f"La capacidad del buque no basta en algunos zarpes: quedan de media {lib.fmt(k['backlog'])} t en tierra por zarpe."))
    if not k["fleet_ok"]:
        out.append(("dato", "Flota con los valores del registro (calendario actual): no se ha dimensionado en el modo avanzado (B3)."))
    out.append(("dato", "Reparto de la carga por isla provisional (propuesta técnica) hasta tener el dato oficial de la SPTMF."))
    out.append(("dato", "Variabilidad de la carga por escala sin calibrar: faltan pesos por escala (manifiestos)."))
    if not k["history"]:
        out.append(("dato", "Sin históricos SPTMF en este equipo: la incertidumbre de la demanda sale más baja."))
    return out


def show_diagnostics(items: list[tuple[str, str]]) -> None:
    """En la vista estándar (cliente) no se enseñan los datos pendientes ni la falta de datos (Javi 14/12/2026)."""
    order = {"incompleto": 0, "aviso": 1, "dato": 2}
    if st.session_state.get("modo") != "Avanzado":
        items = [(lvl, txt.replace("Sin simular por falta de datos de diseño", "Sin simular en esta versión del modelo"))
                 for lvl, txt in items if lvl != "dato" and not txt.startswith("Resultados financieros")]
    html = ""
    for lvl, txt in sorted(items, key=lambda x: order[x[0]]):
        lab, col = LEVEL[lvl]
        html += (f'<div style="display:flex;gap:12px;padding:6px 0;border-top:1px solid #F1EDE6;font-size:.88rem">'
                 f'<span class="gls-pill" style="color:{col};background:#FAF8F4;min-width:128px;text-align:center">{lab}</span>'
                 f'<span style="color:#1D2A2E">{txt}</span></div>')
    st.markdown(lib.TABLE_CSS + html, unsafe_allow_html=True)


# ------------------------------------------------------------------ explicación de cambios
BLOCKS = ["B1 Demanda", "B2 Red", "B3 Operación", "B4 Costes", "B5 Financiero", "B6 Ambiental"]
WHY = {
    "sc": "El escenario de turistas cambia la población equivalente y, con ella, la carga al año (B1). Más carga pide más "
          "escalas o buques más grandes (B3) y, cuando haya costes, más patio, más flota e inversión (B4–B6).",
    "guayaquil": "La terminal de Guayaquil decide de dónde sale el buque, si hay porteo y con qué productividad carga: cambia "
                 "la rotación y la flota (B3) y la inversión en tierra (B4).",
    "buque_principal": "El tipo de buque fija la velocidad, la capacidad y cómo descarga (con o sin grúas, RoRo): cambia la "
                       "rotación, la flota (B3) y el coste del buque (B4).",
    "itinerario": "El itinerario decide si cada viaje hace una o dos islas: cambia la frecuencia por isla, la rotación y la flota (B3).",
    "op_sc": "La forma de descargar en San Cristóbal (fondeo con gabarra, atraque directo o rampa) cambia los días del buque en "
             "la isla (B3) y las obras necesarias (B4).",
    "op_sz": "La forma de descargar en Santa Cruz cambia los días del buque en la isla (B3) y las obras necesarias (B4).",
    "infra_sc": "Las obras en San Cristóbal hacen posible otra forma de descarga y suponen inversión (B4) y estudios.",
    "infra_sz": "Las obras en Santa Cruz hacen posible otra forma de descarga y suponen inversión (B4) y estudios.",
    "hub": "Un hub en Baltra concentra la carga y la reparte con feeder: cambia los plazos de cada isla y la flota (B3) y añade "
           "una terminal nueva (B4).",
    "ruta3": "Cómo se sirve a Isabela y Floreana cambia su frecuencia, sus plazos y la flota de la Ruta 3 o del feeder (B3).",
    "origen_ruta3": "El muelle de salida de la Ruta 3 cambia su porteo y su productividad de carga (B3) y su coste (B4).",
    "flota_transbordo": "Las gabarras nuevas aceleran la descarga en fondeo (B3) y suponen inversión (B4).",
    "flota": "La flota y los valores operativos fijados en el modo avanzado cambian la rotación, la espera y los plazos (B3), "
             "y con ellos el coste de operación (B4).",
}
AFFECTS = {"sc": BLOCKS, "flota": BLOCKS[2:]}


def explain(cur: dict, base: dict, k_cur: dict, k_base: dict) -> tuple[list[dict], list[dict]]:
    """(cambios de input con su explicación y bloques afectados, cambios en las cifras clave)."""
    tb = lib.tables()
    changes = []
    if cur.get("sc") != base.get("sc"):
        changes.append({"input": "Escenario de turistas", "base": lib.SCENARIO_LABEL.get(base.get("sc"), base.get("sc")),
                        "ahora": lib.SCENARIO_LABEL.get(cur.get("sc"), cur.get("sc")), "por qué": WHY["sc"], "bloques": AFFECTS["sc"]})
    for d in tb.decision_names:
        a, b = base["cfg"].get(d), cur["cfg"].get(d)
        if a != b:
            changes.append({"input": lib.DECISION_LABEL.get(d, d), "base": tb.option(d, a)["label"], "ahora": tb.option(d, b)["label"],
                            "por qué": WHY.get(d, ""), "bloques": BLOCKS[1:]})
    if k_cur["fleet_ok"]:
        auto = k_cur.get("fleet_origin") == "modo estándar"
        changes.append({"input": "Flota y servicio" if auto else "Flota y valores operativos (modo avanzado)",
                        "base": "flota y calendario de hoy",
                        "ahora": "dimensionada por el modelo para la carga del año" if auto else "fijados en B3",
                        "por qué": WHY["flota"], "bloques": AFFECTS["flota"]})
    metrics = []

    def row(name, a, b, unit, dec=0, better="menos"):
        d = b - a if not (math.isnan(a) or math.isnan(b)) else np.nan
        metrics.append({"Cifra": name, "Caso base ALG": f"{lib.fmt(a, dec)} {unit}".strip(), "Este escenario": f"{lib.fmt(b, dec)} {unit}".strip(),
                        "Diferencia": ("—" if math.isnan(d) else f"{'+' if d > 0 else ''}{lib.fmt(d, dec)} {unit}".strip()),
                        "_d": d, "_better": better})
    row(f"Carga {k_cur['year']} (P50)", k_base["demand_p50"], k_cur["demand_p50"], "t/año")
    row("Días medios hasta el patio", k_base["e2e_mean"], k_cur["e2e_mean"], "d", 1)
    for role in sorted(set(k_base["fleet"]) | set(k_cur["fleet"])):
        row(f"Buques · {line_label(role, cur['cfg'])}", k_base["fleet"].get(role, np.nan), k_cur["fleet"].get(role, np.nan), "")
    row("Carga dentro del plazo", 100 * k_base["comp"], 100 * k_cur["comp"], "%", 0, "más")
    row("Intervalos por encima de la autonomía", 100 * k_base["pgap"], 100 * k_cur["pgap"], "%")
    cb, cc = k_base["costs"], k_cur["costs"]
    row("Inversión inicial", cb["capex"] / 1e6, cc["capex"] / 1e6, "M USD reales")
    row(f"Coste de operación {k_cur['year']}", cb["opex"] / 1e6, cc["opex"] / 1e6, "M USD reales/año", 1)
    row("Coste de operación por tonelada", cb.get("opex_per_t", np.nan), cc.get("opex_per_t", np.nan), "USD reales/t")
    return changes, metrics



def save_box(where: str) -> None:
    """Guardar el estado actual como escenario desde B2 o B3 (para compararlo después)."""
    with st.expander("Guardar esta solución como escenario (para compararla en «Comparar alternativas»)"):
        c = st.columns([2, 3, 1])
        nm = c[0].text_input("Nombre del escenario", key=f"save:{where}:name")
        ds = c[1].text_input("Descripción", key=f"save:{where}:desc")
        if c[2].button("Guardar", key=f"save:{where}:btn", width="stretch"):
            if not nm.strip():
                st.toast("Pon un nombre al escenario.")
            else:
                ok, msg = save(snapshot(nm.strip(), ds, based_on=active()["nombre"]), overwrite=st.session_state.get(f"save:{where}:over", False))
                if ok:
                    st.session_state["escenario_activo"] = _slug(nm.strip())
                st.toast(msg)
        st.checkbox("Sobrescribir si ya existe (no aplica a escenarios protegidos)", key=f"save:{where}:over")


# ------------------------------------------------------------------ flota automática (modo estándar)
CURRENT_FLEET = {"principal": ["fusion_actual", "isla_de_la_plata"], "ruta3": ["isabella_actual", "paola"]}   # ALG, 24/11/2026
CURRENT_TYPE = {"principal": "multiproposito", "ruta3": "ruta3"}
CV_ID = {"principal": "ops.sptmf.r12.payload_cv", "ruta3": "ops.sptmf.r3.payload_cv"}


def auto_fleet(sol: dict, year: int, q: int, buques: str, criterio: str, every_days, every_days_r3: float = 14.0,
               speed_new: float = 9.12) -> tuple[dict, list[dict]]:
    """Flota de cada línea sin pasar por B3: con los buques de hoy o con buques nuevos que el modelo dimensiona.

    - criterio «escalas»: el buque sale cada `every_days` (Ruta 3: `every_days_r3`) y lleva la carga acumulada en ese tiempo;
      `every_days` puede ser un dict {línea: días} (troncal, Ruta 3, feeder), que manda sobre `every_days_r3`;
    - criterio «servicio»: las escalas mínimas que cumplen el intervalo máximo del requisito (registro).
    Buques nuevos: el menor candidato del catálogo de su tipo que cubre la carga de diseño y cabe en sus puertos; si no hay,
    un buque a medida con la velocidad `speed_new` (dato del usuario). Devuelve (estado de flota como el de B3, filas)."""
    import math as _m

    from gls.operations import fleet_opt as fo

    sc = sol.get("sc", "base")
    reg = lib.registry_with(lib.load_scenario(sc).resolved_registry(), sol.get("tests", {}))
    g = lambda pid, d=float("nan"): float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else d
    s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                    "dem.vis.noise_sd": 0.079}.items())))
    iy = s["years"].index(year)
    dem_base = dict(zip(s["islands"], s["island"][:, 0, :].mean(axis=0)))
    dem_y = dict(zip(s["islands"], np.percentile(s["island"][:, iy, :], q, axis=0)))
    plan, lines, _ = lib.plan_and_lines(reg, sol["cfg"], sol["family"], dem_base, dem_y)
    cat = lib.catalog()
    t_teu = g("net.unit.t_per_teu")
    num = lambda v: float(v) if str(v) not in ("", "nan", "None") else float("nan")
    specs = [fo.VesselSpec(r.id, r.label, r.type, num(r.capacity_t) if str(r.capacity_t) not in ("", "nan") else num(r.capacity_teu) * t_teu,
                           num(r.speed_kn), num(r.capacity_teu), num(r.draft_m), num(r.loa_m)) for r in cat.itertuples()]
    u, z = g("ops.design.max_load_factor"), g("ops.design.peak_z")
    ov, rows, designs, ok_lines = {}, [], {}, []
    for ln in lines:
        role = ln.role
        base_id = f"{role}.{ln.origin}.{ln.origin_option}"
        lp = ln.load_t_per_day if not _m.isnan(ln.load_t_per_day) else g(f"ops.loadprod.{base_id}.t_per_day")
        peak = 1 + z * g(CV_ID.get(role, "ops.sptmf.r12.payload_cv"))
        max_h = g("ops.contour.ruta3.max_headway_days", 18.0) if role == "ruta3" else g("ops.contour.max_headway_days")
        if isinstance(every_days, dict):
            H = float(every_days.get(role, every_days_r3 if role == "ruta3" else every_days.get("principal", 7.0)))
        else:
            H = every_days_r3 if role == "ruta3" else every_days
        H = H if criterio == "escalas" else max_h
        n_calls = 365 / H if criterio == "escalas" else _m.ceil(365 / max_h - 1e-9)
        nodes = [ln.origin] + [st_.node for p_ in ln.patterns for st_ in p_.stops]
        limits = {n: (g(f"net.node.{n}.draft_m"), g(f"net.node.{n}.max_loa_m")) for n in nodes}
        note = ""
        current = [v for v in specs if v.id in CURRENT_FLEET.get(role, [])]
        use_current = (buques == "actuales" and current and ln.vessel_type == CURRENT_TYPE.get(role)
                       and ln.origin_option == "G0" or (buques == "actuales" and role == "ruta3" and current and ln.vessel_type == "ruta3"))
        if buques == "actuales" and not use_current:
            note = "los buques de hoy no sirven para esta solución (otro tipo de buque o de terminal): se dimensiona uno nuevo"
        if use_current:
            caps = [v.capacity_t for v in current if not _m.isnan(v.capacity_t)]
            unknown = [v.label.split(" (")[0] for v in current if _m.isnan(v.capacity_t)]
            vessel = fo.VesselSpec(current[0].id, " + ".join(v.label.split(" (")[0] for v in current), current[0].type,
                                   min(caps) if caps and not unknown else float("nan"), current[0].speed_kn)
            d = fo.evaluate_fleet(ln, dem_y, vessel, n_calls, float(len(current)), lp, u, peak, max_h)
            if unknown:
                note = "capacidad pendiente de " + ", ".join(unknown) + ": no se comprueba si la carga cabe"
        else:
            pool = [v for v in specs if v.type == ln.vessel_type and not fo.port_fit(v, nodes, limits)
                    and not _m.isnan(v.capacity_t) and not _m.isnan(v.speed_kn)]
            need, d2 = fo.solve_for_calls(ln, dem_y, n_calls, pool, lp, u, peak, max_h)
            if d2 is not None:
                d = d2
                vessel = next(v for v in pool if v.label == d2.vessel)
            else:
                v_reg = g(f"net.vessel.{ln.vessel_type}.speed_kn", float("nan"))   # velocidad del tipo en el registro (Javi 16/12/2026)
                vessel = fo.VesselSpec("a_medida", f"Buque a medida de {lib.fmt(need)} t", ln.vessel_type, need,
                                       v_reg if v_reg == v_reg else speed_new)
                d = fo.evaluate(ln, dem_y, vessel, n_calls, lp, u, peak, max_h)
                note = (note + "; " if note else "") + "sin buque candidato de su tipo en el catálogo: buque a medida (teórico)"
        ok = d.feasible_capacity and d.feasible_service and not _m.isnan(d.fleet)
        rows.append({"Línea": line_label(role, sol["cfg"]), "Frecuencia (días)": d.headway_days, "Carga por escala (t)": d.cargo_per_call_t,
                     "Capacidad necesaria (t)": d.design_cargo_t / u if u else float("nan"), "Buque": d.vessel,
                     "Rotación (d)": d.rotation_days, "Buques": d.fleet, "Espera por viaje (d)": d.wait_origin_days,
                     "Estado": "cumple" if ok else ("no cumple: " + (d.binding or "faltan datos")), "Nota": note})
        if not ok:
            continue
        ok_lines.append(role)
        designs[line_label(role, sol["cfg"])] = {"modo": f"{buques} · {criterio}", **d.as_dict()}
        vt = ln.vessel_type
        for st_ in ln.patterns[0].stops:
            # ritmo del medio de descarga (el tope de los camiones se vuelve a aplicar al construir las líneas)
            prod = st_.landside.equip_t_per_day if st_.landside is not None else st_.prod_t_per_day
            if st_.islands and not _m.isnan(prod):
                ov[f"ops.prod.{role}.{st_.node}.{st_.option}.t_per_day"] = prod
        ov.update({f"ops.sched.{base_id}.headway_days": d.headway_days, f"ops.sched.{base_id}.fleet": d.fleet,
                   f"ops.load.{base_id}.days": d.load_days, f"ops.loadprod.{base_id}.t_per_day": lp,
                   f"net.vessel.{vt}.capacity_t": d.capacity_t, f"net.vessel.{vt}.payload_t": d.cargo_per_call_t,
                   f"net.vessel.{vt}.speed_kn": vessel.speed_kn})
    ov = {k: float(v) for k, v in {**sol.get("tests", {}), **ov}.items() if not (isinstance(v, float) and _m.isnan(v))}
    flota = {"key": tuple(sorted(sol["cfg"].items())), "sc": sc, "year": year, "q": q, "overrides": ov, "lines": ok_lines,
             "designs": designs, "origen": "modo estándar"}
    return flota, rows


# ------------------------------------------------------------------ nombres de las líneas según la alternativa
HUB_NAME = {"feeder_desde_sc": "San Cristóbal", "feeder_desde_itabaca": "Itabaca", "feeder_desde_ayora": "Puerto Ayora"}


def line_label(role: str, cfg: dict | None = None) -> str:
    """Nombre de la línea tal como la ve el cliente: depende de la alternativa (operativa actual: rutas separadas;
    hub en Baltra: troncal a Baltra y feeder; cadena 4: troncal directo y feeder desde el hub de San Cristóbal)."""
    cfg = cfg or {}
    hub = cfg.get("hub", "ninguno") not in ("", "ninguno", None)
    r3 = str(cfg.get("ruta3", ""))
    if role == "principal":
        if hub:
            return "Troncal a Baltra"
        return "Troncal a San Cristóbal y Santa Cruz" if r3.startswith("feeder_desde_") else "Rutas 1-2"
    if role == "feeder":
        return "Feeder desde Baltra" if hub or r3 == "feeder_desde_hub" else f"Feeder desde {HUB_NAME.get(r3, 'el hub insular')}"
    if role == "ruta3":
        return "Ruta 3 (Isabela y Floreana)"
    return role


# ------------------------------------------------------------------ flota por defecto (dimensionada por el modelo)
@st.cache_data(show_spinner="Dimensionando la flota de cada línea…", max_entries=64)
def _default_fleet(sc: str, cfg_items: tuple, family: str, tests_items: tuple, preset: str, year: int, freq: float):
    sol = {"preset": preset, "cfg": dict(cfg_items), "family": family, "tests": dict(tests_items), "sc": sc, "name": preset}
    flota, rows = auto_fleet(sol, year, 50, "nuevos", "escalas", freq, freq)
    return flota, rows


def frequency(sol: dict) -> float:
    """Frecuencia de escalas de la solución (días): la del cliente si la fijó; si no, la del requisito del registro."""
    reg = lib.load_scenario(sol.get("sc", "base")).resolved_registry()
    return float(sol.get("tests", {}).get(FREQ_ID, reg.get(FREQ_ID)))


FREQ_ID = "ops.contour.max_headway_days"


def default_fleet(sol: dict, year: int, today_for_1: bool = True) -> tuple[dict | None, list[dict]]:
    """Flota con la que el cliente ve cada alternativa si no ha fijado otra. Todas las líneas (troncal, feeder y Ruta 3)
    salen con la misma frecuencia (`FREQ_ID`, la del cliente) y el modelo dimensiona los buques nuevos para la carga P50
    del año: el número de buques es un resultado (comparación homogénea, Javi 16/12/2026). Con `today_for_1`, la operativa
    actual (alternativa 1) va con los buques y el calendario de hoy (registro)."""
    if today_for_1 and str(sol.get("family", "")) == "1":
        return None, []
    tests = tuple(sorted((k, float(v)) for k, v in sol.get("tests", {}).items()))
    return _default_fleet(sol.get("sc", "base"), tuple(sorted(sol["cfg"].items())), str(sol["family"]), tests,
                          str(sol.get("preset", "")), int(year), frequency(sol))


def fleet_for(sol: dict, year: int) -> dict | None:
    """La flota fijada por el usuario (paso 3 de «Configurar escenario» o B3) si es de esta solución; si no, la de por defecto."""
    f = st.session_state.get("flota")
    if f and tuple(tuple(x) for x in f.get("key", ())) == tuple(sorted(sol["cfg"].items())):
        return f
    return default_fleet(sol, year)[0]


# ------------------------------------------------------------------ líneas de servicio (para la cadena y «Flota y servicio»)
def service(sol: dict, flota: dict | None, year: int) -> dict:
    """Plan de B2 y líneas de B3 de la solución con su flota (overrides) y la carga P50 del año por isla y categoría."""
    key_cfg = tuple(sorted(sol["cfg"].items()))
    fleet_ok = bool(flota) and tuple(tuple(x) for x in flota.get("key", ())) == key_cfg
    ov = {**sol.get("tests", {}), **(flota["overrides"] if fleet_ok else {})}
    sc = sol.get("sc", "base")
    reg = lib.registry_with(lib.load_scenario(sc).resolved_registry(), ov)
    s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                    "dem.vis.noise_sd": 0.079}.items())))
    iy = s["years"].index(year)
    dem_base = dict(zip(s["islands"], s["island"][:, 0, :].mean(axis=0)))
    dem_y = dict(zip(s["islands"], np.percentile(s["island"][:, iy, :], 50, axis=0)))
    plan, lines, _ = lib.plan_and_lines(reg, sol["cfg"], sol["family"], dem_base, dem_y)
    cat_y = s["cat"][iy] if np.ndim(s["cat"]) == 2 else s["cat"]
    cat_share = dict(zip(s["cats"], np.asarray(cat_y) / np.nansum(cat_y)))
    return {"plan": plan, "lines": lines, "reg": reg, "dem_y": dem_y, "cat_share": cat_share}


def route_text(ln) -> str:
    """Recorrido de una línea: origen → escalas → origen."""
    stops = [lib.NODE_SHORT.get(s.node, lib.node_name(s.node)) for s in ln.patterns[0].stops]
    o = lib.NODE_SHORT.get(ln.origin, lib.node_name(ln.origin))
    return " → ".join([o, *stops, o])
