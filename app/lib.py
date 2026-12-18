"""Funciones de datos del dashboard. Solo lectura del modelo `gls`: aquí no hay parámetros.

Las coordenadas de los nodos son esquemáticas (presentación del mapa), no datos del modelo.
"""
from __future__ import annotations

import base64
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from gls.checks.runner import run_all
from gls.config.network_tables import load_network_tables
from gls.config.paths import PROJECT_ROOT
from gls.config.registry import Param, Registry
from gls.config.scenario import Scenario, load_scenario
from gls.config.variables import classify, load_groups
from gls.config.vocab import DESTINATION_ISLANDS
from gls.network import run as network_run
from gls.network.engine import evaluate
from gls.orchestrator import run_demand

# Paleta «cuaderno de expedición» (Javi, 16/12/2026): azul Pacífico dominante, verde palo santo, coral puntual
# (solo para destacar un valor) y arena de fondo. NAVY = azul petróleo profundo de títulos y menú.
NAVY, BLUE, LIGHT, PALE, TEAL = "#173F49", "#1F5C6B", "#8FB3BC", "#E6EEEF", "#6E8B5A"
GREY, RED, GREEN, AMBER = "#8C918F", "#B85F48", "#5E7D4C", "#C99A4B"
ASSETS = Path(__file__).resolve().parent / "assets"
FONT = 'Manrope, "Helvetica Neue", Arial, sans-serif'
SERIF = '"Instrument Serif", Georgia, serif'  # solo títulos grandes
INK, MUTED, LINE, SAND, CARD = "#1D2A2E", "#67737A", "#E3DED6", "#F4F1EC", "#FFFFFF"
ISLAND_LABEL = {"santa_cruz": "Santa Cruz", "san_cristobal": "San Cristóbal", "isabela": "Isabela", "floreana": "Floreana"}
SCENARIO_LABEL = {"high_case": "High case (crecimiento orgánico)", "base": "Base (crecimiento limitado)",
                  "restringido": "Restringido (crecimiento restringido)"}
DECISION_LABEL = {"guayaquil": "Terminal en Guayaquil", "buque_principal": "Buque principal", "itinerario": "Itinerario rutas 1/2",
                  "op_sc": "Operación en San Cristóbal", "op_sz": "Operación en Santa Cruz", "infra_sc": "Obras en San Cristóbal",
                  "infra_sz": "Obras en Santa Cruz", "hub": "Hub", "ruta3": "Ruta 3 (Isabela y Floreana)",
                  "origen_ruta3": "Origen de la Ruta 3", "flota_transbordo": "Flota de transbordo"}
STATUS_COLOR = {"viable": GREEN, "condicionado_inversion": AMBER, "requiere_estudio": BLUE, "inviable": RED}
STATUS_LABEL = {"viable": "Viable", "condicionado_inversion": "Condicionado a inversión",
                "requiere_estudio": "Requiere estudio", "inviable": "Inviable"}
# Posición esquemática para el mapa (no geográfica; Guayaquil a la derecha y a escala comprimida).
NODE_XY = {
    "puertogal": (10.0, 3.2), "caraguay": (10.0, 2.2), "gye_terminal_nueva": (10.0, 1.2),
    "sc_fondeo": (6.4, 1.6), "sc_muelle": (5.6, 1.6), "sc_desconsolidacion": (5.6, 2.6),
    "itabaca_fondeo": (4.0, 4.4), "itabaca_muelle": (3.0, 4.4), "puerto_ayora": (3.0, 3.2),
    "baltra_hub": (3.6, 5.6), "isabela_fondeo": (1.0, 2.0), "puerto_villamil": (0.0, 2.0),
    "floreana_fondeo": (2.6, 0.4), "puerto_velasco_ibarra": (1.6, 0.4),
    "baltra_canal": (3.0, 5.4),
}
NODE_SHORT = {
    "puertogal": "PuertoGal", "caraguay": "Caraguay", "gye_terminal_nueva": "Terminal nueva GYE",
    "sc_fondeo": "Fondeo S. Cristóbal", "sc_muelle": "Muelle P. Baquerizo", "sc_desconsolidacion": "Desconsolidación SC",
    "itabaca_fondeo": "Fondeo Itabaca", "itabaca_muelle": "Muelle Itabaca", "puerto_ayora": "Desconsolidación P. Ayora",
    "baltra_hub": "Hub Baltra", "isabela_fondeo": "Fondeo Isabela", "puerto_villamil": "Pto. Villamil",
    "floreana_fondeo": "Fondeo Floreana", "puerto_velasco_ibarra": "Pto. Velasco Ibarra",
    "baltra_canal": "Muelle canal Baltra (M6)",
}


NODE_TEXTPOS = {"sc_fondeo": "bottom right", "sc_muelle": "bottom left", "sc_desconsolidacion": "top center",
                "itabaca_fondeo": "top right", "itabaca_muelle": "top left", "puerto_ayora": "bottom center",
                "isabela_fondeo": "bottom right", "puerto_villamil": "top center", "floreana_fondeo": "bottom right",
                "puerto_velasco_ibarra": "bottom left", "baltra_hub": "top center", "puertogal": "top center",
                "caraguay": "middle right", "gye_terminal_nueva": "middle right", "baltra_canal": "top left"}


PILL = {  # estados con color (texto + fondo suave)
    "PASS": (GREEN, "#EDF1E8"), "WARN": (AMBER, "#F8F0E2"), "FAIL": (RED, "#F8EBE6"), "SKIP": ("#67737A", "#F1EDE6"),
    "Operativo": (GREEN, "#EDF1E8"), "Pendiente": ("#67737A", "#F1EDE6"),
    "verificado": (GREEN, "#EDF1E8"), "estimado": (BLUE, "#E6EEEF"), "supuesto": (AMBER, "#F8F0E2"),
    "pendiente": ("#67737A", "#F1EDE6"), "alta": (RED, "#F8EBE6"), "media": (AMBER, "#F8F0E2"), "baja": ("#67737A", "#F1EDE6"),
    "fase posterior": ("#67737A", "#F1EDE6"), "sí": (GREEN, "#EDF1E8"), "no": ("#67737A", "#F1EDE6"),
}
_NUM = __import__("re").compile(r"^[+\-−]?[\d.]+(,\d+)?\s?%?$|^—$")
TABLE_CSS = f"""
<style>
  .gls-tw {{border:1px solid #E3DED6; border-radius:16px; overflow:auto; margin: 4px 0 14px 0; background:#FFFFFF;
            box-shadow: 0 1px 2px rgba(40,30,20,.04), 0 6px 18px rgba(40,30,20,.05);}}
  table.gls-t {{border-collapse:collapse; width:100%; font-family:{FONT}; font-size:.84rem; color:#1D2A2E;}}
  table.gls-t thead th {{position:sticky; top:0; background:#F7F4EF; color:{NAVY}; font-weight:700; font-size:.72rem;
                        letter-spacing:.6px; text-transform:uppercase; border-bottom:1px solid #E3DED6; text-align:left; padding:9px 12px; white-space:nowrap; z-index:1;}}
  table.gls-t thead th.num {{text-align:right;}}
  table.gls-t td {{padding:8px 12px; border-top:1px solid #F1EDE6; vertical-align:top;}}
  table.gls-t tbody tr:nth-child(even) td {{background:#FAF8F4;}}
  table.gls-t tbody tr:hover td {{background:#E6EEEF;}}
  table.gls-t td.num {{text-align:right; font-variant-numeric: tabular-nums; white-space:nowrap;}}
  table.gls-t td.first {{color:{NAVY}; font-weight:600; white-space:nowrap;}}
  table.gls-t td.na {{color:#A9AEAB;}}
  table.gls-t tbody tr td.best {{background:#EDF1E8; color:{GREEN}; font-weight:700;}}
  table.gls-t tbody tr td.worst {{background:#F8EBE6; color:{RED}; font-weight:700;}}
  .gls-pill {{display:inline-block; padding:2px 10px; border-radius:99px; font-size:.74rem; font-weight:600; white-space:nowrap;}}
</style>
"""


def _num_text(v: str) -> float:
    """Cifra formateada con `fmt` («87.563», «11,7», «92%») → float; NaN si no es una cifra."""
    t = v.replace("%", "").replace("\u2212", "-").replace(".", "").replace(",", ".").strip()
    try:
        return float(t)
    except ValueError:
        return float("nan")


