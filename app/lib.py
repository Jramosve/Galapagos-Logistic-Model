"""Funciones de datos del dashboard. Solo lectura del modelo `gls`: aquí no hay parámetros.

Las coordenadas de los nodos son esquemáticas (presentación del mapa), no datos del modelo.
"""
from __future__ import annotations

import base64
import math
from pathlib import Path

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

# Paleta ALG (láminas del proyecto): azules, blanco y acentos suaves.
NAVY, BLUE, LIGHT, PALE, TEAL = "#0A2F5C", "#0070C0", "#5B9BD5", "#EAF3FB", "#00A99D"
GREY, RED, GREEN, AMBER = "#8A9BB0", "#D9534F", "#2E9E6B", "#F0A04B"
ASSETS = Path(__file__).resolve().parent / "assets"
FONT = '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
ISLAND_LABEL = {"santa_cruz": "Santa Cruz", "san_cristobal": "San Cristóbal", "isabela": "Isabela", "floreana": "Floreana"}
SCENARIO_LABEL = {"base": "Turistas orgánico (base)", "turistas_bajo": "Turistas bajo", "turistas_limitado": "Turistas limitado",
                  "sensibilidad_regresion_pib": "Sensibilidad: regresión con el PIB",
                  "sensibilidad_regresion_sin_2023": "Sensibilidad: regresión sin 2023"}
DECISION_LABEL = {"guayaquil": "Terminal en Guayaquil", "buque_principal": "Buque principal", "itinerario": "Itinerario rutas 1/2",
                  "op_sc": "Operación en San Cristóbal", "op_sz": "Operación en Santa Cruz", "infra_sc": "Obras en San Cristóbal",
                  "infra_sz": "Obras en Santa Cruz", "hub": "Hub", "ruta3": "Ruta 3 (Isabela y Floreana)",
                  "flota_transbordo": "Flota de transbordo"}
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
    "storeocean": (10.0, 2.7), "baltra_canal": (3.0, 5.4),
}
NODE_SHORT = {
    "puertogal": "PuertoGal", "caraguay": "Caraguay", "gye_terminal_nueva": "Terminal nueva GYE",
    "sc_fondeo": "Fondeo S. Cristóbal", "sc_muelle": "Muelle P. Baquerizo", "sc_desconsolidacion": "Desconsolidación SC",
    "itabaca_fondeo": "Fondeo Itabaca", "itabaca_muelle": "Muelle Itabaca", "puerto_ayora": "Puerto Ayora",
    "baltra_hub": "Hub Baltra", "isabela_fondeo": "Fondeo Isabela", "puerto_villamil": "Pto. Villamil",
    "floreana_fondeo": "Fondeo Floreana", "puerto_velasco_ibarra": "Pto. Velasco Ibarra",
    "storeocean": "StoreOcean", "baltra_canal": "Muelle canal Baltra (M6)",
}


NODE_TEXTPOS = {"sc_fondeo": "bottom right", "sc_muelle": "bottom left", "sc_desconsolidacion": "top center",
                "itabaca_fondeo": "top right", "itabaca_muelle": "top left", "puerto_ayora": "bottom center",
                "isabela_fondeo": "bottom right", "puerto_villamil": "top center", "floreana_fondeo": "bottom right",
                "puerto_velasco_ibarra": "bottom left", "baltra_hub": "top center", "puertogal": "top center",
                "caraguay": "middle right", "gye_terminal_nueva": "bottom center", "baltra_canal": "top left"}


