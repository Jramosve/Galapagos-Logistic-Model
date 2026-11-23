"""Funciones de datos del dashboard. Solo lectura del modelo `gls`: aquí no hay parámetros.

Las coordenadas de los nodos son esquemáticas (presentación del mapa), no datos del modelo.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import streamlit as st

from gls.checks.runner import run_all
from gls.config.network_tables import load_network_tables
from gls.config.paths import PROJECT_ROOT
from gls.config.registry import Param, Registry
from gls.config.scenario import load_scenario
from gls.config.vocab import DESTINATION_ISLANDS
from gls.network import run as network_run
from gls.network.engine import evaluate
from gls.orchestrator import run_demand

BLUE, LIGHT, GREY, RED, GREEN, AMBER = "#0B3D91", "#5B8FD9", "#8A94A6", "#C0392B", "#2E8B57", "#D68910"
ISLAND_LABEL = {"santa_cruz": "Santa Cruz", "san_cristobal": "San Cristóbal", "isabela": "Isabela", "floreana": "Floreana"}
SCENARIO_LABEL = {"base": "Turistas orgánico (base)", "turistas_bajo": "Turistas bajo", "turistas_limitado": "Turistas limitado",
                  "sensibilidad_regresion_pib": "Sensibilidad: regresión con el PIB",
                  "sensibilidad_regresion_sin_2023": "Sensibilidad: regresión sin 2023"}
STATUS_COLOR = {"viable": GREEN, "condicionado_inversion": AMBER, "requiere_estudio": LIGHT, "inviable": RED}
STATUS_LABEL = {"viable": "Viable", "condicionado_inversion": "Condicionado a inversión",
                "requiere_estudio": "Requiere estudio", "inviable": "Inviable"}
# Posición esquemática para el mapa (no geográfica; Guayaquil a la derecha y a escala comprimida).
NODE_XY = {
    "puertogal": (10.0, 3.2), "caraguay": (10.0, 2.2), "gye_terminal_nueva": (10.0, 1.2),
    "sc_fondeo": (6.4, 1.6), "sc_muelle": (5.6, 1.6), "sc_desconsolidacion": (5.6, 2.6),
    "itabaca_fondeo": (4.0, 4.4), "itabaca_muelle": (3.0, 4.4), "puerto_ayora": (3.0, 3.2),
    "baltra_hub": (3.6, 5.6), "isabela_fondeo": (1.0, 2.0), "puerto_villamil": (0.0, 2.0),
    "floreana_fondeo": (2.6, 0.4), "puerto_velasco_ibarra": (1.6, 0.4),
}
NODE_SHORT = {
    "puertogal": "PuertoGal", "caraguay": "Caraguay", "gye_terminal_nueva": "Terminal nueva GYE",
    "sc_fondeo": "Fondeo S. Cristóbal", "sc_muelle": "Muelle P. Baquerizo", "sc_desconsolidacion": "Desconsolidación SC",
    "itabaca_fondeo": "Fondeo Itabaca", "itabaca_muelle": "Muelle Itabaca", "puerto_ayora": "Puerto Ayora",
    "baltra_hub": "Hub Baltra", "isabela_fondeo": "Fondeo Isabela", "puerto_villamil": "Pto. Villamil",
    "floreana_fondeo": "Fondeo Floreana", "puerto_velasco_ibarra": "Pto. Velasco Ibarra",
}


NODE_TEXTPOS = {"sc_fondeo": "bottom right", "sc_muelle": "bottom left", "sc_desconsolidacion": "top center",
                "itabaca_fondeo": "top right", "itabaca_muelle": "top left", "puerto_ayora": "bottom center",
                "isabela_fondeo": "bottom right", "puerto_villamil": "top center", "floreana_fondeo": "bottom right",
                "puerto_velasco_ibarra": "bottom left", "baltra_hub": "top center", "puertogal": "top center",
                "caraguay": "middle right", "gye_terminal_nueva": "bottom center"}


def table(df: pd.DataFrame, decimals: dict[str, int]) -> pd.DataFrame:
    """Copia con las columnas numéricas formateadas en texto (NaN = "—")."""
    out = df.copy()
    for c, d in decimals.items():
        if c in out:
            out[c] = [fmt(v, d) if isinstance(v, (int, float, np.floating)) or v is None else v for v in out[c]]
    return out


MODE_STYLE = {"maritimo_principal": (BLUE, "solid", 3), "maritimo_feeder": (LIGHT, "dash", 2), "maritimo_ruta3": (AMBER, "dash", 2),
              "gabarra": (GREY, "dot", 2), "terrestre": ("#555555", "solid", 1), "cruce_canal": (GREY, "dashdot", 2)}


def scenarios() -> list[str]:
    return sorted(p.stem for p in (PROJECT_ROOT / "data" / "scenarios").glob("*.yaml"))


def fmt(v, d=0) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------------ B1
@st.cache_data(show_spinner="Ejecutando el Monte Carlo de demanda…")
def demand_summary(scenario: str, n_sims: int, overrides: tuple = ()) -> dict:
    """Corre B1 y devuelve resúmenes pequeños (por simulación y año)."""
    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    sc.overrides = {**sc.overrides, **dict(overrides)}
    reg = sc.resolved_registry()
    d = run_demand(sc, reg)
    t = d.fields["t"]
    v = t.sel(direction="in")                                  # [sim, year, month, island, category]
    years = t.coords["year"]
    total = np.nansum(v, axis=(2, 3, 4))                        # [sim, year]
    island = np.nansum(v, axis=(2, 4))                          # [sim, year, island]
    cat = np.nansum(v, axis=(2, 3)).mean(axis=0)                # [year, category] media
    month = np.nansum(v[:, 0], axis=(2, 3)).mean(axis=0)        # perfil del año base
    res = d.fields["residents"].values
    vis = d.fields["visitors"].values
    stay = reg.get("dem.visitors.stay_nights") if "dem.visitors.stay_nights" in reg else float("nan")
    return {"years": years, "total": total, "island": island, "islands": t.coords["island"], "cat": cat,
            "cats": t.coords["category"], "month": month, "residents": res, "visitors": vis, "notes": d.notes,
            "description": sc.description, "tourism": sc.tourism_scenario, "n": n_sims}


def pct(a: np.ndarray, q, axis=0):
    return np.percentile(a, q, axis=axis)


@st.cache_data
def history() -> pd.DataFrame | None:
    """Serie SPTMF anual (data/raw, no versionado). None si no está en esta máquina."""
    p = PROJECT_ROOT / "data" / "raw" / "Demand_Forecast.xlsx"
    if not p.exists():
        return None
    from gls.config.sources.sptmf_workbook import read

    d = read(p)
    s = d.monthly.groupby("year")["t"].sum()
    return pd.DataFrame({"t": s[s.index <= 2025]})


@st.cache_data(show_spinner="Conciliando con el Excel del equipo…")
def excel_reconciliation():
    from gls.checks import excel_reconciliation as rx

    if not rx.DEFAULT.exists():
        return None, None
    return rx.reconcile(), rx.read_excel().results


# ------------------------------------------------------------------------ B2
@st.cache_resource
def tables():
    return load_network_tables()


def registry_with(base: Registry, extra: dict[str, float]) -> Registry:
    """Registro con supuestos de prueba del dashboard (no se guardan). Sustituye si el id existe."""
    reg = base.with_overrides({k: v for k, v in extra.items() if k in base})
    add = [Param(id=k, base=v, unit="", source="Supuesto de prueba (dashboard)", status="supuesto")
           for k, v in extra.items() if k not in base]
    return Registry(reg.params + add, reg.path, reg.columns)


def plan_for(reg: Registry, config: dict[str, str], family: str, demand_base: dict, demand_design: dict):
    tb = tables()
    return network_run(reg, "dashboard", 0, demand_base, demand_design, config={**config, "family": family}, tables=tb)


def evaluate_config(config: dict[str, str]):
    return evaluate(tables(), config)


# --------------------------------------------------------------- validación
@st.cache_data(show_spinner="Ejecutando los checks del modelo…")
def checks(scenario: str) -> pd.DataFrame:
    res = run_all(load_scenario(scenario))
    return pd.DataFrame([{"check": r.check, "estado": r.status.value, "mensaje": r.message, "detalle": "\n".join(r.items)}
                         for r in res])