def grid(data, height: int | None = None, first_bold: bool = True, extremes: dict[str, str] | None = None,
         reference_rows: tuple[int, ...] = (), **_ignored) -> None:
    """Tabla HTML con el estilo del documento (cabecera azul marino, filas alternas, cifras alineadas, estados con color).
    Acepta un DataFrame o un Styler; los argumentos de st.dataframe se ignoran.
    `extremes` = {columna: "min" | "max"}: qué valor es el mejor de la columna; el mejor va en verde y el peor en rojo
    (sin color si todos son iguales). `reference_rows`: filas de referencia (en cursiva, fuera del verde y el rojo)."""
    import html as _h

    df = data.data if hasattr(data, "data") and not isinstance(data, pd.DataFrame) else data
    df = df.copy()
    cols = list(df.columns)
    def cell(v):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return "—"
        if isinstance(v, (int, np.integer)):
            return fmt(float(v)) if abs(v) >= 10000 else str(v)
        if isinstance(v, (float, np.floating)):
            return fmt(v, 0 if abs(v) >= 100 else 2)
        return str(v)
    body = []
    numcol = {}
    rows = [[cell(v) for v in r] for r in df.itertuples(index=False)]
    for j, c in enumerate(cols):
        vals = [r[j] for r in rows if r[j] not in ("", "—")]
        numcol[j] = bool(vals) and all(_NUM.match(v) for v in vals)
    best, worst = {}, {}
    for c, sense in (extremes or {}).items():
        if c not in cols:
            continue
        j = cols.index(c)
        vals = [_num_text(r[j]) for i, r in enumerate(rows) if i not in reference_rows]
        fin = [x for x in vals if x == x]
        if len(set(fin)) > 1:
            lo, hi = min(fin), max(fin)
            best[j], worst[j] = (lo, hi) if sense == "min" else (hi, lo)
    for i, r in enumerate(rows):
        tds = []
        ref = i in reference_rows
        for j, v in enumerate(r):
            cls = []
            if j in best and not ref:
                x = _num_text(v)
                if x == best[j]:
                    cls.append("best")
                elif x == worst[j]:
                    cls.append("worst")
            if numcol[j]:
                cls.append("num")
            if j == 0 and first_bold and not numcol[j]:
                cls.append("first")
            if v == "—":
                cls.append("na")
            if v in PILL:
                fg, bg = PILL[v]
                inner = f'<span class="gls-pill" style="color:{fg};background:{bg}">{_h.escape(v)}</span>'
            else:
                inner = _h.escape(v).replace("\n", "<br>")
            if ref:
                inner = f'<i style="color:#5d6b70">{inner}</i>'
            tds.append(f'<td class="{" ".join(cls)}">{inner}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    head = "".join(f'<th class="{"num" if numcol[j] else ""}">{_h.escape(str(c))}</th>' for j, c in enumerate(cols))
    style = f' style="max-height:{height}px"' if height else ""
    st.markdown(TABLE_CSS + f'<div class="gls-tw"{style}><table class="gls-t"><thead><tr>{head}</tr></thead>'
                f'<tbody>{"".join(body)}</tbody></table></div>', unsafe_allow_html=True)


def table(df: pd.DataFrame, decimals: dict[str, int]) -> pd.DataFrame:
    """Copia con las columnas numéricas formateadas en texto (NaN = "—")."""
    out = df.copy()
    for c, d in decimals.items():
        if c in out:
            out[c] = [fmt(v, d) if isinstance(v, (int, float, np.floating)) or v is None else v for v in out[c]]
    return out


MODE_STYLE = {"maritimo_principal": (BLUE, "solid", 3), "maritimo_feeder": (TEAL, "dash", 2), "maritimo_ruta3": (AMBER, "dash", 2),
              "gabarra": ("#A9C6CC", "dot", 2), "terrestre": (GREY, "solid", 1), "cruce_canal": (TEAL, "dashdot", 2)}
MODE_LABEL = {"maritimo_principal": "Buque principal (rutas 1/2)", "maritimo_feeder": "Feeder desde Baltra",
              "maritimo_ruta3": "Ruta 3 (Isabela y Floreana)", "gabarra": "Gabarra / barcaza", "terrestre": "Camión",
              "cruce_canal": "Cruce del canal de Itabaca"}
KIND_COLOR = {"fondeo": "#FFD166", "puerto_isla": "#FFFFFF", "puerto_origen": "#FFFFFF", "centro_consolidacion": "#A9C6CC",
              "almacen": "#A9C6CC", "centro_distribucion": "#A9C6CC", "hub": TEAL}
KIND_LABEL = {"fondeo": "Fondeadero", "puerto_isla": "Muelle", "puerto_origen": "Puerto de origen",
              "centro_consolidacion": "Patio de consolidación", "almacen": "Patio / desconsolidación",
              "centro_distribucion": "Patio de destino", "hub": "Hub logístico"}


SCENARIO_ORDER = ("base", "high_case", "restringido")       # base primero (tres escenarios de demanda, Javi 11/12/2026)


def scenarios() -> list[str]:
    """Solo los tres escenarios de demanda acordados (Javi 11/12/2026): un YAML antiguo que quede en disco
    (p. ej. sensibilidades o turismo upside/downside de versiones anteriores) no aparece nunca (Javi 14/12/2026)."""
    names = {p.stem for p in (PROJECT_ROOT / "data" / "scenarios").glob("*.yaml")}
    return [n for n in SCENARIO_ORDER if n in names]


_CAVEAT = re.compile(r"[;,]\s*[^;,()]*(por confirmar|provisional|sin metodología|orden de magnitud|pendiente|a confirmar)[^;,()]*", re.I)


def client_source(text) -> str:
    """Fuente tal como la ve el cliente: sin las cautelas internas sobre su validación (Javi 14/12/2026)."""
    if not isinstance(text, str):
        return text
    t = _CAVEAT.sub("", text)
    t = re.sub(r"^Valor neutro provisional", "ALG", t)
    t = re.sub(r"^Supuesto ALG", "ALG", t)
    return t.replace("()", "").strip()


def fmt(v, d=0) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def forecast_end_year(reg: Registry | None = None) -> int:
    """Último año del pronóstico compartido por escenarios y selectores."""
    reg = reg or load_scenario("base").resolved_registry()
    end = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
    # Migra valores persistidos de widgets si el usuario redujo el horizonte.
    for key in ("cli:year", "fl:year", "vis:year", "b3:year", "xl:year"):
        for state_key in (key, f"_keep:{key}"):
            value = st.session_state.get(state_key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value > end:
                st.session_state[state_key] = end
    return end


def evaluation_years(reg: Registry | None = None) -> list[int]:
    """Años comunes para seleccionar escenarios, comparaciones y dimensionamiento."""
    end = forecast_end_year(reg)
    return [y for y in (2025, 2030, 2035, 2045, 2055, 2060) if y <= end]


def teu_equivalent(tonnes: float, reg: Registry | None = None) -> float:
    """Convierte carga en toneladas a TEU equivalentes con el promedio histórico registrado."""
    reg = reg or load_scenario("base").resolved_registry()
    return float(tonnes) / reg.get("net.unit.t_per_teu") if tonnes is not None and np.isfinite(tonnes) else float("nan")


def cargo_units(tonnes: float, reg: Registry | None = None) -> str:
    """Carga formateada en toneladas y TEU equivalentes."""
    reg = reg or load_scenario("base").resolved_registry()
    return f"{fmt(tonnes)} t · {fmt(teu_equivalent(tonnes, reg))} TEU eq."


# ------------------------------------------------------------------------ B1
CHUNK = 1000            # simulaciones por tanda (el cubo mensual de 1.000 simulaciones ocupa ~115 MB)
ISLAND_COLOR = {"santa_cruz": "#1F5C6B", "san_cristobal": "#C9765F", "isabela": "#A9BE92", "floreana": "#D9B65E"}  # validada (CVD)


@st.cache_data(show_spinner="Ejecutando el Monte Carlo de demanda…", max_entries=6)
def demand_summary(scenario: str, n_sims: int, overrides: tuple = ()) -> dict:
    """Corre B1 en tandas de 1.000 simulaciones (semilla + k) y devuelve resúmenes por simulación y año."""
    sc0 = load_scenario(scenario)
    seed0 = sc0.simulation.seed
    parts, notes = [], []
    done, k = 0, 0
    while done < n_sims:
        sc = load_scenario(scenario)
        sc.simulation.n_sims = min(CHUNK, n_sims - done)
        sc.simulation.seed = seed0 + k
        sc.overrides = {**sc.overrides, **dict(overrides)}
        reg = sc.resolved_registry()
        d = run_demand(sc, reg)
        t = d.fields["t"]
        v = t.sel(direction="in")                              # [sim, year, month, island, category]
        parts.append({"total": np.nansum(v, axis=(2, 3, 4)), "island": np.nansum(v, axis=(2, 4)),
                      "cat": np.nansum(v, axis=(2, 3)).sum(axis=0), "residents": np.asarray(d.fields["residents"].values),
                      "visitors": np.asarray(d.fields["visitors"].values)})
        notes = d.notes
        coords = t.coords
        done += sc.simulation.n_sims
        k += 1
        del d, t, v
    cat = sum(p["cat"] for p in parts) / n_sims
    return {"years": coords["year"], "total": np.concatenate([p["total"] for p in parts]),
            "island": np.concatenate([p["island"] for p in parts]), "islands": coords["island"], "cat": cat,
            "cats": coords["category"], "residents": np.concatenate([p["residents"] for p in parts]),
            "visitors": np.concatenate([p["visitors"] for p in parts]), "notes": notes,
            "description": sc0.description, "tourism": sc0.tourism_scenario, "n": n_sims, "chunks": k}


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


# ------------------------------------------------------------------ estilo
# Colores base y fuentes en .streamlit/config.toml (tema); aquí, lo que el tema no cubre: tarjetas, cabecera con foto,
# títulos en Instrument Serif y el menú lateral. Fotos de cabecera: app/static/cabecera/ (ver LEEME.md de esa carpeta).
CSS = f"""
<style>
  html, body, [class*="css"], .stMarkdown, .stDataFrame {{font-family: {FONT};}}
  .block-container {{padding-top: 2rem; padding-bottom: 3rem; max-width: 1320px;}}
  h1 {{font-family: {SERIF} !important; font-size: 2.4rem !important; font-weight: 400 !important; color: {NAVY};
       letter-spacing: 0; line-height: 1.08 !important; margin-bottom: .1rem;}}
  h2, h3 {{font-family: {FONT} !important; font-size: 1.02rem !important; font-weight: 700 !important; color: {NAVY};
          letter-spacing: 0; border-bottom: 1px solid {LINE}; padding-bottom: 8px; margin-top: 1.8rem !important;}}
  p, li {{color: {INK}; font-size: .94rem;}}
  /* Menú lateral azul petróleo con la página activa en píldora */
  [data-testid="stSidebar"] {{border-right: none;}}
  [data-testid="stSidebarNav"] [data-testid="stNavSectionHeader"] p {{font-size: .68rem; font-weight: 600; letter-spacing: 1.2px;
          text-transform: uppercase; color: rgba(228,236,238,.55) !important;}}
  [data-testid="stSidebarNavLink"] {{border-radius: 12px; padding-top: 3px; padding-bottom: 3px; margin: 1px 0;}}
  [data-testid="stSidebarNavLink"] p {{color: #C9D8DB !important; font-size: .9rem;}}
  [data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{color: #9DB7BD !important; font-size: 1.2rem;}}
  [data-testid="stSidebarNavLink"]:hover {{background: #1F4D58;}}
  [data-testid="stSidebarNavLink"][aria-current="page"] {{background: #2C7384;}}
  [data-testid="stSidebarNavLink"][aria-current="page"] p {{color: #FFFFFF !important; font-weight: 600;}}
  [data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {{color: #FFFFFF !important;}}
  [data-testid="stSidebar"] p {{color: #C9D8DB;}}
  [data-testid="stSidebarNavSeparator"] {{border-color: rgba(255,255,255,.12);}}
  [data-testid="stSidebar"] label p {{font-size: .82rem; color: #C9D8DB;}}
  [data-testid="stSidebarHeader"] {{padding-top: 20px; padding-bottom: 8px; height: auto;}}
  [data-testid="stSidebarLogo"], [data-testid="stHeaderLogo"] {{height: 46px !important; max-width: 220px;}}
  /* Tarjetas: métricas, gráficas y contenedores con borde */
  [data-testid="stMetric"] {{background: {CARD}; border: 1px solid {LINE}; border-radius: 16px; padding: 14px 18px 12px 18px;
          box-shadow: 0 1px 2px rgba(40,30,20,.04), 0 6px 18px rgba(40,30,20,.05);}}
  [data-testid="stMetricLabel"] p {{font-size: .7rem !important; text-transform: uppercase; letter-spacing: 1px; color: {MUTED};}}
  [data-testid="stMetricValue"] {{color: {BLUE}; font-weight: 700; font-size: 1.6rem; font-variant-numeric: tabular-nums;}}
  [data-testid="stMetricDelta"] {{font-size: .8rem; background: none !important; color: {MUTED} !important; padding-left: 0;}}
  [data-testid="stPlotlyChart"] {{background: {CARD}; border: 1px solid {LINE}; border-radius: 16px; padding: 6px 4px 2px 4px;
          box-shadow: 0 1px 2px rgba(40,30,20,.04), 0 6px 18px rgba(40,30,20,.05); overflow: hidden;}}
  [data-testid="stExpander"] details {{background: {CARD}; border-radius: 16px;}}
  .stTabs [data-baseweb="tab-list"] {{gap: 28px; border-bottom: 1px solid {LINE};}}
  .stTabs [data-baseweb="tab"] {{font-size: .9rem; color: #47555A; padding: 6px 0;}}
  .stTabs [aria-selected="true"] {{color: {NAVY}; font-weight: 700;}}
  /* Cabecera: logos de los socios y banda con foto, título y subtítulo */
  .gls-header {{display:flex; align-items:center; justify-content:space-between; padding: 0 0 14px 0; margin-bottom: 4px;}}
  .gls-logos {{display:flex; align-items:center;}}
  .gls-logos img {{height: 30px; margin-right: 20px; padding-right: 20px; border-right: 1px solid {LINE};}}
  .gls-logos img:last-child {{border-right: none; margin-right: 0; padding-right: 0;}}
  .gls-logos img.wide {{height: 22px;}}
  .gls-logos img.tall {{height: 42px;}}
  .gls-sub {{color:{MUTED}; font-size:.74rem; text-align:right; line-height:1.5; letter-spacing:.3px;}}
  .gls-sub b {{color:{NAVY}; font-weight:600;}}
  .gls-hero {{position:relative; border-radius: 24px; min-height: 168px; margin: 0 0 22px 0; padding: 26px 32px 24px 32px;
             display:flex; flex-direction:column; justify-content:flex-end; color:#FFFFFF; overflow:hidden;
             background: linear-gradient(90deg, rgba(14,36,42,.86) 0%, rgba(14,36,42,.55) 45%, rgba(14,36,42,.12) 80%),
                         var(--gls-photo, linear-gradient(120deg, {NAVY}, {BLUE})) center 55% / cover no-repeat;}}
  .gls-hero .eyebrow {{font-size:.68rem; letter-spacing:1.6px; text-transform:uppercase; opacity:.85; margin-bottom:6px;}}
  .gls-hero .t {{font-family:{SERIF}; font-size:2.6rem; line-height:1.05; margin:0; color:#FFFFFF;}}
  .gls-hero .s {{font-size:.9rem; opacity:.92; margin-top:6px; max-width: 760px; line-height:1.45;}}
  .gls-label {{font-size:.7rem; text-transform:uppercase; letter-spacing:1px; color:{MUTED}; margin: 14px 0 4px 0;}}
  .gls-status {{font-size:.92rem; color:{INK}; padding: 8px 0 10px 0; border-bottom: 1px solid {LINE}; margin-bottom: 8px;}}
  .gls-status .tag {{font-weight:600;}}
  .gls-list {{margin: 4px 0 10px 0; padding-left: 18px; font-size:.88rem;}}
  .gls-list li {{margin-bottom: 3px;}}
  .gls-note {{font-size:.8rem; color:{MUTED};}}
  [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"] p {{color:#FFFFFF !important;}}
  /* Desplegables: el texto completo de cada opción, en varias líneas si hace falta (lista de react-aria) */
  div:has(> [role="listbox"]) {{width:auto !important; min-width:var(--trigger-width) !important; max-width:min(620px, 94vw) !important;}}
  [role="listbox"] [role="option"] {{height:auto !important; min-height:36px; padding-top:6px !important; padding-bottom:6px !important;}}
  [role="listbox"] [role="option"] > div {{white-space:normal !important; overflow:visible !important; text-overflow:clip !important;
                                          line-height:1.3;}}
  .stSelectbox input {{text-overflow:ellipsis;}}
  /* Móvil */
  @media (max-width: 760px) {{
    .block-container {{padding-left: 1rem; padding-right: 1rem; padding-top: 3.4rem;}}
    .gls-header {{flex-direction: column; align-items: flex-start; gap: 8px;}}
    .gls-sub {{text-align: left;}}
    .gls-logos img {{height: 24px; margin-right: 14px; padding-right: 14px;}}
    .gls-logos img.tall {{height: 32px;}}
    .gls-logos img.wide {{height: 18px;}}
    .gls-hero {{border-radius: 18px; min-height: 140px; padding: 18px 20px;}}
    .gls-hero .t {{font-size: 2rem;}}
    h1 {{font-size: 2rem !important;}}
  }}
</style>
"""
HERO_DIR = Path(__file__).resolve().parent / "static" / "cabecera"


def _logo(name: str, alt: str, cls: str = "") -> str:
    for ext, mime in ((".svg", "image/svg+xml"), (".png", "image/png")):
        f = ASSETS / "logos" / f"{name}{ext}"
        if f.exists():
            return f'<img class="{cls}" src="data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}" alt="{alt}">'
    return ""


def hero_photo(page: str = "") -> str | None:
    """Foto de la cabecera (servida como estático): `<página>.jpg` si existe; si no, la primera por orden alfabético."""
    fotos = sorted(f for f in HERO_DIR.glob("*") if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}) if HERO_DIR.exists() else []
    if not fotos:
        return None
    propia = [f for f in fotos if f.stem == page]
    return f"app/static/cabecera/{(propia or fotos)[0].name}"


def header(title: str, subtitle: str = "", page: str = "") -> None:
    """Cabecera común: logos (app/assets/logos) y banda con foto (app/static/cabecera), título y subtítulo."""
    st.markdown(CSS, unsafe_allow_html=True)
    logos = _logo("alg", "ALG") + _logo("caf", "CAF", "tall") + _logo("galapagos", "Galápagos", "wide")
    st.markdown(f'<div class="gls-header"><div class="gls-logos">{logos}</div>'
                f'<div class="gls-sub"><b>APP · Sistema logístico de abastecimiento de Galápagos</b><br>'
                f'Modelo de alternativas · versión preliminar · resultados en revisión</div></div>', unsafe_allow_html=True)
    if title:
        foto = hero_photo(page)
        style = f' style="--gls-photo: url(\'{foto}\')"' if foto else ""
        sub = f'<div class="s">{subtitle}</div>' if subtitle else ""
        st.markdown(f'<div class="gls-hero"{style}><div class="eyebrow">APP · Terminales comerciales multipropósito</div>'
                    f'<div class="t">{title}</div>{sub}</div>', unsafe_allow_html=True)
    elif subtitle:
        st.markdown(f'<div class="gls-note">{subtitle}</div>', unsafe_allow_html=True)


def label(text: str) -> None:
    st.markdown(f'<div class="gls-label">{text}</div>', unsafe_allow_html=True)


def bullet_list(items: list[str], color: str | None = None) -> None:
    if items:
        style = f' style="color:{color}"' if color else ""
        st.markdown('<ul class="gls-list">' + "".join(f"<li{style}>{x}</li>" for x in items) + "</ul>", unsafe_allow_html=True)


def style_fig(fig, height: int = 380):
    """Estilo de gráfico sobrio: fondo blanco, rejilla fina, tipografía del documento."""
    fig.update_layout(height=height, template="none", paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                      font=dict(family=FONT, size=12, color="#47555A"), margin=dict(t=36, b=36, l=64, r=96),
                      legend=dict(orientation="h", y=1.08, x=0, yanchor="bottom", font=dict(size=11), bgcolor="rgba(0,0,0,0)"),
                      separators=",.", hoverlabel=dict(bgcolor="white", bordercolor="#D6D0C6", font=dict(family=FONT, size=12, color=NAVY)))
    fig.update_xaxes(showgrid=False, showline=True, linecolor="#D6D0C6", linewidth=1, ticks="outside", ticklen=4,
                     tickcolor="#D6D0C6", tickfont=dict(size=11))
    fig.update_yaxes(gridcolor="#F1EDE6", gridwidth=1, showline=False, zeroline=False, tickformat=",.0f",
                     tickfont=dict(size=11), title_font=dict(size=11, color="#67737A"))
    return fig


def end_label(fig, x, y, text, color=NAVY, yshift=0):
    """Etiqueta directa al final de una serie (en vez de leyenda)."""
    fig.add_annotation(x=x, y=y, text=text, showarrow=False, xanchor="left", xshift=8, yshift=yshift,
                       font=dict(size=11, color=color, family=FONT))


# --------------------------------------------------------- mapas satelitales
SATELLITE = {"sourcetype": "raster", "below": "traces", "sourceattribution": "Imagen: Esri, Maxar, Earthstar Geographics",
             "source": ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"]}
LABELS = {"sourcetype": "raster", "below": "traces",
          "source": ["https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"]}


@st.cache_data
def map_tables():
    tb = load_network_tables()
    views = pd.read_csv(tb.path / "map_views.csv")
    way = pd.read_csv(tb.path / "map_waypoints.csv")
    return views, way


@st.cache_data
def geometry() -> dict[tuple[str, str], list[tuple[float, float]]]:
    """Trazados de map_geometry.csv (derrotas del KML de ALG) por par de nodos."""
    f = tables().path / "map_geometry.csv"
    if not f.exists():
        return {}
    g = pd.read_csv(f).sort_values(["from", "to", "seq"])
    return {(a, b): list(zip(d["lat"], d["lon"])) for (a, b), d in g.groupby(["from", "to"])}


def path_between(a: str, b: str, xy: dict) -> tuple[list, bool]:
    """Puntos del tramo a→b: derrota del KML si existe (en cualquier sentido); si no, recta. Devuelve (puntos, es_derrota)."""
    geo = geometry()
    pts = geo.get((a, b)) or (geo.get((b, a)) or [])[::-1]
    if not pts:
        return [xy[a], xy[b]], False
    pts = list(pts)
    if haversine(pts[-1], xy[a]) < haversine(pts[0], xy[a]):      # trazado guardado al revés
        pts = pts[::-1]
    if haversine(pts[0], xy[a]) > 0.05:
        pts = [xy[a]] + pts
    if haversine(pts[-1], xy[b]) > 0.05:
        pts = pts + [xy[b]]
    return pts, True


def haversine(p, q) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*p, *q))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def _coords(tb) -> dict:
    n = tb.nodes
    out = {}
    for r in n.itertuples():
        try:
            out[r.id] = (float(r.lat), float(r.lon))
        except (TypeError, ValueError):
            pass
    return out