PILL = {  # estados con color (texto + fondo suave)
    "PASS": (GREEN, "#E7F4EE"), "WARN": (AMBER, "#FDF1E4"), "FAIL": (RED, "#FBE9E8"), "SKIP": ("#6B7B8F", "#EEF2F6"),
    "Operativo": (GREEN, "#E7F4EE"), "Pendiente": ("#6B7B8F", "#EEF2F6"),
    "verificado": (GREEN, "#E7F4EE"), "estimado": (BLUE, "#E6F0FA"), "supuesto": (AMBER, "#FDF1E4"),
    "pendiente": ("#6B7B8F", "#EEF2F6"), "alta": (RED, "#FBE9E8"), "media": (AMBER, "#FDF1E4"), "baja": ("#6B7B8F", "#EEF2F6"),
    "fase posterior": ("#6B7B8F", "#EEF2F6"), "sí": (GREEN, "#E7F4EE"), "no": ("#6B7B8F", "#EEF2F6"),
}
_NUM = __import__("re").compile(r"^[+\-−]?[\d.]+(,\d+)?\s?%?$|^—$")
TABLE_CSS = f"""
<style>
  .gls-tw {{border:1px solid #DCE3EB; border-radius:6px; overflow:auto; margin: 4px 0 14px 0;}}
  table.gls-t {{border-collapse:collapse; width:100%; font-family:{FONT}; font-size:.84rem; color:#26364A;}}
  table.gls-t thead th {{position:sticky; top:0; background:{NAVY}; color:#FFFFFF; font-weight:600; font-size:.76rem;
                        letter-spacing:.3px; text-align:left; padding:7px 10px; white-space:nowrap; z-index:1;}}
  table.gls-t thead th.num {{text-align:right;}}
  table.gls-t td {{padding:6px 10px; border-top:1px solid #EEF2F6; vertical-align:top;}}
  table.gls-t tbody tr:nth-child(even) td {{background:#F7FAFD;}}
  table.gls-t tbody tr:hover td {{background:#EAF3FB;}}
  table.gls-t td.num {{text-align:right; font-variant-numeric: tabular-nums; white-space:nowrap;}}
  table.gls-t td.first {{color:{NAVY}; font-weight:600; white-space:nowrap;}}
  table.gls-t td.na {{color:#A7B3C2;}}
  .gls-pill {{display:inline-block; padding:1px 8px; border-radius:10px; font-size:.74rem; font-weight:600; white-space:nowrap;}}
</style>
"""


def grid(data, height: int | None = None, first_bold: bool = True, **_ignored) -> None:
    """Tabla HTML con el estilo del documento (cabecera azul marino, filas alternas, cifras alineadas, estados con color).
    Acepta un DataFrame o un Styler; los argumentos de st.dataframe se ignoran."""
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
    for r in rows:
        tds = []
        for j, v in enumerate(r):
            cls = []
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
              "gabarra": ("#9CC3E6", "dot", 2), "terrestre": (GREY, "solid", 1), "cruce_canal": (TEAL, "dashdot", 2)}
MODE_LABEL = {"maritimo_principal": "Buque principal (rutas 1/2)", "maritimo_feeder": "Feeder desde Baltra",
              "maritimo_ruta3": "Ruta 3 (Isabela y Floreana)", "gabarra": "Gabarra / barcaza", "terrestre": "Camión",
              "cruce_canal": "Cruce del canal de Itabaca"}
KIND_COLOR = {"fondeo": "#FFD166", "puerto_isla": "#FFFFFF", "puerto_origen": "#FFFFFF", "centro_consolidacion": "#9CC3E6",
              "almacen": "#9CC3E6", "centro_distribucion": "#9CC3E6", "hub": TEAL}
KIND_LABEL = {"fondeo": "Fondeadero", "puerto_isla": "Muelle", "puerto_origen": "Puerto de origen",
              "centro_consolidacion": "Patio de consolidación", "almacen": "Patio / desconsolidación",
              "centro_distribucion": "Patio de destino", "hub": "Hub logístico"}


def scenarios() -> list[str]:
    return sorted(p.stem for p in (PROJECT_ROOT / "data" / "scenarios").glob("*.yaml"))


