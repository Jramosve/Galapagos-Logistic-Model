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
            "alternativa A, flota actual, escenario de turistas orgánico.", "bloqueado": True, "integrado": True,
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
                + (' · <span style="color:#F0A04B">con cambios sin guardar</span>' if dirty else "")
                + (f' · <span style="color:#F0A04B">{len(lib.current_edits())} dato(s) editado(s) en «Datos y fuentes»</span>'
                   if lib.current_edits() else "")
                + f'<br><span class="gls-note">Solución: {sol["name"]} · demanda: {lib.SCENARIO_LABEL.get(sol.get("sc", "base"), sol.get("sc"))}'
                f' · modelo {model_version()}</span></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ cifras clave de un escenario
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
    return {"sc": sc, "year": year, "fleet_ok": fleet_ok, "plan": plan, "ops": r, "reg": reg,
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
    out.append(("incompleto", "Costes (CapEx y OpEx), resultados financieros (TIR, DSCR) y emisiones aún no se calculan: "
                              "el modelo todavía no compara alternativas por coste."))
    if k["lines_missing"]:
        names = ", ".join(lib.LINE_NAME.get(x, x) for x in k["lines_missing"])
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
    order = {"incompleto": 0, "aviso": 1, "dato": 2}
    html = ""
    for lvl, txt in sorted(items, key=lambda x: order[x[0]]):
        lab, col = LEVEL[lvl]
        html += (f'<div style="display:flex;gap:12px;padding:6px 0;border-top:1px solid #EEF2F6;font-size:.88rem">'
                 f'<span class="gls-pill" style="color:{col};background:#F7FAFD;min-width:128px;text-align:center">{lab}</span>'
                 f'<span style="color:#26364A">{txt}</span></div>')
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
        changes.append({"input": "Flota y valores operativos (modo avanzado)", "base": "registro (flota actual)",
                        "ahora": "fijados en B3", "por qué": WHY["flota"], "bloques": AFFECTS["flota"]})
    metrics = []

    def row(name, a, b, unit, dec=0, better="menos"):
        d = b - a if not (math.isnan(a) or math.isnan(b)) else np.nan
        metrics.append({"Cifra": name, "Caso base ALG": f"{lib.fmt(a, dec)} {unit}".strip(), "Este escenario": f"{lib.fmt(b, dec)} {unit}".strip(),
                        "Diferencia": ("—" if math.isnan(d) else f"{'+' if d > 0 else ''}{lib.fmt(d, dec)} {unit}".strip()),
                        "_d": d, "_better": better})
    row(f"Carga {k_cur['year']} (P50)", k_base["demand_p50"], k_cur["demand_p50"], "t/año")
    row("Días medios hasta el patio", k_base["e2e_mean"], k_cur["e2e_mean"], "d", 1)
    for role in sorted(set(k_base["fleet"]) | set(k_cur["fleet"])):
        row(f"Buques · {lib.LINE_NAME.get(role, role)}", k_base["fleet"].get(role, np.nan), k_cur["fleet"].get(role, np.nan), "")
    row("Carga dentro del plazo", 100 * k_base["comp"], 100 * k_cur["comp"], "%", 0, "más")
    row("Intervalos por encima de la autonomía", 100 * k_base["pgap"], 100 * k_cur["pgap"], "%")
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