def feeder_tour(plan, reg) -> list[str]:
    """Escalas del feeder en su recorrido triangular (orden de menor distancia), o [] si no hay feeder."""
    from gls.operations.patterns import build_lines
    if not any(l["mode"] == "maritimo_feeder" for l in plan.legs):
        return []
    lines, _ = build_lines(reg, tables(), plan, {})
    fd = next((ln for ln in lines if ln.role == "feeder"), None)
    return [s.node for s in fd.patterns[0].stops] if fd else []


def satellite_map(plan, view_id: str, height: int = 560, feeder_stops: list[str] | None = None):
    """Mapa satelital con los flujos de la configuración (ancho de línea ∝ t/año de diseño). Con `feeder_stops`, el
    feeder se dibuja con su recorrido triangular (hub → islas → hub) en lugar de hub ↔ cada isla."""
    import plotly.graph_objects as go

    tb = tables()
    views, way = map_tables()
    v = views.set_index("id").loc[view_id]
    xy = _coords(tb)
    flows = [leg["t_year_design"] for leg in plan.legs if isinstance(leg["t_year_design"], (int, float)) and not math.isnan(leg["t_year_design"])]
    fmax = max(flows) if flows else 1.0
    fig = go.Figure()
    shown = set()
    missing = set()
    if feeder_stops:
        hub = next((l["from"] for l in plan.legs if l["mode"] == "maritimo_feeder"), None)
        t_f = sum(l["t_year_design"] for l in plan.legs if l["mode"] == "maritimo_feeder"
                  and isinstance(l["t_year_design"], (int, float)) and not math.isnan(l["t_year_design"]))
        seq = [hub, *feeder_stops, hub]
        for a, b in zip(seq, seq[1:]):
            if a in xy and b in xy:
                pts, _ = path_between(a, b, xy)
                fig.add_trace(go.Scattermap(lat=[p[0] for p in pts], lon=[p[1] for p in pts], mode="lines",
                                            line=dict(width=1.5 + 6 * (t_f / fmax), color=MODE_STYLE["maritimo_feeder"][0]),
                                            name=MODE_LABEL["maritimo_feeder"], legendgroup="maritimo_feeder", showlegend=False,
                                            hovertext=f"Feeder · {NODE_SHORT.get(a, a)} → {NODE_SHORT.get(b, b)} · {fmt(t_f)} t/año en el recorrido",
                                            hoverinfo="text"))
        shown.add("maritimo_feeder")
    for leg in plan.legs:
        a, b, m = leg["from"], leg["to"], leg["mode"]
        if feeder_stops and m == "maritimo_feeder":
            continue
        if a not in xy or b not in xy:
            missing |= {n for n in (a, b) if n not in xy}
            continue
        pts, _ = path_between(a, b, xy)
        t = leg["t_year_design"]
        w = 1.5 + 6 * (t / fmax) if isinstance(t, (int, float)) and not math.isnan(t) and t > 0 else 1.5
        colr = MODE_STYLE[m][0]
        fig.add_trace(go.Scattermap(lat=[p[0] for p in pts], lon=[p[1] for p in pts], mode="lines",
                                    line=dict(width=w, color=colr), name=MODE_LABEL[m], legendgroup=m, showlegend=False,
                                    hovertext=f"{MODE_LABEL[m]} · {leg['link']} · {fmt(t)} t/año (diseño)", hoverinfo="text"))
        shown.add(m)
    for m in shown:                                   # leyenda con grosor fijo
        fig.add_trace(go.Scattermap(lat=[None], lon=[None], mode="lines", line=dict(width=3, color=MODE_STYLE[m][0]),
                                    name=MODE_LABEL[m], legendgroup=m, showlegend=True, hoverinfo="skip"))
    nd = tb.nodes.set_index("id")
    active = [n for n in plan.active_nodes if n in xy]
    fig.add_trace(go.Scattermap(lat=[xy[n][0] for n in active], lon=[xy[n][1] for n in active], mode="markers+text",
                                marker=dict(size=10, color=[KIND_COLOR.get(nd.loc[n, "kind"], "#FFFFFF") for n in active]),
                                text=[NODE_SHORT.get(n, n) for n in active], textposition="top right",
                                textfont=dict(color="#FFFFFF", size=11, family=FONT), showlegend=False,
                                hovertext=[f"<b>{nd.loc[n, 'name']}</b><br>{fmt(plan.node_flows_t.get(n, float('nan')))} t/año (diseño)"
                                           f"<br><i>{nd.loc[n, 'coord_status']}</i>" for n in active], hoverinfo="text"))
    fig.update_layout(map=dict(style="white-bg", layers=[SATELLITE, LABELS], center=dict(lat=float(v["lat"]), lon=float(v["lon"])),
                               zoom=float(v["zoom"])),
                      height=height, margin=dict(t=0, b=0, l=0, r=0),
                      font=dict(family=FONT),
                      legend=dict(bgcolor="rgba(255,255,255,0.9)", bordercolor="#E3DED6", borderwidth=1, x=0.01, y=0.99,
                                  font=dict(color=NAVY, size=11)))
    return fig, sorted(missing)


def island_parameters(reg: Registry, view_id: str, nodes: list[str]) -> pd.DataFrame:
    """Parámetros del registro que hablan de los nodos o de la isla de la vista."""
    terms = set(nodes) | {view_id}
    if view_id in ("santa_cruz", "itabaca"):
        terms |= {"santa_cruz", "itabaca"}
    if view_id == "guayaquil":
        terms |= {"caraguay", "puertogal"}
    rows = []
    for p in reg.params:
        if not p.id.startswith(("net.", "ops.", "cost.")) or p.base is None:
            continue
        if any(t in p.id for t in terms):
            rows.append({"Parámetro": p.name or p.id, "Valor": fmt(p.base, 2 if p.base < 100 else 0), "Unidad": p.unit,
                         "Estado": p.status, "Fuente": p.source, "id": p.id})
    return pd.DataFrame(rows)


@st.cache_data(show_spinner="Leyendo las escalas SPTMF…")
def sptmf_calls():
    """Escalas por buque y mes (data/raw); None si no está en esta máquina."""
    from gls.checks import sptmf_calls as sc

    if not sc.RAW.exists():
        return None, None, None
    c = sc.calls_table()
    return c, sc.stats(c, 2024, 2025), sc.stats(c, 2023, 2025)


# ---------------------------------------------------------------------- B3
@st.cache_data(show_spinner="Simulando la operación (SimPy)…", max_entries=8)
def ops_run(scenario: str, alternative: str, year: int, n_sims: int, overrides: tuple = ()) -> dict:
    """B1 + B2 + B3 para una alternativa predefinida; devuelve resúmenes serializables."""
    from gls import network, operations
    from gls.checks.operations_checks import calibration_table
    from gls.orchestrator import annual_inbound_by_island, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    sc.overrides = {**sc.overrides, **dict(overrides)}
    reg = sc.resolved_registry()
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, alternative, sc.percentiles.capacity)
    plan = network.run(reg, alternative, 0, base, des.design_demand_t_year, tables=tables())
    o = operations.run(reg, plan, des, d, year=year)
    F = o.fields
    return {"islands": F["e2e_days"].coords["island"], "e2e": F["e2e_days"].values.copy(),
            "e2e_max": o.extras.get("e2e_max_days"), "freq": F["frequency_per_month"].values.copy(),
            "occ": F["berth_occupancy"].values.copy(), "pgap": F["p_gap_gt_autonomy"].values.copy(),
            "comp": F["contour_compliance"].values.copy(), "vocc": F["vessel_occupancy"].values.copy(),
            "sail": F["sailing_hours"].values.copy(), "trans": F["transshipments"].values.copy(),
            "calibration": pd.DataFrame(o.calibration), "cal_targets": pd.DataFrame(calibration_table(reg, o)),
            "trace": pd.DataFrame(o.trace), "lines": o.lines, "notes": o.notes, "pending": o.pending,
            "status": plan.status, "year": o.year, "n": n_sims,
            "contour": reg.get("ops.contour.e2e_max_days") if "ops.contour.e2e_max_days" in reg else float("nan"),
            "autonomy": reg.get("ops.res.autonomy.perishable") if "ops.res.autonomy.perishable" in reg else float("nan")}


# ------------------------------------------------------- B3 · flota y calendario
def catalog() -> pd.DataFrame:
    return pd.read_csv(PROJECT_ROOT / "data" / "inputs" / "operations" / "buques_tipo.csv")


def save_vessel(row: dict) -> None:
    f = PROJECT_ROOT / "data" / "inputs" / "operations" / "buques_tipo.csv"
    df = pd.concat([pd.read_csv(f), pd.DataFrame([row])], ignore_index=True)
    df.to_csv(f, index=False)


def plan_and_lines(reg, config: dict, family: str, demand_base: dict, demand_design: dict):
    """Plan de B2 y líneas simulables de B3 para una configuración (la solución definida en B2)."""
    from gls.operations.patterns import build_lines

    plan = plan_for(reg, config, family, demand_base, demand_design)
    lines, notes = build_lines(reg, tables(), plan, demand_design)
    return plan, lines, notes


# ------------------------------------------------------------ solución definida (compartida entre páginas)
def sticky(fn, label, key, **kw):
    """Widget que recuerda su valor al cambiar de página (Streamlit borra el estado de los widgets que no se pintan)."""
    shadow = f"_keep:{key}"
    if key not in st.session_state and shadow in st.session_state:
        st.session_state[key] = st.session_state[shadow]
    if key in st.session_state:
        for k in ("index", "value"):
            kw.pop(k, None)
    v = fn(label, key=key, **kw)
    st.session_state[shadow] = v
    return v


def solution() -> dict:
    """Solución definida en B2 (configuración, familia, escenario y supuestos de prueba). Si no hay, la operativa actual (1-MP)."""
    sol = st.session_state.get("solucion")
    if sol:
        return sol
    tb = tables()
    return {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": tb.preset_family("1-MP"), "tests": {}, "changed": [], "sc": "base",
            "name": tb.preset_label("1-MP"), "default": True}


def solution_banner(sol: dict) -> None:
    tb = tables()
    cfg = sol["cfg"]
    parts = [f"{DECISION_LABEL.get(d, d)}: {tb.option(d, cfg[d])['label']}" for d in ("guayaquil", "buque_principal", "op_sc", "op_sz", "ruta3")]
    if tb.option("ruta3", cfg["ruta3"])["option"] == "actual_paletizada":
        parts.append(f"Salida de la Ruta 3: {tb.option('origen_ruta3', cfg['origen_ruta3'])['label']}")
    note = (" · <i>no has definido ninguna en B2: se usa la alternativa A</i>" if sol.get("default") else " · definida en B2")
    st.markdown(f'<div class="gls-status"><b>{sol["name"]}</b>{note}<br><span class="gls-note">' + " · ".join(parts)
                + "</span></div>", unsafe_allow_html=True)


# ------------------------------------------------------------ diccionario de variables
UNIT_LABEL = {"days": "días", "hours": "horas", "minutes": "min", "years": "años", "year": "año", "months": "meses",
              "t/year": "t/año", "t/month": "t/mes", "t/call": "t/escala", "t/day": "t/día", "t/trip": "t/viaje", "t/TEU": "t/TEU",
              "calls/year": "escalas/año", "persons": "personas", "visitors/year": "visitantes/año", "nights/visitor": "noches",
              "fraction": "%", "ratio": "", "count": "", "percentile": "percentil", "knots": "nudos", "nm": "millas", "km": "km",
              "m": "m", "m2": "m²", "USD/TEU": "USD/TEU", "1/year": "%/año", "events/year": "eventos/año",
              "containers/month": "contenedores/mes", "containers/trip": "contenedores/viaje", "TEU/trip": "TEU/viaje"}
WHO = {"cliente": "Cliente (escenario)", "ALG": "ALG"}


def show_value(v, unit: str) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if unit in ("fraction", "1/year"):
        return f"{v * 100:.1f} %".replace(".", ",").replace(",0 %", " %")
    if unit == "year":
        return str(int(v))
    if float(v).is_integer():
        return fmt(v, 0)
    return fmt(v, 0 if abs(v) >= 100 else (2 if abs(v) < 10 else 1))


@st.cache_data
def variables_dictionary(scenario: str = "base"):
    from gls.config.variables import dictionary, load_blocks

    return dictionary(load_scenario(scenario).base_registry()), load_blocks()