def fmt(v, d=0) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------------ B1
CHUNK = 1000            # simulaciones por tanda (el cubo mensual de 1.000 simulaciones ocupa ~115 MB)
ISLAND_COLOR = {"santa_cruz": "#2F6DB5", "san_cristobal": "#D9822B", "isabela": "#23977F", "floreana": "#8E6BBF"}  # validada (CVD)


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
FONT = '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
CSS = f"""
<style>
  html, body, [class*="css"], .stMarkdown, .stDataFrame {{font-family: {FONT};}}
  .block-container {{padding-top: 2.6rem; padding-bottom: 3rem; max-width: 1320px;}}
  h1 {{font-size: 1.65rem !important; font-weight: 600 !important; color: {NAVY}; letter-spacing: -.2px; margin-bottom: .1rem;}}
  h2, h3 {{font-size: 1.05rem !important; font-weight: 600 !important; color: {NAVY}; text-transform: uppercase;
          letter-spacing: .8px; border-bottom: 1px solid #DCE3EB; padding-bottom: 6px; margin-top: 1.6rem !important;}}
  p, li {{color: #26364A; font-size: .94rem;}}
  [data-testid="stSidebar"] {{background: #FFFFFF; border-right: 1px solid #E3E8EE;}}
  [data-testid="stSidebar"] label p {{font-size: .82rem; color: #4A5A6E;}}
  [data-testid="stMetric"] {{padding: 4px 0 6px 0; border-top: 2px solid {NAVY};}}
  [data-testid="stMetricLabel"] p {{font-size: .74rem !important; text-transform: uppercase; letter-spacing: .7px; color: #6B7B8F;}}
  [data-testid="stMetricValue"] {{color: {NAVY}; font-weight: 600; font-size: 1.55rem;}}
  [data-testid="stMetricDelta"] {{font-size: .8rem; background: none !important; color: #6B7B8F !important; padding-left: 0;}}
  .stTabs [data-baseweb="tab-list"] {{gap: 28px; border-bottom: 1px solid #DCE3EB;}}
  .stTabs [data-baseweb="tab"] {{font-size: .9rem; color: #4A5A6E; padding: 6px 0;}}
  .stTabs [aria-selected="true"] {{color: {NAVY}; font-weight: 600;}}
  .gls-header {{display:flex; align-items:center; justify-content:space-between; padding: 0 0 14px 0;
               border-bottom: 1px solid {NAVY}; margin-bottom: 22px;}}
  .gls-logos {{display:flex; align-items:center;}}
  .gls-logos img {{height: 34px; margin-right: 22px; padding-right: 22px; border-right: 1px solid #DCE3EB;}}
  .gls-logos img:last-child {{border-right: none; margin-right: 0; padding-right: 0;}}
  .gls-logos img.wide {{height: 24px;}}
  .gls-logos img.tall {{height: 48px;}}
  .gls-sub {{color:#6B7B8F; font-size:.76rem; text-align:right; line-height:1.45; letter-spacing:.3px;}}
  .gls-sub b {{color:{NAVY}; font-weight:600;}}
  .gls-label {{font-size:.72rem; text-transform:uppercase; letter-spacing:.8px; color:#6B7B8F; margin: 14px 0 4px 0;}}
  .gls-status {{font-size:.92rem; color:#26364A; padding: 8px 0 10px 0; border-bottom: 1px solid #E3E8EE; margin-bottom: 8px;}}
  .gls-status .tag {{font-weight:600;}}
  .gls-list {{margin: 4px 0 10px 0; padding-left: 18px; font-size:.88rem;}}
  .gls-list li {{margin-bottom: 3px;}}
  .gls-note {{font-size:.8rem; color:#6B7B8F;}}
</style>
"""


def _logo(name: str, alt: str, cls: str = "") -> str:
    for ext, mime in ((".svg", "image/svg+xml"), (".png", "image/png")):
        f = ASSETS / "logos" / f"{name}{ext}"
        if f.exists():
            return f'<img class="{cls}" src="data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}" alt="{alt}">'
    return ""


def header(title: str, subtitle: str = "") -> None:
    """Cabecera común: logos (app/assets/logos) y título de la página."""
    st.markdown(CSS, unsafe_allow_html=True)
    logos = _logo("alg", "ALG") + _logo("caf", "CAF", "tall") + _logo("galapagos", "Galápagos", "wide")
    st.markdown(f'<div class="gls-header"><div class="gls-logos">{logos}</div>'
                f'<div class="gls-sub"><b>APP · Sistema logístico de abastecimiento de Galápagos</b><br>'
                f'Modelo de alternativas · documento de trabajo · uso interno</div></div>', unsafe_allow_html=True)
    st.title(title)
    if subtitle:
        st.markdown(f'<div class="gls-note">{subtitle}</div>', unsafe_allow_html=True)