# ------------------------------------------------------------ B2: pasos, mensajes y cadena
def step(n: int, title: str, note: str = "") -> None:
    """Encabezado de paso numerado (número grande)."""
    st.markdown(f'<div style="display:flex;align-items:center;gap:14px;margin:26px 0 8px 0;border-bottom:1px solid #E3DED6;'
                f'padding-bottom:8px"><div style="font-family:Instrument Serif,Georgia,serif;font-size:3rem;font-weight:400;color:{BLUE};line-height:.9;min-width:1.6rem">{n}</div>'
                f'<div><div style="font-size:1.02rem;font-weight:600;color:{NAVY};text-transform:uppercase;letter-spacing:.8px;line-height:1.3">{title}</div>'
                + (f'<div class="gls-note">{note}</div>' if note else "") + "</div></div>", unsafe_allow_html=True)


def divider(title: str, note: str = "") -> None:
    """Separata entre bloques de la página (p. ej. decisiones y resultados)."""
    st.markdown(f'<div style="margin:34px 0 6px 0;padding:10px 14px;background:{NAVY};color:#FFFFFF;border-radius:12px;'
                f'font-size:.86rem;font-weight:600;letter-spacing:1.4px;text-transform:uppercase">{title}'
                + (f'<span style="font-weight:400;letter-spacing:.2px;text-transform:none;opacity:.85;margin-left:14px">{note}</span>' if note else "")
                + "</div>", unsafe_allow_html=True)


def section(n: int, title: str, expanded: bool = False):
    """Paso numerado plegable: mismo aspecto que `step` (número grande y título), sin caja; se abre y se cierra."""
    key = f"glssec{n}"
    st.markdown(f"""<style>
      .st-key-{key} [data-testid="stExpander"] details {{border:none !important; border-bottom:1px solid #E3DED6 !important;
          border-radius:0 !important; background:transparent !important;}}
      .st-key-{key} [data-testid="stExpander"] summary {{padding:14px 0 8px 0 !important; background:transparent !important;}}
      .st-key-{key} [data-testid="stExpander"] summary:hover p {{color:{BLUE} !important;}}
      .st-key-{key} [data-testid="stExpander"] summary p {{display:flex; align-items:center; gap:14px; margin:0;
          font-size:1.02rem !important; font-weight:600; color:{NAVY}; text-transform:uppercase; letter-spacing:.8px;}}
      .st-key-{key} [data-testid="stExpander"] summary p::before {{content:"{n}"; font-family:{SERIF}; font-size:3rem; font-weight:400; color:{BLUE};
          line-height:1; min-width:1.4rem; letter-spacing:0;}}
      .st-key-{key} [data-testid="stExpanderDetails"] {{padding-left:0 !important; padding-right:0 !important;}}
      .st-key-{key} [data-testid="stExpanderDetails"] [data-testid="stExpander"] details {{border:1px solid #E3DED6 !important;
          border-radius:6px !important;}}
      .st-key-{key} [data-testid="stExpanderDetails"] [data-testid="stExpander"] summary {{padding:8px 12px !important;}}
      .st-key-{key} [data-testid="stExpanderDetails"] [data-testid="stExpander"] summary p {{font-size:.9rem !important; font-weight:400;
          color:#1D2A2E; text-transform:none; letter-spacing:normal;}}
      .st-key-{key} [data-testid="stExpanderDetails"] [data-testid="stExpander"] summary p::before {{content:none;}}
      .st-key-{key} [data-testid="stExpanderDetails"] [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{padding:0 12px 12px 12px !important;}}
    </style>""", unsafe_allow_html=True)
    with st.container(key=key):
        return st.expander(title, expanded=expanded)


CAP_TEXT = {"atraque_directo": "un muelle de atraque directo", "rampa_roro": "una rampa RoRo", "grua_lolo": "grúas de muelle",
            "almacen": "almacén", "paletizado": "zona de paletizado", "atraque": "atraque"}
VESSEL_TEXT = {"lolo": "El portacontenedores sin grúas", "roro": "El buque RoRo",
               "multiproposito": "El buque multipropósito (como la flota actual)", "feeder": "El feeder", "ruta3": "El buque de la Ruta 3"}


def node_name(n: str) -> str:
    try:
        return tables().node(n)["name"]
    except KeyError:
        return n


def humanize(plan) -> list[str]:
    """Incompatibilidades en lenguaje claro, agrupadas por lo que falta y con la solución."""
    import re

    tb = tables()
    missing: dict[str, dict] = {}          # cap@nodo → {quién lo pide}
    other = []
    for v in plan.violations:
        v = re.sub(r"^\[[\w_]+\] ", "", v)
        m = re.match(r"^(\w+)=(\w+) exige '(\w+)@(\w+)'", v)
        mb = re.match(r"^buque (\w+) \((\w+)\) exige '(\w+)@(\w+)'", v)
        mf = re.match(r"^buque (\w+) \((\w+)\): no puede transbordar en el fondeo (\w+)", v)
        mr = re.match(r"^[RS]\d+: (.*)", v)
        mi = re.match(r"^Isla (\w+): ninguna ruta modelada", v)
        if m:
            d, o, cap, node = m.groups()
            missing.setdefault(f"{cap}@{node}", set()).add(f"«{tb.option(d, o)['label']}»")
        elif mb:
            _, vt, cap, node = mb.groups()
            missing.setdefault(f"{cap}@{node}", set()).add(VESSEL_TEXT.get(vt, vt).replace("El ", "el "))
        elif mf:
            _, vt, node = mf.groups()
            other.append(f"{VESSEL_TEXT.get(vt, vt)} no puede descargar a gabarra en <b>{node_name(node)}</b>: necesita atraque "
                         "directo. <b>Solución:</b> cambia la operación de esa isla a atraque directo o rampa, con su obra.")
        elif mr:
            other.append(mr.group(1) + ".")
        elif mi:
            other.append(f"Con esta combinación no hay ruta definida para {ISLAND_LABEL.get(mi.group(1), mi.group(1))}.")
        else:
            other.append(v)
    by_node: dict[str, list] = {}
    for key, who in missing.items():
        cap, node = key.split("@")
        by_node.setdefault(node, []).append((cap, who))
    out = []
    for node, items in by_node.items():
        caps = sorted({c for c, _ in items})
        who = sorted({w for _, ws in items for w in ws})
        fixes = []
        for r in tb.decisions.to_dict("records"):
            prov = set(r["provides"].split(";")) if r["provides"] else set()
            if all(f"{c}@{node}" in prov for c in caps):
                fixes.append((DECISION_LABEL.get(r["decision"], r["decision"]), r["label"]))
        fix = ""
        if fixes:
            dec = fixes[0][0]
            fix = f" <b>Solución:</b> en «{dec}» elige " + " o ".join(f"«{l}»" for d_, l in fixes if d_ == dec) + "."
        elif tb.node(node)["kind"] == "puerto_origen":
            fix = (" <b>Solución:</b> en «Terminal en Guayaquil» elige una terminal que la tenga (RoRo o multipropósito), "
                   "o cambia el buque principal.")
        who_txt = " y ".join(who) if len(who) <= 2 else ", ".join(who[:-1]) + " y " + who[-1]
        out.append(f"Falta {' y '.join(CAP_TEXT.get(c, c) for c in caps)} en <b>{node_name(node)}</b>; "
                   f"{'lo necesitan' if len(who) > 1 else 'lo necesita'} {who_txt}.{fix}")
    return out + list(dict.fromkeys(other))


def studies(plan) -> list[tuple[str, str]]:
    """(motivo, qué validar) de cada estudio que exige la configuración."""
    tb = tables()
    rules = tb.rules.set_index("id")
    out = []
    for s in plan.studies:
        rid = s.split(":")[0]
        reason = s.split(":", 1)[1].strip() if ":" in s else s
        val = rules.loc[rid, "validate"] if rid in rules.index and "validate" in rules.columns else ""
        out.append((reason, val))
    return out


MODE_BOX = {"maritimo_principal": ("Buque principal", NAVY), "maritimo_ruta3": ("Buque de la Ruta 3", AMBER),
            "maritimo_feeder": ("Feeder desde Baltra", TEAL), "gabarra": ("Transbordo a gabarra", "#8FB3BC"),
            "cruce_canal": ("Cruce del canal", TEAL), "terrestre": ("Camión", GREY)}


def _short(n: str) -> str:
    return node_name(n).replace("Fondeo de ", "fondeo de ").replace("Fondeo del ", "fondeo del ")


def chain_html(plan, reg, demand_t: dict) -> str:
    """Cadena logística de la solución en dos tablas: el continente (por línea) y cada isla, de la entrega en
    PuertoGal al patio de destino."""
    tb = tables()
    vt = plan.config.get("buque_principal", "")
    vlabel = tb.vessel(vt)["label"] if vt in set(tb.vessel_types["type"]) else vt
    origin, r3 = plan.origin, getattr(plan, "origin_r3", None)

    def gye(o):
        if o == "caraguay":
            return ["PuertoGal (8–9 días de recepción)", f"Porteo en camión a {node_name(o)}", f"{node_name(o)}, con las grúas del buque"]
        return ["PuertoGal", "Sin porteo: muelle en el mismo recinto", node_name(o)]

    has_r3 = any(tb.link(l)["mode"] == "maritimo_ruta3" for p_ in plan.routes.values() for l in p_)
    cont = [("Rutas 1-2", *gye(origin))]
    if has_r3:
        cont.append(("Ruta 3", *gye(r3 or origin)))
    th = lambda cols: "<thead><tr>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr></thead>"
    rows = "".join(f'<tr><td class="first">{r[0]}</td>' + "".join(f"<td>{x}</td>" for x in r[1:]) + "</tr>" for r in cont)
    t1 = (f'<div class="gls-tw"><table class="gls-t">{th(["Línea", "Recepción y consolidación", "Traslado al muelle", "Carga del buque"])}'
          f"<tbody>{rows}</tbody></table></div>")
    keys = [k for k in plan.routes if not k.startswith("retorno")]
    prefer = [k for k in keys if "|" not in k or k.endswith("|multiescala")]
    out = []
    for key in prefer:
        isl = key.split("|")[0]
        path = plan.routes[key]
        sea, transfer, land = [], "Directo al muelle", "—"
        for lid in path:
            lk = tb.link(lid)
            f, t, m = tb.ends(lid, origin, r3)
            if m.startswith("maritimo"):
                sea.append(_short(t))
            elif m == "gabarra":
                transfer = f"Gabarra de {_short(f)} a {_short(t)}"
            elif m == "cruce_canal":
                transfer = f"Cruce del canal: {_short(f)} → {_short(t)}"
            elif m == "terrestre":
                land = f"Camión a {node_name(t)}"
        m0 = next((tb.link(l)["mode"] for l in path if tb.link(l)["mode"].startswith("maritimo")), "")
        ship = {"maritimo_principal": f"Buque principal ({vlabel.lower()})", "maritimo_ruta3": "Buque de la Ruta 3",
                "maritimo_feeder": "Feeder desde el hub"}.get(m0, "")
        if m0 == "maritimo_feeder":
            ship = "Buque principal al hub de Baltra y feeder"
        dest = node_name(tb.link(path[-1])["to"])
        out.append([ISLAND_LABEL.get(isl, isl), fmt(demand_t.get(isl, float("nan"))), f"{ship}: " + " → ".join(sea), transfer, land, dest])
    rows = "".join(f'<tr><td class="first">{r[0]}</td><td class="num">{r[1]}</td>' + "".join(f"<td>{x}</td>" for x in r[2:]) + "</tr>"
                   for r in out)
    t2 = (f'<div class="gls-tw"><table class="gls-t">{th(["Isla", "t/año", "Transporte marítimo (escalas)", "Transbordo", "Transporte terrestre", "Destino"])}'
          f"<tbody>{rows}</tbody></table></div>")
    cap = lambda t: f'<div class="gls-label" style="margin:14px 0 2px 0">{t}</div>'
    return TABLE_CSS + cap("1 · En el continente") + t1 + cap("2 · Del barco al patio de destino en cada isla") + t2


@st.cache_data(show_spinner="Simulando la operativa de esta combinación…", max_entries=12)
def ops_for_config(scenario: str, config_items: tuple, family: str, year: int, n_sims: int, extra: tuple = ()) -> dict:
    """B1 + B2 + B3 para cualquier combinación de decisiones (con datos de diseño introducidos por el usuario)."""
    from gls import network, operations
    from gls.orchestrator import annual_inbound_by_island, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    reg = registry_with(sc.resolved_registry(), dict(extra))
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, "custom", sc.percentiles.capacity)
    plan = network.run(reg, "custom", 0, base, des.design_demand_t_year, config={**dict(config_items), "family": family}, tables=tables())
    plan = __import__("dataclasses").replace(plan, status="viable" if plan.status != "inviable" else "inviable")
    o = operations.run(reg, plan, des, d, year=year)
    F = o.fields
    return {"islands": F["e2e_days"].coords["island"], "e2e": F["e2e_days"].values.copy(), "e2e_max": o.extras.get("e2e_max_days"),
            "freq": F["frequency_per_month"].values.copy(), "pgap": F["p_gap_gt_autonomy"].values.copy(),
            "comp": F["contour_compliance"].values.copy(), "calibration": pd.DataFrame(o.calibration), "lines": o.lines,
            "notes": o.notes, "pending": o.pending}


# ------------------------------------------------------------ B3: simulación con valores del usuario
@st.cache_data(show_spinner="Simulando el año de operación (SimPy)…", max_entries=10)
def ops_sim(scenario: str, config_items: tuple, family: str, year: int, n_sims: int, overrides: tuple = ()) -> dict:
    """B1 + B2 + B3 de una configuración (la solución definida en B2) con overrides libres (flota, calendario, ritmos…)."""
    from gls import network, operations
    from gls.orchestrator import annual_inbound_by_island, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    reg = registry_with(sc.resolved_registry(), dict(overrides))
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, "custom", sc.percentiles.capacity)
    plan = network.run(reg, "custom", 0, base, des.design_demand_t_year, config={**dict(config_items), "family": family}, tables=tables())
    plan = __import__("dataclasses").replace(plan, status="viable" if plan.status != "inviable" else "inviable")
    o = operations.run(reg, plan, des, d, year=year)
    F = o.fields
    return {"islands": F["e2e_days"].coords["island"], "e2e": F["e2e_days"].values.copy(), "e2e_max": o.extras.get("e2e_max_days"),
            "freq": F["frequency_per_month"].values.copy(), "occ": F["berth_occupancy"].values.copy(),
            "pgap": F["p_gap_gt_autonomy"].values.copy(), "comp": F["contour_compliance"].values.copy(),
            "calibration": pd.DataFrame(o.calibration), "trace": pd.DataFrame(o.trace), "lines": o.lines,
            "notes": o.notes, "pending": o.pending, "reception": pd.DataFrame(o.extras.get("reception", [])),
            "consolidation": pd.DataFrame(o.extras.get("consolidation", [])),
            "contour": reg.get("ops.contour.e2e_max_days") if "ops.contour.e2e_max_days" in reg else float("nan"),
            "autonomy": reg.get("ops.res.autonomy.perishable") if "ops.res.autonomy.perishable" in reg else float("nan")}


@st.cache_data(show_spinner="Calculando CapEx y OpEx (B4)…", max_entries=10)
def cost_run(scenario: str, config_items: tuple, family: str, year: int, n_sims: int, overrides: tuple = ()):
    """B1 + B2 + B3 + B4 de la solución definida en B2 (con la flota fijada, si la hay). Devuelve el CostFrame."""
    from gls import costs, network, operations
    from gls.orchestrator import annual_inbound_by_island, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    reg = registry_with(sc.resolved_registry(), dict(overrides))
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, "custom", sc.percentiles.capacity)
    plan = network.run(reg, "custom", 0, base, des.design_demand_t_year, config={**dict(config_items), "family": family}, tables=tables())
    plan = __import__("dataclasses").replace(plan, status="viable" if plan.status != "inviable" else "inviable")
    o = operations.run(reg, plan, des, d, year=year)
    return costs.run(reg, plan, des, o, d, tables=tables())


@st.cache_data(show_spinner="Simulando toda la concesión, año a año (B3 + B4)…", max_entries=24)
def horizon_run(scenario: str, config_items: tuple, family: str, n_sims: int, overrides: tuple = ()) -> dict:
    """Toda la concesión año a año con la flota fijada (auditoría 17/12/2026, P8): `gls.orchestrator.run_horizon`."""
    from gls import network
    from gls.orchestrator import annual_inbound_by_island, run_horizon, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = n_sims
    reg = registry_with(sc.resolved_registry(), dict(overrides))
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, "custom", sc.percentiles.capacity)
    plan = network.run(reg, "custom", 0, base, des.design_demand_t_year, config={**dict(config_items), "family": family}, tables=tables())
    plan = __import__("dataclasses").replace(plan, status="viable" if plan.status != "inviable" else "inviable")
    df = run_horizon(reg, plan, des, d, tables=tables())
    return {"df": df, "capex0": df.attrs.get("capex_initial_usd", np.nan)}


def cost_path(cf, reg) -> pd.DataFrame:
    """Senda anual del coste (lente de sistema, media de las simulaciones) en USD reales y nominales, desde el
    inicio de la operación: OpEx, CapEx (inicial y reposiciones) e índice de IPC (Javi 16/12/2026). Con alguna línea
    sin cifra el total del año es NaN."""
    from gls.finance import cpi_index, nominal_costs

    cols = ["Año", "Índice IPC", "OpEx real (USD)", "OpEx nominal (USD)", "CapEx real (USD)", "CapEx nominal (USD)"]
    if cf is None or cf.stub or not len(cf.lines):
        return pd.DataFrame(columns=cols)
    L = cf.lines
    real = (L["naturaleza"] != "transferencia").to_numpy()
    ox = (L["kind"] == "opex").to_numpy() & real
    cx = (L["kind"] == "capex").to_numpy() & real
    nom = nominal_costs(cf, reg)
    m = lambda a: np.mean(np.sum(a, axis=2), axis=0)          # NaN si falta alguna línea: nunca se rellena con 0
    df = pd.DataFrame({"Año": cf.years, "Índice IPC": cpi_index(reg, cf.years),
                       "OpEx real (USD)": m(cf.values[:, :, ox]), "OpEx nominal (USD)": m(nom[:, :, ox]),
                       "CapEx real (USD)": m(cf.values[:, :, cx]), "CapEx nominal (USD)": m(nom[:, :, cx])}, columns=cols)
    return df.reset_index(drop=True)


def itineraries() -> pd.DataFrame:
    """Tiempos de cada viaje de los itinerarios SPTMF (días), una fila por buque y viaje."""
    d = pd.read_csv(PROJECT_ROOT / "data" / "inputs" / "operations" / "itinerarios_2026.csv", parse_dates=["date"])
    rows = []
    for (route, vessel, voy), g in d.groupby(["route", "vessel", "voyage"]):
        e = {(x.event, x.port): x.date for x in g.itertuples()}
        gy = lambda ev: e.get((ev, "guayaquil"))
        stays = {p: (e[("salida", p)] - e[("llegada", p)]).days for p in ("san_cristobal", "santa_cruz", "floreana", "isabela")
                 if ("llegada", p) in e and ("salida", p) in e}
        first = min((e[("llegada", p)] for p in ("san_cristobal", "floreana") if ("llegada", p) in e), default=None)
        ret = e.get(("retorno", "guayaquil"))
        vac = (ret - e[("llegada", "san_cristobal_vacios")]).days if ret is not None and ("llegada", "san_cristobal_vacios") in e else np.nan
        rows.append({"Ruta": "Rutas 1-2" if route == "r12" else "Ruta 3", "Buque": vessel.title(), "Llegada a Guayaquil": gy("llegada"),
                     "Espera hasta el embarque (d)": (gy("embarque_inicio") - gy("llegada")).days,
                     "Carga (d)": (gy("zarpe") - gy("embarque_inicio")).days, "Zarpe": gy("zarpe"),
                     "Navegación (d)": (first - gy("zarpe")).days if first is not None else np.nan,
                     "San Cristóbal (d)": stays.get("san_cristobal", np.nan), "Santa Cruz (d)": stays.get("santa_cruz", np.nan),
                     "Floreana (d)": stays.get("floreana", np.nan), "Isabela (d)": stays.get("isabela", np.nan),
                     "Vuelta a San Cristóbal por vacíos (d)": vac,
                     "Escala en Isabela": "sí" if ("escala", "isabela") in e else ""})
    return pd.DataFrame(rows).sort_values(["Ruta", "Zarpe"])


# ------------------------------------------------------------ B3: recorrido animado de un contenedor
def _along(pts, frac):
    """Punto a una fracción de la longitud de una polilínea."""
    if len(pts) == 1:
        return pts[0]
    seg = [haversine(a, b) for a, b in zip(pts, pts[1:])]
    tot = sum(seg) or 1.0
    target, acc = frac * tot, 0.0
    for (a, b), L in zip(zip(pts, pts[1:]), seg):
        if acc + L >= target:
            f = (target - acc) / L if L else 0
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
        acc += L
    return pts[-1]


def journey_timeline(line, cargo_by_island: dict, prods: dict, load_days: float, speed: float, reg,
                     routes: dict | None = None, feeders: dict | None = None) -> tuple[dict, float]:
    """Tramos (t0, t1, puntos, etapa) del buque y de un contenedor por isla, en días, para un viaje tipo.
    `routes[isla]`: tramos (desde, hasta, modo) que siguen a la escala del buque (gabarra, feeder, camión, cruce del canal).
    `feeders[isla]`: {"wait", "load", "speed", "dis"} del feeder desde el hub."""
    tb = tables()
    xy = {r.id: (float(r.lat), float(r.lon)) for r in tb.nodes.itertuples() if str(r.lat) not in ("", "nan")}
    links = tb.links
    pat = line.patterns[0]
    origin = line.origin
    actors = {"Buque": []}
    t = 0.0
    actors["Buque"].append((t, t + load_days, [xy[origin]], f"Carga en {node_name(origin)}"))
    road_pg = path_between("puertogal", origin, xy)[0] if "puertogal" in xy and origin in xy else [xy[origin]]
    t += load_days
    prev = origin
    island_events = {}
    for s in pat.stops:
        pts, _ = path_between(prev, s.node, xy)
        dur = s.nm_from_prev / speed / 24
        actors["Buque"].append((t, t + dur, pts, f"Navegación hacia {node_name(s.node)}"))
        t += dur
        t_here = sum(cargo_by_island.get(i, 0.0) for i in s.islands)
        prod = prods.get(s.node, s.prod_t_per_day)
        dis = max(s.min_stay_days, t_here / prod) if s.islands and prod else s.min_stay_days
        actors["Buque"].append((t, t + dis + s.dwell_days, [xy[s.node]], f"Descarga en {node_name(s.node)}"))
        for i in s.islands:
            island_events[i] = {"node": s.node, "arrive": t, "mid": t + dis / 2, "leave": t + dis + s.dwell_days, "ret": s.return_call_days}
        t += dis + s.dwell_days
        prev = s.node
    ret_call = sum(s.return_call_days for s in pat.stops)
    if ret_call:
        sc_node = next((s.node for s in pat.stops if s.return_call_days), prev)
        back, _ = path_between(prev, sc_node, xy)
        actors["Buque"].append((t, t + 0.2, back, "Vuelta a San Cristóbal por vacíos"))
        actors["Buque"].append((t + 0.2, t + 0.2 + ret_call, [xy[sc_node]], "Embarque de vacíos en San Cristóbal"))
        t += 0.2 + ret_call
        prev = sc_node
    pts, _ = path_between(prev, origin, xy)
    dur = pat.nm_return / speed / 24
    actors["Buque"].append((t, t + dur, pts, "Navegación de regreso a Guayaquil"))
    T = t + dur
    # contenedores: PuertoGal → porteo → buque → (hub → feeder) → gabarra → camión → patio → vacío de vuelta
    STEP = {"gabarra": (0.15, "Transbordo en gabarra"), "terrestre": (0.2, "Camión"), "cruce_canal": (0.15, "Cruce del canal")}
    links = tb.links.to_dict("records")
    end_all = T
    for i, ev in island_events.items():
        legs = (routes or {}).get(i)
        if legs is None:                          # sin rutas: gabarra y camión desde el nodo de la escala
            berth = next((l["to"] for l in links if l["from"] == ev["node"] and l["mode"] == "gabarra"), None)
            dest = next((l["to"] for l in links if l["from"] == (berth or ev["node"]) and l["mode"] == "terrestre"), None)
            legs = ([(ev["node"], berth, "gabarra")] if berth else []) + ([(berth or ev["node"], dest, "terrestre")] if dest else [])
        legs = [x for x in legs if x[0] in xy and x[1] in xy]
        seq = [(-1.0, 0.0, [road_pg[0]], "Recepción en PuertoGal"), (0.0, 0.3, road_pg, "Porteo PuertoGal → muelle"),
               (0.3, ev["mid"], None, "A bordo")]
        t0, back = ev["mid"], []
        for f, to, mode in legs:
            pts = path_between(f, to, xy)[0]
            if mode == "maritimo_feeder":
                fd = (feeders or {}).get(i, {})
                w, ld = fd.get("wait", 0.0), fd.get("load", 0.0)
                sail = haversine(xy[f], xy[to]) / 1.852 / max(fd.get("speed", 10.0), 1e-6) / 24 * 1.15
                seq.append((t0, t0 + w, [xy[f]], "Espera en el hub de Baltra al feeder"))
                seq.append((t0 + w, t0 + w + ld, [xy[f]], "Carga en el feeder"))
                seq.append((t0 + w + ld, t0 + w + ld + sail, pts, f"Feeder hacia {NODE_SHORT.get(to, to)}"))
                t0 += w + ld + sail + fd.get("dis", 0.0) / 2
                back.append((pts[::-1], sail, "Vacío de vuelta al hub en feeder"))
            else:
                d, lab = STEP.get(mode, (0.2, mode))
                lab = "Camión al centro de desconsolidación" if mode == "terrestre" and to in ("sc_desconsolidacion", "puerto_ayora") else lab
                seq.append((t0, t0 + d, pts, lab))
                t0 += d
                back.append((pts[::-1], d, {"gabarra": "Vacío en gabarra", "terrestre": "Vacío de vuelta en camión",
                                            "cruce_canal": "Vacío de vuelta por el canal"}.get(mode, "Vacío de vuelta")))
        last = legs[-1][1] if legs else ev["node"]
        ret_t = max(t0 + 0.5, (ev["leave"] + (ev["ret"] or 0)) - sum(x[1] for x in back) - 0.05)
        seq.append((t0, ret_t, [xy[last]], "Desconsolidación"))
        t1 = ret_t
        for pts, d, lab in reversed(back):
            seq.append((t1, t1 + d, pts, lab))
            t1 += d
        seq.append((t1, max(t1, T), None, "Vacío a bordo, de vuelta a Guayaquil"))
        end_c = max(t1, T)
        seq.append((end_c, end_c + 0.3, road_pg[::-1], "Vacío a PuertoGal"))
        end_all = max(end_all, end_c + 0.3)
        actors[f"Contenedor {ISLAND_LABEL.get(i, i)}"] = seq
    return actors, end_all


def _pos(actor_segs, vessel_segs, t):
    for t0, t1, pts, stage in actor_segs:
        if t0 <= t <= t1:
            if pts is None:
                return _pos(vessel_segs, vessel_segs, t)[0], stage
            frac = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            return _along(pts, frac), stage
    last = actor_segs[-1]
    return (_along(last[2], 1.0) if last[2] else _pos(vessel_segs, vessel_segs, t)[0]), last[3]


def journey_figure(actors: dict, T: float, view: str, step: float = 0.25):
    import plotly.graph_objects as go

    views, _ = map_tables()
    v = views.set_index("id").loc[view]
    vessel = actors["Buque"]
    names = list(actors)
    colors = {"Buque": NAVY}
    for nme in names:
        if nme.startswith("Contenedor"):
            isl = next((k for k, lab in ISLAND_LABEL.items() if nme.endswith(lab)), "")
            colors[nme] = ISLAND_COLOR.get(isl, AMBER)
    times = list(np.arange(-1.0, T + step, step))
    route = [p for seg in vessel for p in seg[2]]
    base = go.Scattermap(lat=[p[0] for p in route], lon=[p[1] for p in route], mode="lines",
                         line=dict(width=2, color="rgba(255,255,255,0.55)"), hoverinfo="skip", showlegend=False)

    def traces(t):
        out = []
        for nme in names:
            (la, lo), stage = _pos(actors[nme], vessel, t)
            out.append(go.Scattermap(lat=[la], lon=[lo], mode="markers+text", name=nme,
                                     marker=dict(size=16 if nme == "Buque" else 12, color=colors[nme]),
                                     text=[stage], textposition="top right", textfont=dict(color="#FFFFFF", size=11),
                                     hovertemplate=f"{nme}<br>{stage}<extra></extra>"))
        return out

    fig = go.Figure(data=[base] + traces(times[0]))
    fig.frames = [go.Frame(data=traces(t), traces=list(range(1, len(names) + 1)), name=f"{t:.2f}") for t in times]
    fig.update_layout(
        map=dict(style="white-bg", layers=[SATELLITE, LABELS], center=dict(lat=float(v["lat"]), lon=float(v["lon"])), zoom=float(v["zoom"])),
        height=600, margin=dict(t=0, b=0, l=0, r=0), font=dict(family=FONT),
        legend=dict(bgcolor="rgba(255,255,255,0.9)", x=0.01, y=0.99, font=dict(color=NAVY, size=11)),
        updatemenus=[dict(type="buttons", x=0.01, y=0.02, xanchor="left", yanchor="bottom", direction="left",
                          buttons=[dict(label="▶ Reproducir", method="animate",
                                        args=[None, dict(frame=dict(duration=120, redraw=True), fromcurrent=True, transition=dict(duration=0))]),
                                   dict(label="Pausa", method="animate", args=[[None], dict(mode="immediate", frame=dict(duration=0))])])],
        sliders=[dict(x=0.18, y=0.02, len=0.8, currentvalue=dict(prefix="Día ", font=dict(size=12, color=NAVY)),
                      steps=[dict(method="animate", label=f"{t:.0f}" if abs(t - round(t)) < 1e-9 else "",
                                  args=[[f"{t:.2f}"], dict(mode="immediate", frame=dict(duration=0, redraw=True))]) for t in times])])
    return fig