def label(text: str) -> None:
    st.markdown(f'<div class="gls-label">{text}</div>', unsafe_allow_html=True)


def bullet_list(items: list[str], color: str | None = None) -> None:
    if items:
        style = f' style="color:{color}"' if color else ""
        st.markdown('<ul class="gls-list">' + "".join(f"<li{style}>{x}</li>" for x in items) + "</ul>", unsafe_allow_html=True)


def style_fig(fig, height: int = 380):
    """Estilo de gráfico sobrio: fondo blanco, rejilla fina, tipografía del documento."""
    fig.update_layout(height=height, template="none", paper_bgcolor="white", plot_bgcolor="white",
                      font=dict(family=FONT, size=12, color="#4A5A6E"), margin=dict(t=36, b=36, l=64, r=96),
                      legend=dict(orientation="h", y=1.08, x=0, yanchor="bottom", font=dict(size=11), bgcolor="rgba(0,0,0,0)"),
                      separators=",.", hoverlabel=dict(bgcolor="white", bordercolor="#C9D3DE", font=dict(family=FONT, size=12, color=NAVY)))
    fig.update_xaxes(showgrid=False, showline=True, linecolor="#C9D3DE", linewidth=1, ticks="outside", ticklen=4,
                     tickcolor="#C9D3DE", tickfont=dict(size=11))
    fig.update_yaxes(gridcolor="#EEF2F6", gridwidth=1, showline=False, zeroline=False, tickformat=",.0f",
                     tickfont=dict(size=11), title_font=dict(size=11, color="#6B7B8F"))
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


def satellite_map(plan, view_id: str, height: int = 560):
    """Mapa satelital con los flujos de la configuración (ancho de línea ∝ t/año de diseño)."""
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
    for leg in plan.legs:
        a, b, m = leg["from"], leg["to"], leg["mode"]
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
                      legend=dict(bgcolor="rgba(255,255,255,0.9)", bordercolor="#DCE3EB", borderwidth=1, x=0.01, y=0.99,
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
    plan = network.run(reg, alternative, 0, base, des.design_demand_t_year, config=sc.network_config(alternative, tables()), tables=tables())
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


def plan_and_lines(reg, alternative: str, demand_base: dict, demand_design: dict):
    from gls import network
    from gls.operations.patterns import build_lines

    plan = network.run(reg, alternative, 0, demand_base, demand_design, tables=tables())
    lines, notes = build_lines(reg, tables(), plan, demand_design)
    return plan, lines, notes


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
    st.markdown(f'<div style="display:flex;align-items:baseline;gap:14px;margin:26px 0 8px 0;border-bottom:1px solid #DCE3EB;'
                f'padding-bottom:6px"><div style="font-size:2.4rem;font-weight:700;color:{BLUE};line-height:1">{n}</div>'
                f'<div><div style="font-size:1.02rem;font-weight:600;color:{NAVY};text-transform:uppercase;letter-spacing:.8px">{title}</div>'
                + (f'<div class="gls-note">{note}</div>' if note else "") + "</div></div>", unsafe_allow_html=True)


CAP_TEXT = {"atraque_directo": "un muelle de atraque directo", "rampa_roro": "una rampa RoRo", "grua_lolo": "grúas de muelle",
            "almacen": "almacén", "paletizado": "zona de paletizado", "atraque": "atraque"}
VESSEL_TEXT = {"convencional": "El buque de carga general", "lolo": "El portacontenedores sin grúas", "roro": "El buque RoRo",
               "multiproposito": "El buque multipropósito", "feeder": "El feeder", "ruta3": "El buque de la Ruta 3"}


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
            "maritimo_feeder": ("Feeder desde Baltra", TEAL), "gabarra": ("Transbordo a gabarra", "#5B9BD5"),
            "cruce_canal": ("Cruce del canal", TEAL), "terrestre": ("Camión", GREY)}