# ------------------------------------------------------------ Resumen: visor del sistema (animación de un año)
VIEWER_VIEWS = ["ruta", "guayaquil", "archipielago", "san_cristobal", "santa_cruz", "isabela", "floreana"]
LINE_NAME = {"principal": "Rutas 1-2", "ruta3": "Ruta 3", "feeder": "Feeder desde Baltra"}
LINE_COLOR = {"principal": "#1F5C6B", "ruta3": "#C9765F", "feeder": TEAL}


@st.cache_data(show_spinner="Simulando el año de operación de esta solución…", max_entries=12)
def viewer_run(scenario: str, config_items: tuple, family: str, year: int, extra: tuple = ()) -> dict:
    """B1 + B2 + B3 (una simulación con traza) de una combinación de decisiones, para el visor."""
    from gls import network, operations
    from gls.orchestrator import annual_inbound_by_island, size_design

    sc = load_scenario(scenario)
    sc.simulation.n_sims = 200
    reg = registry_with(sc.resolved_registry(), dict(extra))
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    des = size_design(reg, d, "custom", sc.percentiles.capacity)
    plan = network.run(reg, "custom", 0, base, des.design_demand_t_year, config={**dict(config_items), "family": family}, tables=tables())
    plan = __import__("dataclasses").replace(plan, status="viable" if plan.status != "inviable" else "inviable")
    o = operations.run(reg, plan, des, d, n_sims=1, year=year)
    get = lambda pid: float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else float("nan")
    return {"plan": plan, "trace": o.trace, "lines": o.lines, "notes": o.notes, "pending": o.pending,
            "params": {pid: get(pid) for pid in (
                "ops.res.autonomy.perishable", "net.unit.t_per_container", "ops.barge.sc_fondeo.cycle_hours",
                "ops.barge.itabaca_fondeo.cycle_hours", f"net.barge.{plan.config.get('flota_transbordo', '')}.capacity_containers",
                f"net.barge.{plan.config.get('flota_transbordo', '')}.sc_fondeo.count",
                f"net.barge.{plan.config.get('flota_transbordo', '')}.itabaca_fondeo.count", "ops.truck.santa_cruz.count",
                "ops.truck.san_cristobal.count", "ops.truck.santa_cruz.cycle_minutes", "ops.truck.san_cristobal.cycle_minutes",
                "ops.road.itabaca_puerto_ayora.trip_minutes")}}


def _r(pts):
    return [[round(a, 5), round(b, 5)] for a, b in pts]


def viewer_panel(run: dict, title: str, subtitle: str, line_name=None) -> dict:
    """Datos de un panel del visor: red, buques (tramos y escalas en días del año), gabarras, camiones e islas.

    Una isla servida por feeder se abastece cuando el feeder descarga en ella, no cuando el troncal deja su carga en el
    hub (Javi 16/12/2026): los días sin recibir carga y lo descargado en el año cuentan solo las descargas en la isla.
    `line_name(role)` da el nombre de cada línea según la alternativa (por defecto, `LINE_NAME`)."""
    tb = tables()
    line_name = line_name or (lambda r: LINE_NAME.get(r, r))
    roles = {ln["role"] for ln in run["lines"]}
    hub_node = next((ln["origin"] for ln in run["lines"] if ln["role"] == "feeder"), None)
    short = {"principal": "T" if "feeder" in roles else "R1-2", "ruta3": "R3", "feeder": "F"}
    xy = _coords(tb)
    plan, par = run["plan"], run["params"]
    legs = []
    feeder_route = next(([ln["patterns"][0]["stops"], ln] for ln in run["lines"] if ln["role"] == "feeder"), None)
    if feeder_route:                     # el feeder reparte en recorrido triangular: se dibuja su recorrido, no hub ↔ cada isla
        stops_f, ln_f = feeder_route
        hub = next((l["from"] for l in plan.legs if l["mode"] == "maritimo_feeder"), None)
        seq = [hub, *stops_f, hub] if hub else []
        c, dash, w = MODE_STYLE["maritimo_feeder"]
        for a, b in zip(seq, seq[1:]):
            if a in xy and b in xy:
                legs.append({"pts": _r(path_between(a, b, xy)[0]), "color": c, "w": w + 1, "dash": "6 6",
                             "label": f"Feeder: {NODE_SHORT.get(a, a)} → {NODE_SHORT.get(b, b)}"})
    for leg in plan.legs:
        a, b, m = leg["from"], leg["to"], leg["mode"]
        if feeder_route and m == "maritimo_feeder":
            continue
        if a in xy and b in xy:
            c, dash, w = MODE_STYLE[m]
            legs.append({"pts": _r(path_between(a, b, xy)[0]), "color": c, "w": w, "dash": None if dash == "solid" else "6 6",
                         "label": MODE_LABEL[m]})
    nd = tb.nodes.set_index("id")
    nodes = [{"lat": xy[n][0], "lon": xy[n][1], "name": nd.loc[n, "name"], "color": KIND_COLOR.get(nd.loc[n, "kind"], "#FFFFFF")}
             for n in plan.active_nodes if n in xy]
    tr = pd.DataFrame(run["trace"]).rename(columns={"from": "src"})
    for col in ("src", "to", "node", "islands", "hub_islands", "delivered", "t", "start_dis", "end_dis"):
        if col not in tr.columns:
            tr[col] = np.nan
    vessels, transfers = [], []
    isl_deliv = {i: [] for i in DESTINATION_ISLANDS}
    if not tr.empty:
        for (line, vessel), g in tr.groupby(["line", "vessel"]):
            g = g[g["stage"] != "Navegación y retorno"].sort_values(["start", "end"])
            segs, home = [], None
            for x in g.itertuples():
                stage = x.stage
                if stage == "Tramo" and x.src in xy and x.to in xy:
                    tons = float(x.t) if not pd.isna(x.t) else 0.0
                    segs.append({"t0": x.start, "t1": x.end, "kind": "mar", "pts": _r(path_between(x.src, x.to, xy)[0]),
                                 "text": f"navegando hacia {NODE_SHORT.get(x.to, x.to)}", "tons": tons, "tons_after": tons})
                elif isinstance(x.node, str) and x.node in xy:
                    at = list(xy[x.node])
                    home = home or (at if stage.startswith(("Espera en", "Carga en")) else None)
                    if stage.startswith("Escala de retorno"):
                        f = x.src
                        if isinstance(f, str) and f in xy and f != x.node:
                            mid = x.start + min(0.25, (x.end - x.start) / 3)
                            segs.append({"t0": x.start, "t1": mid, "kind": "mar", "pts": _r(path_between(f, x.node, xy)[0]),
                                         "text": f"vuelve a {NODE_SHORT.get(x.node, x.node)} por vacíos", "tons": 0.0, "tons_after": 0.0})
                            segs.append({"t0": mid, "t1": x.end, "kind": "escala", "at": at, "text": "embarque de vacíos",
                                         "tons": 0.0, "tons_after": 0.0})
                            continue
                        segs.append({"t0": x.start, "t1": x.end, "kind": "escala", "at": at, "text": "embarque de vacíos", "tons": 0.0, "tons_after": 0.0})
                    elif stage.startswith("Escala "):
                        tons_before = segs[-1]["tons"] if segs else 0.0
                        t_here = float(x.t) if not pd.isna(x.t) else 0.0
                        to_hub = [i for i in str(x.hub_islands or "").split(";") if i in ISLAND_LABEL]
                        text = f"descarga en {NODE_SHORT.get(x.node, x.node)}"
                        if to_hub:
                            text += " (carga de " + ", ".join(ISLAND_LABEL[i] for i in to_hub) + " para el feeder)"
                        segs.append({"t0": x.start, "t1": x.end, "kind": "escala", "at": at, "text": text, "tons": tons_before,
                                     "tons_after": max(0.0, tons_before - t_here)})
                        got = x.delivered if isinstance(x.delivered, dict) else None
                        for i in str(x.islands or "").split(";"):
                            if i in isl_deliv and not pd.isna(x.end_dis):
                                q_i = float(got.get(i, 0.0)) if got is not None else t_here
                                isl_deliv[i].append([round(float(x.end_dis), 3), round(q_i, 1)])
                        if tb.node(x.node)["kind"] == "fondeo" and not pd.isna(x.start_dis):
                            transfers.append(("barge", x.node, float(x.start_dis), float(x.end_dis), t_here))
                        else:
                            transfers.append(("truck", x.node, float(x.start_dis), float(x.end_dis), t_here))
                    else:
                        tons = float(x.t) if stage.startswith("Carga en") and not pd.isna(x.t) else 0.0
                        segs.append({"t0": x.start, "t1": x.end, "kind": "origen", "at": at, "text": stage[0].lower() + stage[1:],
                                     "tons": tons, "tons_after": tons})
            home = home or (segs[0].get("at") if segs and segs[0].get("at") else list(xy.get(plan.origin, (0, 0))))
            vessels.append({"name": f"{line_name(line)} · buque {vessel + 1}", "short": f"{short.get(line, line)}·{vessel + 1}",
                            "color": LINE_COLOR.get(line, NAVY), "home": home, "segs": segs,
                            "home_text": f"En el hub de {NODE_SHORT.get(hub_node, hub_node)}" if line == "feeder" and hub_node else "En Guayaquil"})
    # gabarras (fondeo → muelle) y camiones (muelle → patio) durante cada descarga
    links = tb.links.to_dict("records")
    fleet = plan.config.get("flota_transbordo", "")
    tr_items = []
    by_key = {}
    for kind, node, t0, t1, tons in transfers:
        by_key.setdefault((kind, node), []).append([round(t0, 4), round(t1, 4), round(tons, 1)])
    trip_t = par.get(f"net.barge.{fleet}.capacity_containers", float("nan")) * par.get("net.unit.t_per_container", float("nan"))
    for (kind, node), wins in by_key.items():
        berth = node
        if kind == "barge":
            berth = next((l["to"] for l in links if l["from"] == node and l["mode"] == "gabarra"), None)
            if berth in xy:
                cyc_h = par.get(f"ops.barge.{node}.cycle_hours", float("nan"))
                n = par.get(f"net.barge.{fleet}.{node}.count", float("nan"))
                tr_items.append({"kind": "barge", "pts": _r(path_between(node, berth, xy)[0]), "windows": wins, "color": "#A9C6CC",
                                 "cycle": None if math.isnan(cyc_h) else cyc_h / 24, "n": 1 if math.isnan(n) else int(n),
                                 "trip_t": None if (math.isnan(trip_t) or math.isnan(n)) else trip_t})   # solo gabarras con datos
        dest = next((l["to"] for l in links if l["from"] == berth and l["mode"] == "terrestre"), None)
        if berth in xy and dest in xy:
            isl = tb.node(berth)["island"]
            cyc_m = par.get(f"ops.truck.{isl}.cycle_minutes", float("nan"))
            n = par.get(f"ops.truck.{isl}.count", float("nan"))
            lag = 0.0 if kind == "truck" else 0.02
            tr_items.append({"kind": "truck", "pts": _r(path_between(berth, dest, xy)[0]), "color": "#EDE8DF",
                             "windows": [[a + lag, b + lag, q] for a, b, q in wins],
                             "cycle": None if math.isnan(cyc_m) else cyc_m / 1440, "n": 1 if math.isnan(n) else int(n)})
    islands = [{"id": i, "label": ISLAND_LABEL[i], "color": ISLAND_COLOR[i], "deliv": sorted(isl_deliv[i])} for i in DESTINATION_ISLANDS]
    order = [r for r in ("principal", "ruta3", "feeder") if r in roles]
    line_legend = [[LINE_COLOR.get(r, NAVY), f"Buque: {line_name(r)}"] for r in order]
    return {"title": title, "subtitle": subtitle, "legs": legs, "nodes": nodes, "vessels": vessels, "transfers": tr_items, "islands": islands,
            "line_legend": line_legend}


def viewer_html(panels: list[dict], year: int, autonomy: float, t_per_container: float) -> str:
    import json

    views, _ = map_tables()
    v = views.set_index("id")
    label = {"ruta": "Ruta completa", "guayaquil": "Guayaquil", "archipielago": "Archipiélago", "san_cristobal": "San Cristóbal",
             "santa_cruz": "Santa Cruz", "isabela": "Isabela", "floreana": "Floreana"}
    vv = [{"id": k, "label": label[k], "lat": float(v.loc[k, "lat"]), "lon": float(v.loc[k, "lon"]),
           "zoom": int(round(float(v.loc[k, "zoom"]) + (0.4 if k == "ruta" else 1)))} for k in VIEWER_VIEWS if k in v.index]
    ships = []                                   # un buque por línea presente en algún panel, con el nombre de su alternativa
    for p in panels:
        for c, lab in p.get("line_legend", []):
            if [c, lab, True] not in ships:
                ships.append([c, lab, True])
    has = lambda c: any(c in lab for _, lab, _ in ships)
    legend = ships + [("#A9C6CC", "Gabarra (fondeo → muelle)", True), ("#EDE8DF", "Camión (muelle → patio)", True),
                      (MODE_STYLE["maritimo_principal"][0], "Derrota del troncal", False)]
    if has("Ruta 3"):
        legend.append((MODE_STYLE["maritimo_ruta3"][0], "Derrota Ruta 3", False))
    if has("Feeder"):
        legend.append((MODE_STYLE["maritimo_feeder"][0], "Derrota del feeder desde el hub (recorrido triangular)", False))
    legend.append((MODE_STYLE["terrestre"][0], "Carretera", False))
    data = {"panels": panels, "year": year, "autonomy": autonomy, "t_per_container": t_per_container, "views": vv, "legend": legend,
            "map_h1": 560, "map_h2": 470,
            "note": "Días sin recibir carga: tiempo desde la última descarga en la isla. Con hub, la carga que el troncal deja en el hub "
                    "no abastece a su isla hasta que el feeder la descarga allí. La barra va de 0 al doble de la autonomía; "
                    "la raya negra marca la autonomía de los perecederos: si la barra la pasa (rojo), la isla lleva más días sin carga de "
                    "los que aguantan sus perecederos; ámbar a partir del 70 %. Un año simulado (SimPy) con la demanda media del escenario. Gabarras y camiones se mueven a su ritmo real a "
                    "velocidades bajas (1 a 6 horas por segundo); más rápido, el trayecto se ilumina mientras hay descarga. "
                    "Ciclo del camión de San Cristóbal pendiente: solo se ilumina la carretera."}
    assets = Path(__file__).resolve().parent / "assets"
    html = (assets / "visor.html").read_text(encoding="utf-8")
    html = html.replace("/*LEAFLET_CSS*/", (assets / "leaflet" / "leaflet.css").read_text(encoding="utf-8"))   # Leaflet 1.9.4 (BSD-2)
    html = html.replace("/*LEAFLET_JS*/", (assets / "leaflet" / "leaflet.js").read_text(encoding="utf-8"))
    return html.replace("/*DATA*/", json.dumps(data, ensure_ascii=False, allow_nan=False, default=float))


def pending_label(pid: str, why: str) -> str:
    """Texto legible de un dato pendiente del registro (para los formularios del dashboard)."""
    p = pid.split(".")
    tb = tables()
    try:
        if p[0] == "ops" and p[1] == "prod":
            return f"{LINE_NAME.get(p[2], p[2])}: descarga en {node_name(p[3])} (t/día)"
        if p[0] == "ops" and p[1] in ("load", "reception"):
            what = "días de carga del buque" if p[1] == "load" else "ventana de recepción de carga (días)"
            return f"{LINE_NAME.get(p[2], p[2])}: {what} en {node_name(p[3])}"
        if p[0] == "net" and p[1] == "vessel":
            vt = tb.vessel(p[2])["label"] if p[2] in set(tb.vessel_types["type"]) else p[2]
            what = {"payload_t": "carga media por escala (t)", "capacity_t": "capacidad por escala (t)",
                    "speed_kn": "velocidad (nudos)", "availability": "disponibilidad anual (0–1)"}.get(p[3], p[3])
            return f"{vt}: {what}"
    except (KeyError, IndexError):
        pass
    return why


# ------------------------------------------------------------ Validación: todos los resultados en Excel
DESIGN_COLS = {"modo": "Cómo se dimensiona", "vessel": "Buque tipo", "capacity_t": "Capacidad por escala (t)",
               "cargo_per_call_t": "Carga media por escala (t)", "design_cargo_t": "Carga de diseño por escala (t)",
               "load_factor_mean": "Ocupación media", "calls_year": "Escalas al año", "headway_days": "Un zarpe cada (d)",
               "load_days": "Días en Guayaquil (carga y descarga)", "unload_days": "de ellos, descarga del retorno (d)",
               "sea_days": "Navegación (d)", "stop_days": "Días en las islas (d)", "rotation_days": "Rotación (d)",
               "fleet": "Buques", "wait_origin_days": "Espera en Guayaquil por viaje (d)", "idle_days_year": "Días de buque parado al año",
               "vessel_days_used": "Días de buque en servicio al año", "fleet_utilization": "Uso de la flota",
               "feasible_capacity": "Cumple capacidad", "feasible_service": "Cumple servicio", "binding": "Qué limita"}


def results_workbook(sol: dict, flota: dict | None, scenario: str, year: int, q: int, n_sims: int = 200,
                     meta: dict | None = None, warnings: list | None = None, internal: bool = True) -> bytes:
    """Libro Excel con todos los resultados de la solución definida: demanda (B1), red (B2), flota y operación (B3),
    inversión y coste de operación por partida (B4), checks, inputs del registro y datos pendientes. Lo desconocido va vacío (NaN), nunca como cero."""
    import io
    from datetime import datetime

    tb = tables()
    key_cfg = tuple(sorted(sol["cfg"].items()))
    fleet_ok = bool(flota) and flota.get("key") == key_cfg
    overrides = {**sol["tests"], **(flota["overrides"] if fleet_ok else {})}
    reg = registry_with(load_scenario(scenario).resolved_registry(), overrides)
    s = demand_summary(scenario, 1000, ())
    years, isl = s["years"], s["islands"]
    iy = years.index(year)
    dem_base = dict(zip(isl, s["island"][:, 0, :].mean(axis=0)))
    dem_y = dict(zip(isl, np.percentile(s["island"][:, iy, :], q, axis=0)))
    plan = plan_for(reg, sol["cfg"], sol["family"], dem_base, dem_y)
    r = ops_sim(scenario, key_cfg, sol["family"], year, n_sims, tuple(sorted({k: float(v) for k, v in overrides.items()}.items())))
    sheets = {}
    sheets["Portada"] = pd.DataFrame([
        ("Proyecto", "APP · Sistema logístico de abastecimiento de Galápagos"), ("Documento", "Resultados del modelo · documento de trabajo, uso interno"),
        ("Escenario", (meta or {}).get("escenario", "")), ("Versión del modelo", (meta or {}).get("version", "")),
        ("Generado", datetime.now().strftime("%d/%m/%Y %H:%M")), ("Solución", sol["name"]),
        ("Escenario de demanda", SCENARIO_LABEL.get(scenario, scenario)), ("Año de dimensionamiento y simulación", year),
        ("Percentil de diseño", f"P{q}"), ("Simulaciones de demanda (B1 / B3)", f"1.000 / {n_sims}"),
        ("Flota", "definida en B3" if fleet_ok else "valores del registro (no se ha definido en B3 para esta solución)"),
        ("Celdas vacías", "dato pendiente o no aplicable (nunca cero)" if internal else "no aplicable")], columns=["Campo", "Valor"])
    if warnings and internal:
        sheets["Avisos"] = pd.DataFrame([{"Tipo": t, "Aviso": x} for t, x in warnings])
    sheets["Solución"] = pd.DataFrame([{"Decisión": DECISION_LABEL.get(d, d), "Opción": o, "Descripción": tb.option(d, o)["label"]}
                                       for d, o in sol["cfg"].items()])
    rows = []
    for k_, y_ in enumerate(years):
        tot = s["total"][:, k_]
        row = {"Año": y_, "Total P10 (t)": np.percentile(tot, 10), "Total P50 (t)": np.percentile(tot, 50),
               "Total P90 (t)": np.percentile(tot, 90)}
        row.update({f"{ISLAND_LABEL.get(i, i)} P{q} (t)": np.percentile(s["island"][:, k_, j], q) for j, i in enumerate(isl)})
        rows.append(row)
    sheets["B1 Demanda"] = pd.DataFrame(rows)
    sheets["B2 Cadena"] = pd.DataFrame([{"Isla": ISLAND_LABEL.get(k.split("|")[0], k), "Variante": k.split("|")[1] if "|" in k else "",
                                         "Enlaces": " > ".join(p_)} for k, p_ in plan.routes.items()])
    sheets["B2 Enlaces"] = pd.DataFrame([{"Enlace": l["link"], "Desde": node_name(l["from"]), "Hasta": node_name(l["to"]),
                                          "Modo": MODE_LABEL.get(l["mode"], l["mode"]), "t/año base": l["t_year_base"],
                                          f"t/año diseño {year} P{q}": l["t_year_design"]} for l in plan.legs])
    sheets["B2 Buques"] = pd.DataFrame(plan.vessels)
    sheets["B2 Estado"] = pd.DataFrame([{"Tipo": "estado", "Detalle": STATUS_LABEL.get(plan.status, plan.status)}]
                                       + [{"Tipo": "no viable", "Detalle": v} for v in plan.violations]
                                       + [{"Tipo": "estudio", "Detalle": v} for v in plan.studies]
                                       + [{"Tipo": "inversión sin uso", "Detalle": v} for v in plan.redundant])
    if fleet_ok and flota.get("designs"):
        des = pd.DataFrame(flota["designs"]).rename(index=DESIGN_COLS)
        des.index.name = "Indicador"
        sheets["B3 Flota"] = des.reset_index()
    if not r["calibration"].empty:
        cal = r["calibration"].groupby("line").mean(numeric_only=True).reset_index()
        cal["line"] = cal["line"].map(LINE_NAME).fillna(cal["line"])
        sheets["B3 Líneas"] = cal.rename(columns={"line": "Línea", "departures": "Zarpes al año", "headway": "Intervalo (d)",
                                                  "rotation": "Ciclo del buque con espera (d)", "wait_origin": "Espera en Guayaquil (d)",
                                                  "t_per_call": "t por escala", "cv_t_per_call": "CV t por escala",
                                                  "backlog_t": "Carga en tierra por zarpe (t)", "queue_days": "Cola en escala (d)"}).drop(columns=["sim"], errors="ignore")
        sheets["B3 Islas"] = pd.DataFrame([{
            "Isla": ISLAND_LABEL.get(i, i), "Días medios hasta el patio": np.nanmean(r["e2e"][:, j]),
            "Días medios P90": np.nanpercentile(r["e2e"][:, j], 90) if np.isfinite(r["e2e"][:, j]).any() else np.nan,
            "Días máximos": np.nanmean(r["e2e_max"][:, j]) if r["e2e_max"] is not None else np.nan,
            "Escalas al mes": np.nanmean(r["freq"][:, j]), "Ocupación del fondeo o muelle": np.nanmean(r["occ"][:, j])}
            for j, i in enumerate(r["islands"])])
        sheets["B3 Sistema"] = pd.DataFrame([("Carga dentro del plazo", np.nanmean(r["comp"]), f"plazo {fmt(r['contour'])} d"),
                                             ("Intervalos por encima de la autonomía", np.nanmean(r["pgap"]), f"perecederos {fmt(r['autonomy'])} d")],
                                            columns=["Indicador", "Valor", "Referencia"])
        sheets["B3 Traza (1 simulación)"] = r["trace"]
    # B4: inversión inicial y coste de operación del año por partida (media de las simulaciones, USD constantes)
    cf = cost_run(scenario, key_cfg, sol["family"], year, 50, tuple(sorted({k: float(v) for k, v in overrides.items()}.items())))
    if not cf.stub and len(cf.lines):
        Lc = cf.lines
        tr = {"continente": "Guayaquil", "maritimo": "Transporte marítimo", "islas": "Galápagos", "general": "Toda la cadena"}
        init = ((Lc["kind"] == "capex") & (Lc["replacement"] == "")).to_numpy()
        tramo = Lc["tramo"].where(Lc["item"] != "CX072", "islas").map(tr)        # el recargo insular cuenta en Galápagos
        from gls.config.sources import cost_structure
        grupo = Lc["item"].map(cost_structure.capex_summary_map()).fillna("Costes indirectos y contingencias")
        cap = pd.DataFrame({"Tramo": tramo, "Emplazamiento": Lc["site"], "Grupo": grupo, "Categoría": Lc["categoria"], "Partida": Lc["label"],
                            "Cantidad": Lc["quantity"], "Unidad": Lc["unit"], "Actor": Lc["actor"],
                            f"Inversión ({usd_real()})": cf.values.sum(axis=1).mean(axis=0),
                            **({"Estado": Lc["status"], "Falta": Lc["pending"]} if internal else {})})[init]
        sheets["B4 Inversión"] = cap
        if year in cf.years:
            ox = (Lc["kind"] == "opex").to_numpy()
            sheets[f"B4 Operación {year}"] = pd.DataFrame({
                "Tramo": Lc["tramo"].map(tr), "Bloque": Lc["grupo"], "Partida": Lc["partida"], "Línea": Lc["label"], "Actor": Lc["actor"],
                "Naturaleza": Lc["naturaleza"], f"Coste del año ({usd_real()})": cf.values[:, cf.years.index(year), :].mean(axis=0),
                **({"Estado": Lc["status"], "Falta": Lc["pending"]} if internal else {})})[ox]
            if not internal:         # de cara al cliente, sin líneas sin cifra (p. ej. el canon, que fija B5)
                sheets[f"B4 Operación {year}"] = sheets[f"B4 Operación {year}"].dropna(subset=[f"Coste del año ({usd_real()})"])
        # senda anual en USD constantes y corrientes con el IPC del registro (Javi 16/12/2026)
        sheets["B4 Senda anual (IPC)"] = cost_path(cf, reg)
    if internal:                     # notas, checks, estado de los datos y datos pendientes: solo uso interno de ALG
        sheets["B3 Notas"] = pd.DataFrame({"Nota": r["notes"]})
        sheets["Checks"] = checks(scenario)
    regp = reg.params
    groups = load_groups()
    sheets["Inputs"] = pd.DataFrame([{"Id": p.id, "Nombre": p.name, "Tipo": (classify(p.id, groups) or {}).get("tipo", ""),
                                      "Valor": p.base, "Unidad": p.unit, "Bajo": p.low, "Alto": p.high,
                                      **({"Estado": p.status} if internal else {}), "Fuente": p.source if internal else client_source(p.source), "Editable por": p.editable_by,
                                      "Cambiado en el dashboard": "sí" if p.id in overrides else ""} for p in regp])
    if internal:
        sheets["Datos pendientes"] = pd.read_csv(tb.path / "data_requests.csv")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = min(60, max(10, *(len(str(c.value)) if c.value is not None else 0 for c in col[:200])))
                ws.column_dimensions[col[0].column_letter].width = width + 2
            for cell in ws[1]:
                cell.font = __import__("openpyxl").styles.Font(bold=True, color="FFFFFF")
                cell.fill = __import__("openpyxl").styles.PatternFill("solid", fgColor=NAVY.lstrip("#"))
    return buf.getvalue()


# ------------------------------------------------------------ B2: cadena logística visual (cifras grandes)
CARD_CSS = f"""<style>
  .gls-cards {{display:grid; gap:14px; margin:6px 0 14px 0;}}
  .gls-card {{--c:{NAVY}; background:#FFFFFF; border:1px solid #E3DED6; border-radius:16px; padding:14px 18px 10px 18px; min-width:0;
              box-shadow: 0 1px 2px rgba(40,30,20,.04), 0 6px 18px rgba(40,30,20,.05);}}
  .gls-card {{overflow:hidden;}}
  .gls-card .t {{font-size:.72rem; text-transform:uppercase; letter-spacing:1px; color:var(--ct, #FFFFFF); font-weight:700;
                background:var(--c); margin:-14px -18px 0 -18px; padding:11px 18px; line-height:1.3;
                min-height:calc(2.6em + 22px); display:flex; align-items:center;}}
  .gls-card .big {{font-size:2.1rem; font-weight:700; color:{BLUE}; margin-top:12px; line-height:1.15; font-variant-numeric:tabular-nums;}}
  .gls-card .big small {{font-size:.95rem; font-weight:600; color:#47555A; display:block; margin:2px 0 6px 0; line-height:1.3;}}
  .gls-card .row {{display:flex; justify-content:space-between; gap:10px; border-top:1px solid #F1EDE6; padding:5px 0; font-size:.86rem;}}
  .gls-card .row span:first-child {{color:#67737A;}}
  .gls-card .row span:last-child {{color:#1D2A2E; font-weight:600; text-align:right;}}
  .gls-card .flow {{font-size:.86rem; color:#1D2A2E; line-height:1.45; padding:6px 0 2px 0;}}
  .gls-seq {{display:flex; gap:4px; margin:4px 0 4px 0;}}
  .gls-seq div {{color:#FFFFFF; font-weight:600; font-size:.84rem; text-align:center; padding:12px 6px; border-radius:10px;}}
  .gls-seqdays {{display:flex; gap:4px; font-size:.74rem; color:#67737A;}}
  .gls-seqdays div {{text-align:center;}}
  @media (max-width: 1000px) {{ .gls-cards {{grid-template-columns: repeat(2, minmax(0, 1fr)) !important;}} }}
  @media (max-width: 640px) {{ .gls-cards {{grid-template-columns: minmax(0, 1fr) !important;}} }}
</style>"""