def _box(title: str, sub: str, color: str) -> str:
    return (f'<div style="border:1px solid #DCE3EB;border-top:4px solid {color};border-radius:6px;padding:7px 10px;'
            f'min-width:120px;max-width:190px;flex:1;background:#FFFFFF"><div style="font-weight:600;font-size:.82rem;color:{NAVY}">{title}</div>'
            f'<div style="font-size:.74rem;color:#4A5A6E;line-height:1.3">{sub}</div></div>')


ARROW = '<div style="color:#8A9BB0;font-size:1.1rem;padding:0 4px;align-self:center">→</div>'


def chain_html(plan, reg, demand_t: dict) -> str:
    """Diagrama de la cadena por isla: origen → transporte marítimo → llegada a la isla → patio."""
    tb = tables()
    gov = {}
    for d in tb.decision_names:
        row = tb.option(d, plan.config[d])
        for n in (row["stop_node"].split(";") if row["stop_node"] else []):
            gov[n] = row["label"]
    vt = plan.config.get("buque_principal", "")
    vlabel = tb.vessel(vt)["label"] if vt in set(tb.vessel_types["type"]) else vt
    origin = plan.origin
    if origin == "caraguay":
        o_boxes = [_box("Recepción y consolidación", "PuertoGal (8–9 días)", "#9CC3E6"),
                   _box("Porteo", "PuertoGal → Caraguay", GREY), _box("Carga del buque", "Caraguay (grúas del buque)", NAVY)]
    else:
        o_boxes = [_box("Recepción, consolidación y carga", node_name(origin), "#9CC3E6")]
    lanes = []
    keys = [k for k in plan.routes if not k.startswith("retorno")]
    prefer = [k for k in keys if "|" not in k or k.endswith("|multiescala")]
    for key in prefer:
        isl = key.split("|")[0]
        path = plan.routes[key]
        boxes, k = [], 0
        while k < len(path):
            lk = tb.link(path[k])
            mode = lk["mode"]
            if mode.startswith("maritimo"):
                stops = []
                while k < len(path) and tb.link(path[k])["mode"] == mode:
                    stops.append(tb.link(path[k])["to"])
                    k += 1
                title, colr = MODE_BOX[mode]
                sub = (vlabel if mode == "maritimo_principal" else "") + (" · " if mode == "maritimo_principal" else "")
                sub += " → ".join(node_name(s).replace("Fondeo de ", "fondeo ").replace("Fondeo del ", "") for s in stops)
                boxes.append(_box(title, sub, colr))
                last = stops[-1]
                if tb.node(last)["kind"] != "fondeo":
                    boxes.append(_box("Descarga en muelle", gov.get(last, node_name(last)), BLUE))
                continue
            title, colr = MODE_BOX.get(mode, (mode, GREY))
            sub = node_name(lk["to"])
            if mode == "gabarra":
                sub = f"{node_name(lk['from'])} → {node_name(lk['to'])}"
            boxes.append(_box(title, sub, colr))
            k += 1
        dest = tb.link(path[-1])["to"]
        boxes.append(_box("Patio de destino", node_name(dest), GREEN))
        t = demand_t.get(isl, float("nan"))
        label = (f'<div style="min-width:118px;align-self:center"><div style="font-weight:700;color:{NAVY}">{ISLAND_LABEL.get(isl, isl)}</div>'
                 f'<div class="gls-note">{fmt(t)} t/año</div></div>')
        lanes.append('<div style="display:flex;gap:2px;flex-wrap:nowrap;margin:8px 0;overflow-x:auto">' + label
                     + ARROW.join(boxes) + "</div>")
    cap = lambda t: f'<div class="gls-label" style="margin:14px 0 2px 0">{t}</div>'
    common = ('<div style="display:flex;gap:2px;margin:6px 0 4px 0"><div style="min-width:118px;align-self:center;font-weight:700;'
              f'color:{NAVY}">Guayaquil</div>' + ARROW.join(o_boxes) +
              f'<div style="align-self:center;color:#8A9BB0;font-size:.8rem;padding-left:10px">↓ a todas las islas</div></div>')
    return cap("1 · En el continente (común a todas las islas)") + common + cap("2 · Transporte marítimo, llegada a cada isla y distribución") + "".join(lanes)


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