def _ink_on(color: str) -> str:
    """Texto blanco sobre fondos oscuros y azul petróleo sobre fondos claros (contraste de la franja de la tarjeta)."""
    try:
        r, g, b = (int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return "#FFFFFF"
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return NAVY if lum > 0.55 else "#FFFFFF"


def card(title: str, big: str, unit: str = "", rows: list[tuple[str, str]] = (), color: str = BLUE, flow: str = "") -> str:
    r = "".join(f'<div class="row"><span>{k}</span><span>{v}</span></div>' for k, v in rows)
    return (f'<div class="gls-card" style="--c:{color};--ct:{_ink_on(color)}"><div class="t">{title}</div>'
            f'<div class="big">{big}<small>{unit or flow or "&nbsp;"}</small></div>'
            + (f'<div class="flow">{flow}</div>' if flow and unit else "") + r + "</div>")


def cards(items: list[str], n_cols: int | None = None) -> str:
    n = n_cols or len(items)
    return CARD_CSS + f'<div class="gls-cards" style="grid-template-columns:repeat({n}, minmax(0, 1fr))">' + "".join(items) + "</div>"


def loading_sequence() -> pd.DataFrame:
    return pd.read_csv(PROJECT_ROOT / "data" / "inputs" / "operations" / "secuencia_carga.csv")


def loading_html(cat_share: dict[str, float], days: float | None = None, tons: float | None = None, prod: float | None = None,
                 rule=None) -> str:
    """Secuencia de recepción y carga en Guayaquil: pesada al fondo, media y general, reefer al final.
    Sin `days`: los días de recepción de cada tipo de carga de la regla `rule` (`gls.operations.reception`, parámetros
    `ops.recv.*`), con el zarpe al cierre de la ventana. Con `days` (carga por escala ÷ productividad), las barras se escalan
    a ese tiempo con el peso de cada grupo en la demanda; reefer y zarpe van al final, sin duración propia."""
    seq = loading_sequence()
    if days is None or not days == days:
        if rule is None:
            from gls.operations.reception import load_rule
            rule = load_rule(load_scenario("base").resolved_registry())
        by = {r.group: r for r in seq.itertuples()}
        sh = rule.shares(cat_share)
        W = int(rule.window_days)
        ticks = "".join(f'<div style="flex:1">Día {d}</div>' for d in range(1, W + 1))
        bars = ""
        for d in range(1, W + 1):
            g = next((g for g in rule.groups if g.first_day <= d <= g.last_day), None)
            if g is None:
                r = by["zarpe"]
                bars += f'<div style="flex:1;background:{r.color}" title="Cierre de la recepción">{"Zarpe" if d == W else ""}</div>'
                continue
            r = by[g.name]
            first = d == g.first_day
            lab = f"{r.short}{f' · {sh[g.name]:.0%}'.replace('.', ',') if sh[g.name] else ''}" if first else ""
            bars += f'<div style="flex:1;background:{r.color}" title="{r.description}">{lab}</div>'
        head = ""
    else:
        bars, used = "", 0.0
        for r in seq.itertuples():
            cats = [c for c in str(r.categories).split(";") if c and c != "nan"]
            if cats:
                share = sum(cat_share.get(c, 0.0) for c in cats)
                d = share * days
                used += share
                lab = f"{r.short} · {fmt(d, 1)} d"
                bars += f'<div style="flex:{max(d, 0.01):.3f};background:{r.color}" title="{r.description}">{lab}</div>'
            else:
                bars += f'<div style="flex:{0.09 * days:.3f};background:{r.color}" title="{r.description}">{r.short}</div>'
        full = int(math.floor(days))
        ticks = "".join(f'<div style="flex:1;text-align:left">día {k}</div>' for k in range(0, full))
        ticks += f'<div style="flex:{days - full:.3f}"></div><div style="flex:{0.18 * days:.3f}"></div>'   # resto y reefer + zarpe
        head = (f'<div class="gls-status" style="font-size:.9rem">Carga por escala <b>{fmt(tons)} t</b> ÷ productividad '
                f'<b>{fmt(prod)} t/día</b> = <b>{fmt(days, 1)} días</b> de carga en Guayaquil</div>')
    notes = " ".join(f"<b>{r.stage}:</b> {r.description}." for r in seq.itertuples() if r.stage != "Zarpe")
    tail = ("Días de recepción de cada tipo de carga según la regla de ALG; el porcentaje es su peso en la demanda."
            if not head else "Reparto del tiempo según el peso de cada grupo en la demanda; el reefer se carga al final. "
                             "Fuente: lámina ALG «Recepción y consolidación de carga».")
    return (CARD_CSS + head + f'<div class="gls-seqdays">{ticks}</div><div class="gls-seq">{bars}</div>'
            f'<div class="gls-note" style="margin-top:4px">{notes} {tail}</div>')


def reception_table(rec: pd.DataFrame, label_fn=None, drop_empty: bool = False) -> pd.DataFrame:
    """Tabla de la recepción por tipo de carga en la terminal nueva (B3, `extras["reception"]`): una fila por línea y tipo.
    `drop_empty`: sin los tipos que no llevan toneladas (vista cliente)."""
    if rec is None or rec.empty:
        return pd.DataFrame()
    if drop_empty:
        rec = rec[rec["t_per_call"] > 0]
    name = {"pesada": "Carga pesada", "media": "Carga media y general", "reefer": "Carga refrigerada"}
    rows = []
    for r in rec.itertuples():
        days = f"día {fmt(r.first_day)}" if r.first_day == r.last_day else f"días {fmt(r.first_day)} a {fmt(r.last_day)}"
        rows.append({"Línea": label_fn(r.line) if label_fn else r.line, "Tipo de carga": name.get(r.group, r.label),
                     "Se recibe": f"{days} de {fmt(r.window_days)}", "Espera media en patio (d)": r.wait_days,
                     "t por escala": r.t_per_call, "t en patio en la punta": r.t_at_peak})
    return pd.DataFrame(rows)


def consolidation_table(con: pd.DataFrame, label_fn=None) -> pd.DataFrame:
    """Consolidación en PuertoGal (B3, `extras["consolidation"]`): carga que llega, capacidad y cuadrillas por línea."""
    if con is None or con.empty:
        return pd.DataFrame()
    rows = []
    for r in con.to_dict("records"):
        new = "crews" in r and r["crews"] == r["crews"]
        rows.append({"Línea": label_fn(r["line"]) if label_fn else r["line"], "Carga que llega (t/día)": r["t_per_day"],
                     "Carga por escala (t)": r["t_per_call"],
                     "Ritmo necesario (t/día)": r.get("required_t_per_day", float("nan")) if new else float("nan"),
                     "Cuadrillas": r["crews"] if new else r["crews_today"],
                     "Capacidad (t/día)": r["rate_t_per_day"] if new else r["crews_today"] * r["crew_t_per_day"],
                     "Retraso del zarpe (d)": r.get("delay_days", float("nan")) if new else float("nan")})
    return pd.DataFrame(rows)


def chain_cards(plan, reg, demand_t: dict, demand_base: dict) -> tuple[str, str]:
    """(Guayaquil, islas) de la cadena logística en tarjetas con cifras grandes."""
    tb = tables()
    origin, r3 = plan.origin, getattr(plan, "origin_r3", None)
    g = lambda pid: float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else float("nan")
    has_r3 = any(tb.link(l)["mode"] == "maritimo_ruta3" for p_ in plan.routes.values() for l in p_)
    t_line = {"principal": sum(demand_t.get(i, 0) for i in ("san_cristobal", "santa_cruz")),
              "ruta3": sum(demand_t.get(i, 0) for i in ("isabela", "floreana"))}
    g_cards = []
    for role, o in [("principal", origin)] + ([("ruta3", r3 or origin)] if has_r3 else []):
        opt = tb.origin_option(plan.config, o)
        base = f"{role}.{o}.{opt}"
        porteo = "sin porteo (mismo recinto)" if o == "gye_terminal_nueva" else \
            (f"{fmt(g('ops.road.puertogal_caraguay.km'), 1)} km en camión" if o == "caraguay" else "en camión (distancia por confirmar)")
        g_cards.append(card(f"{LINE_NAME[role]} · sale de {NODE_SHORT.get(o, o)}", fmt(t_line[role]), "t/año",
                            [("Recepción y consolidación", "PuertoGal"), ("Traslado al muelle", porteo),
                             ("Carga del buque", f"{node_name(o)}")],
                            LINE_COLOR[role]))
    keys = [k for k in plan.routes if not k.startswith("retorno") and ("|" not in k or k.endswith("|multiescala"))]
    i_cards = []
    for isl in DESTINATION_ISLANDS:
        key = next((k for k in keys if k.split("|")[0] == isl), None)
        if key is None:
            continue
        path = plan.routes[key]
        ship, arrive, transfer, land, dest = "", "", "Directo al muelle", "—", node_name(tb.link(path[-1])["to"])
        for lid in path:
            f, t, m = tb.ends(lid, origin, r3)
            if m.startswith("maritimo"):
                ship = {"maritimo_principal": "Buque de las rutas 1-2", "maritimo_ruta3": "Buque de la Ruta 3",
                        "maritimo_feeder": "Feeder desde Baltra"}[m]
                arrive = NODE_SHORT.get(t, t)
            elif m == "gabarra":
                transfer = "Gabarra al muelle"
            elif m == "cruce_canal":
                transfer = "Cruce del canal de Itabaca"
            elif m == "terrestre":
                km = g(f"ops.road.{ {'santa_cruz': 'itabaca_puerto_ayora', 'san_cristobal': 'sc_muelle_desconsolidacion'}.get(isl, '') }.km")
                land = f"Camión · {fmt(km, 1)} km" if km == km else "Camión"
        i_cards.append(card(ISLAND_LABEL[isl], fmt(demand_t.get(isl, float("nan"))), "t/año",
                            [("Hoy (2025)", f"{fmt(demand_base.get(isl, float('nan')))} t"),
                             ("Llega a", arrive), ("Transbordo", transfer), ("Al patio", land), ("Destino", dest.replace("Zona de desconsolidación de ", "Desconsolidación "))],
                            ISLAND_COLOR[isl], flow=ship))
    return cards(g_cards, 2), cards(i_cards, 4)


def option_label(option: str, node: str = "") -> str:
    """Texto de la opción de B2 que gobierna un nodo (terminal de origen u operación en una isla)."""
    tb = tables()
    for d in tb.decision_names:
        if option in tb.options(d):
            row = tb.option(d, option)
            if not node or node in (row["stop_node"] or "").split(";") or node == row["origin"] or tb.decisions[tb.decisions["decision"] == d]["role"].iloc[0] in ("origin", "ruta3_origin"):
                return row["label"]
    return option



# ------------------------------------------------------------ ediciones de datos desde el dashboard
EDITS_KEY = "ediciones_datos"
EDIT_FIELDS = ("base", "low", "high", "status", "source", "notes")
_ORIG_BASE_REGISTRY = getattr(Scenario, "_orig_base_registry", None) or Scenario.base_registry
Scenario._orig_base_registry = _ORIG_BASE_REGISTRY


def current_edits() -> dict:
    """Ediciones de la sesión {id: {campo: valor}}. Fuera de una sesión de Streamlit, ninguna."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        if get_script_run_ctx() is None:
            return {}
        return st.session_state.get(EDITS_KEY, {})
    except Exception:          # noqa: BLE001 (sin sesión: sin ediciones)
        return {}


def apply_edits(reg: Registry, edits: dict) -> Registry:
    if not edits:
        return reg
    new = [p.model_copy(update=edits[p.id]) if p.id in edits else p for p in reg.params]
    out = Registry(new, reg.path, reg.columns)
    out.load_issues, out.sources = list(reg.load_issues), list(reg.sources)
    return out


def _base_registry_with_edits(self) -> Registry:
    """Registro base con las ediciones del dashboard: todas las páginas y bloques las usan."""
    return apply_edits(_ORIG_BASE_REGISTRY(self), current_edits())


Scenario.base_registry = _base_registry_with_edits


def raw_registry(scenario: str = "base") -> Registry:
    """Registro tal como está en el código base (sin ediciones)."""
    return _ORIG_BASE_REGISTRY(load_scenario(scenario))


def set_edits(edits: dict) -> None:
    """Guarda las ediciones y borra las cachés para que todo se recalcule con ellas."""
    st.session_state[EDITS_KEY] = {k: v for k, v in edits.items() if v}
    st.cache_data.clear()


def edits_workbook(edits: dict, scenario: str = "base", meta: dict | None = None) -> bytes:
    """Excel con los cambios (para pasarlos al código base) y el registro completo editado."""
    import io
    from datetime import datetime

    from gls.config.registry import load_registry

    raw = raw_registry(scenario)
    csv_ids = {q.id for q in load_registry(raw.path).params}
    rows = []
    for pid, ch in edits.items():
        p = raw.param(pid)
        rows.append({"id": pid, "nombre": p.name, "unidad": p.unit,
                     **{f"{k} (antes)": getattr(p, k) for k in EDIT_FIELDS if k in ch},
                     **{f"{k} (nuevo)": v for k, v in ch.items()},
                     "origen": "input_registry.csv" if pid in csv_ids else "demand_parameters.xlsx"})
    cols = ["id", "nombre", "unidad", "origen"] + sorted({c for r in rows for c in r if "(" in c}, key=lambda c: (EDIT_FIELDS.index(c.split(" ")[0]), c))
    full = apply_edits(raw, edits)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame([("Escenario", (meta or {}).get("escenario", "")), ("Versión del modelo", (meta or {}).get("version", "")),
                      ("Generado", datetime.now().strftime("%d/%m/%Y %H:%M")), ("Cambios", len(rows)),
                      ("Cómo pasarlo al código", "python -m gls.config.sources.registry_edits cargar <este archivo>")],
                     columns=["Campo", "Valor"]).to_excel(xw, sheet_name="Portada", index=False)
        pd.DataFrame(rows, columns=cols).to_excel(xw, sheet_name="Cambios", index=False)
        pd.DataFrame([p.model_dump() for p in full.params]).to_excel(xw, sheet_name="Registro completo", index=False)
    return buf.getvalue()
