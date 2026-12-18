"""3 · Comparar alternativas: pocas cifras comparables, con su estado; el detalle después.

Todas las alternativas con la misma frecuencia en cada línea (selector de la página) y buques nuevos que el modelo
dimensiona para la carga del año (P50) (`gestion.default_fleet`); la operativa actual de hoy, como fila de referencia
(Javi 16/12/2026). Los escenarios guardados usan su flota si la tienen."""
import lib
import gestion
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

advanced = st.session_state.get("modo") == "Avanzado"
TODAY_LABEL = "Referencia · operativa actual hoy (buques y calendario actuales)"
lib.header("Comparar alternativas", "Las mismas cifras para cada alternativa o escenario guardado")
gestion.banner()
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
c = st.columns([2, 1, 1, 2])
what = c[0].radio("Comparar", ["Alternativas predefinidas", "Escenarios guardados"], horizontal=True, key="cmp:what")
year = int(lib.sticky(c[1].selectbox, "Año", "cli:year", options=lib.evaluation_years(), index=3))
freq0 = float(lib.load_scenario("base").resolved_registry().get(gestion.FREQ_ID))
freq = c[2].number_input("Frecuencia (días)", 3.0, 30.0, freq0, 0.5, format="%.1f", key="cmp:freq",
                         disabled=what != "Alternativas predefinidas",
                         help="La misma en todas las alternativas: cada cuántos días sale un buque en cada línea "
                              "(troncal, feeder y Ruta 3). El modelo calcula los buques que hacen falta")
sc_d = c[3].selectbox("Crecimiento turístico (alternativas predefinidas)", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x),
                      key="cmp:sc")

items = []
if what == "Alternativas predefinidas":
    # operativa actual tal como es hoy (buques y calendario del registro), solo como referencia
    a1 = {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": "1", "tests": {}, "sc": sc_d, "name": "1-MP"}
    items.append((TODAY_LABEL, a1, None))
    for a in tb.menu_ids:       # todas con la misma frecuencia (Javi 16/12/2026)
        sol_a = {"preset": a, "cfg": tb.preset(a), "family": tb.preset_family(a), "tests": {gestion.FREQ_ID: freq}, "sc": sc_d, "name": a}
        items.append((tb.preset_label(a), sol_a, "common"))
else:
    for s in gestion.list_scenarios():
        sol = s.get("solucion") or {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": "1", "tests": {}, "sc": s.get("sc", "base"), "name": s["nombre"]}
        f = s.get("flota")
        if f:
            f = dict(f, key=tuple(tuple(x) for x in f["key"]))
        items.append((s["nombre"], sol, f or "auto"))

rows, details, designs, fleets = [], {}, {}, {}


def _rot(des: dict, cfg: dict) -> float:
    """Viaje redondo del troncal (días) según la flota dimensionada; NaN si la flota es la de hoy (sin diseño)."""
    return float(des.get(gestion.line_label("principal", cfg), {}).get("rotation_days", np.nan))
items_cfg = {name: sol["cfg"] for name, sol, _ in items}
with st.spinner("Simulando cada alternativa…"):
    for name, sol, f in items:
        if f == "auto":
            f = gestion.default_fleet(sol, year)[0]
        elif f == "common":
            f = gestion.default_fleet(sol, year, today_for_1=False)[0]
        k = gestion.key_results(sol, f, year)
        details[name] = k
        fleets[name] = (sol, f)
        designs[name] = (f or {}).get("designs", {}) if isinstance(f, dict) else {}
        cov = k["coverage"]
        complete = not k["lines_missing"] and k["plan"].status != "inviable"
        pct = lambda x: f"{x:.0%}".replace(".", ",") if complete and x == x else "—"     # solo con cobertura completa
        rows.append({"Alternativa": name, "Estado": lib.STATUS_LABEL[k["plan"].status],
                     "Cobertura de la simulación": "completa" if complete else
                     (f"parcial: {cov:.0%} de la carga simulada".replace(".", ",") if cov == cov and cov > 0 else "sin simular" + (" (faltan datos de diseño)" if advanced else "")),
                     f"Carga {year} (t)": k["demand_p50"], "Buques": sum(k["fleet"].values()) if complete and k["fleet"] else np.nan,
                     "Buques por línea": " + ".join(lib.fmt(v) for v in k["fleet"].values()) if complete and k["fleet"] else "—",
                     "Rotación troncal (d)": _rot(designs[name], sol["cfg"]) if complete else np.nan,
                     "Días hasta el patio": k["e2e_mean"] if complete else np.nan,
                     **{f"Días · {lib.ISLAND_LABEL[i]}": (k["e2e_by_island"].get(i, np.nan) if complete else np.nan)
                        for i in ("santa_cruz", "san_cristobal", "isabela", "floreana")}, "Carga en plazo": pct(k["comp"]),
                     "Intervalos > autonomía": pct(k["pgap"]),
                     "Inversión (M USD reales)": k["costs"]["capex"] / 1e6, f"Operación {year} (M USD reales)": k["costs"]["opex"] / 1e6,
                     "Operación por t (USD reales/t)": k["costs"].get("opex_per_t", np.nan),
                     "Costes con dato": f'{k["costs"]["n_ok"]} de {k["costs"]["n"]} líneas', "TIR / DSCR": "pendiente (B5)",
                     "Emisiones": "pendiente (B6)"})
df = pd.DataFrame(rows)
if not advanced:      # de cara al cliente: sin datos que faltan ni bloques en preparación (Javi 14/12/2026)
    df = df.drop(columns=[f"Carga {year} (t)", "Estado", "Cobertura de la simulación", "Costes con dato", "TIR / DSCR", "Emisiones"])
# mejor valor de cada cifra en verde y peor en rojo (Javi 14/12/2026): menos días, menos buques, menos coste;
# más carga en plazo
BEST = {"Buques": "min", "Días hasta el patio": "min", **{f"Días · {lib.ISLAND_LABEL[i]}": "min" for i in lib.ISLAND_LABEL}, "Carga en plazo": "max", "Intervalos > autonomía": "min",
        "Inversión (M USD reales)": "min", f"Operación {year} (M USD reales)": "min", "Operación por t (USD reales/t)": "min"}
if not advanced:
    cmp_reg = lib.load_scenario(sc_d).resolved_registry()
    st.markdown(f'<div class="gls-note">Carga {year} (escenario central): <b>{lib.cargo_units(rows[0][f"Carga {year} (t)"], cmp_reg)}</b>, '
                "la misma en todas las alternativas.</div>", unsafe_allow_html=True)
lib.grid(lib.table(df, {f"Carga {year} (t)": 0, "Buques": 0, "Rotación troncal (d)": 1, "Días hasta el patio": 1,
                        **{f"Días · {lib.ISLAND_LABEL[i]}": 1 for i in lib.ISLAND_LABEL}, "Inversión (M USD reales)": 0, f"Operación {year} (M USD reales)": 1,
                        "Operación por t (USD reales/t)": 0}),
         extremes=BEST, reference_rows=tuple(i for i, r in enumerate(rows) if r["Alternativa"] == TODAY_LABEL))
if advanced:
    st.markdown('<div class="gls-note"><b>No es un ranking.</b> Para decidir faltan los resultados financieros (B5: valor actual, tarifa, TIR) y '
                "emisiones (B6). Flota: todas las alternativas, incluida la 1, con la misma frecuencia en cada línea (troncal, feeder y "
                "Ruta 3) y buques nuevos dimensionados por el modelo para la carga P50 del año (criterio «escalas», buque a medida "
                "si no hay candidato en el catálogo); la fila de referencia, con los buques y el calendario de hoy (registro); "
                "los escenarios guardados, con su flota. "
                "Las cifras de una alternativa con cobertura parcial quedan en blanco para no compararlas con las completas. "
                f"Importes en {lib.usd_real()} (sin IPC). Inversión = CapEx inicial con contingencias y recargo insular, sin reposiciones; operación = OpEx del año en la lente de "
                "sistema (sin transferencias), con el tramo marítimo como coste del armador más su margen; dragado excluido hasta la "
                "batimetría del Bloque 2. Detalle por partida en «B4 · Costes». En verde, el mejor valor de cada columna; en rojo, el peor.</div>", unsafe_allow_html=True)
else:
    st.markdown(f'<div class="gls-note">Valores medios del año con la demanda central. Inversión y coste de operación en {lib.usd_real()} (sin IPC). Todas las alternativas salen con la misma '
                "frecuencia y la flota que el modelo dimensiona para la carga de ese año; la fila de referencia muestra la operativa "
                "actual con los buques y el calendario de hoy. Buques por línea: troncal + feeder (o Ruta 3); en cada línea, buques = "
                "viaje redondo ÷ frecuencia, redondeado hacia arriba. Inversión: obras y equipos de la alternativa con contingencias; operación: coste anual "
                "de toda la cadena (Guayaquil, transporte marítimo y Galápagos). En verde, el mejor valor de cada columna; en rojo, el peor. "
                "La evaluación financiera y ambiental se presentará en la siguiente fase.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- inversión y coste de operación por tramo (Javi 16/12/2026)

OPEX_ORDER = ("Guayaquil", "Transporte marítimo", "Galápagos", "Margen")
CAPEX_ORDER = ("Infraestructura", "Equipos", "Costes indirectos")
PLACE_COLOR = {"Guayaquil": lib.BLUE, "Transporte marítimo": lib.LIGHT, "Galápagos": lib.TEAL, "Contingencias": "#B8AE9C", "Margen": "#B8AE9C",
               "Infraestructura de muelle": lib.BLUE, "Infraestructura de tierra": lib.LIGHT, "Equipos de muelle": lib.TEAL,
               "Equipos de tierra": "#A9C29B", "Costes indirectos y contingencias": "#B8AE9C"}
names = list(details)
for key, title, unit in (("capex_by", "Inversión por tipo: infraestructura y equipos, de muelle y de tierra", "M USD"),
                         ("opex_by", f"Coste de operación {year} por tramo", "M USD/año")):
    with st.container():
        lib.label(title)
        fig = go.Figure()
        parts = list(dict.fromkeys(p for n in names for p in details[n]["costs"].get(key, {})))
        for part in parts:
            vals = [details[n]["costs"].get(key, {}).get(part, np.nan) / 1e6 for n in names]
            fig.add_bar(y=names, x=vals, name=part, orientation="h", marker_color=PLACE_COLOR.get(part, lib.GREY),
                        hovertemplate="%{y}<br>" + part + ": %{x:,.1f} " + unit + "<extra></extra>")
        lib.style_fig(fig, height=110 + 34 * len(names))
        fig.update_layout(barmode="stack", margin=dict(t=40, b=36, l=8, r=24),
                          legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom", traceorder="normal"))
        fig.update_yaxes(autorange="reversed", automargin=True, tickformat="")
        fig.update_xaxes(title_text=unit, tickformat=",.0f")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

# ---------------------------------------------------------------- desglose end to end por partida (Javi 16/12/2026)
lib.label("Desglose de costes end to end por partida")
kind_lab = st.radio("Ver", [f"Coste de operación {year} (miles {lib.usd_real()}/año)", f"Inversión inicial (miles {lib.usd_real()})"], horizontal=True,
                    key="cmp:e2e_kind")
kind = "opex" if kind_lab.startswith("Coste") else "capex"
CHAIN_SHORT = {"1": "Actual", "2": "Hub Baltra", "3": "Baltra + PuertoGal", "4": "PuertoGal + muelles"}
VESSEL_SHORT = {"multipropósito": "MP", "RoRo": "RoRo", "LoLo": "LoLo"}


def short_name(n: str) -> str:
    """Cabecera corta para la tabla por partida: «3 · Baltra + PuertoGal · MP» (los escenarios guardados, con su nombre)."""
    p = [x.strip() for x in n.split("·")]
    if what == "Alternativas predefinidas" and len(p) >= 3 and p[0] in CHAIN_SHORT:
        return f"{p[0]} · {CHAIN_SHORT[p[0]]} · {VESSEL_SHORT.get(p[-1], p[-1])}"
    return n


default_cols = [n for n in names if "multipropósito" in n][:4] or names[:4]
cols_e2e = st.multiselect("Alternativas en la tabla (hasta 4 para leerla bien)", names, default=default_cols, key="cmp:e2e_cols")
frames = []
for n in cols_e2e:
    b = details[n]["costs"].get("by_line")
    if b is not None and len(b):
        frames.append(b[b["kind"] == kind].set_index(["Tramo", "Partida"])["valor"].rename(short_name(n)))
if frames:
    names_e = [f.name for f in frames]
    tab = pd.concat(frames, axis=1)
    if not advanced:      # partida que no existe en una alternativa = sin coste
        tab = tab.fillna(0.0)
    order = list(OPEX_ORDER if kind == "opex" else CAPEX_ORDER)
    tab = tab.reset_index()
    tab["_o"] = tab["Tramo"].map({t: i for i, t in enumerate(order)}).fillna(len(order))
    vals = tab[names_e].to_numpy(dtype=float)
    keep = (np.nan_to_num(np.abs(vals)) > 0.5).any(axis=1) | (advanced & np.isnan(vals).any(axis=1))
    tab = tab[keep].sort_values(["_o", "Tramo"], kind="stable")
    out = []
    for t, g in tab.groupby("Tramo", sort=False):
        sub = g[names_e].sum(min_count=1)
        out.append({"Tramo": t, "Partida": f"Total {t}", **(sub / 1e3).to_dict()})
        out += [{"Tramo": "", "Partida": r["Partida"], **{n: r[n] / 1e3 for n in names_e}} for _, r in g.iterrows()]
    tot = tab[names_e].sum(min_count=1) / 1e3
    out.append({"Tramo": "", "Partida": "TOTAL END TO END", **tot.to_dict()})
    e2e = pd.DataFrame(out)
    lib.grid(lib.table(e2e, {n: 0 for n in names_e}), first_bold=False)
    st.markdown('<div class="gls-note">Todas las partidas de coste de cada alternativa, de la terminal de Guayaquil a los centros de '
                "desconsolidación de las islas, con los mismos costes unitarios en todas. "
                + ("Coste de operación del año: personal, mantenimiento, combustible, seguros y servicios de cada tramo, el coste "
                   "de capital de los buques (anualidad de su valor) y el margen de beneficio sobre los servicios propios del operador. "
                   if kind == "opex" else "Inversión inicial agrupada en infraestructura y equipos, de muelle (atraques, rampas, "
                   "dragado, defensas, grúas) y de tierra (explanadas, edificios, bioseguridad, equipos de patio y camiones), con el "
                   "recargo insular y las contingencias aparte, sin reposiciones. ")
                + "Se muestran solo las partidas con coste en alguna alternativa.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- toda la concesión, año a año (Javi 17/12/2026)
lib.label("Toda la concesión, año a año")
st.markdown('<div class="gls-note">Cada año de la concesión se simula con su demanda, con la misma flota (dimensionada '
            'para la carga del año de diseño) y la misma infraestructura: así se ve cuándo una solución se queda corta y '
            'cuánto cuesta operar cada año. Costes en USD reales de 2026.</div>', unsafe_allow_html=True)
hz_names = st.multiselect("Alternativas", names, default=[n for n in names if "multipropósito" in n or n == TODAY_LABEL][:5],
                          key="cmp:hz_cols")
if st.toggle("Simular toda la concesión (tarda unos segundos por alternativa)", key="cmp:hz_on") and hz_names:
    hz = {}
    for n in hz_names:
        sol_n, f_n = fleets[n]
        key_cfg = tuple(sorted(sol_n["cfg"].items()))
        ok_f = isinstance(f_n, dict) and tuple(tuple(x) for x in f_n.get("key", ())) == key_cfg
        ov = {**sol_n.get("tests", {}), **(f_n["overrides"] if ok_f else {})}
        hz[n] = lib.horizon_run(sol_n.get("sc", "base"), key_cfg, str(sol_n["family"]), 30,
                                tuple(sorted({k_: float(v_) for k_, v_ in ov.items()}.items())))
    HZ_COLORS = [lib.NAVY, lib.TEAL, lib.AMBER, lib.RED, lib.LIGHT, lib.GREY, lib.GREEN, lib.BLUE]
    c1, c2 = st.columns(2)
    for col, field, title, unit, scale in ((c1, "e2e_days", "Días hasta el patio", "días", 1.0),
                                           (c2, "opex_usd", "Coste de operación", "M USD/año (reales de 2026)", 1e-6)):
        with col:
            lib.label(title)
            fig = go.Figure()
            for j, (n, h) in enumerate(hz.items()):
                d_ = h["df"]
                fig.add_scatter(x=d_["year"], y=d_[field] * scale, name=n, mode="lines",
                                line=dict(color=HZ_COLORS[j % len(HZ_COLORS)], width=2),
                                hovertemplate="%{x}: %{y:,.1f} " + unit + "<extra>" + n + "</extra>")
            lib.style_fig(fig, height=340)
            fig.update_layout(showlegend=False, margin=dict(t=16, b=36, l=8, r=16))
            fig.update_yaxes(title_text=unit, rangemode="tozero")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    tot = []
    for n, h in hz.items():
        d_ = h["df"]
        t_sum = d_["demand_t"].sum()
        capex = h["capex0"] + d_["capex_usd"].sum()
        tot.append({"Alternativa": n, "Carga en la concesión (Mt)": t_sum / 1e6,
                    "Días hasta el patio (media)": d_["e2e_days"].mean(), "Días hasta el patio (último año)": d_["e2e_days"].iloc[-1],
                    "Carga en plazo (media)": f'{d_["compliance"].mean():.0%}'.replace(".", ","),
                    "Operación acumulada (M USD)": d_["opex_usd"].sum() / 1e6, "Inversión e reposiciones (M USD)": capex / 1e6,
                    "Total (M USD)": (d_["opex_usd"].sum() + capex) / 1e6,
                    "Coste total por t (USD/t)": (d_["opex_usd"].sum() + capex) / t_sum if t_sum else np.nan})
    tdf = pd.DataFrame(tot).rename(columns={"Inversión e reposiciones (M USD)": "Inversión y reposiciones (M USD)"})
    lib.grid(lib.table(tdf, {"Carga en la concesión (Mt)": 2, "Días hasta el patio (media)": 1, "Días hasta el patio (último año)": 1,
                             "Operación acumulada (M USD)": 0, "Inversión y reposiciones (M USD)": 0, "Total (M USD)": 0,
                             "Coste total por t (USD/t)": 0}),
             extremes={"Total (M USD)": "min", "Coste total por t (USD/t)": "min", "Días hasta el patio (media)": "min"})
    st.markdown('<div class="gls-note">Coste total por t = (operación de todos los años + inversión y reposiciones) ÷ carga '
                'de toda la concesión, sin descontar: la comparación con valor actual llega con el módulo financiero.</div>',
                unsafe_allow_html=True)

lib.label("Detalle por isla")
pick = st.selectbox("Alternativa", list(details), key="cmp:pick")
k = details[pick]
st.markdown(lib.cards([lib.card(lib.ISLAND_LABEL[i], lib.fmt(v, 1), "días hasta el patio", [], lib.ISLAND_COLOR[i])
                       for i, v in k["e2e_by_island"].items()], 4), unsafe_allow_html=True)
def _fl(role, n):
    lab = gestion.line_label(role, items_cfg[pick])
    d = designs.get(pick, {}).get(lab, {})
    rot = d.get("rotation_days", float("nan"))
    hw, un = d.get("headway_days", float("nan")), d.get("unload_days", float("nan"))
    extra = (f" (sale cada {lib.fmt(hw, 1)} d; viaje redondo de {lib.fmt(rot, 1)} d, de ellos {lib.fmt(un, 1)} d de descarga)"
             if rot == rot and hw == hw else "")
    return f"{lab}: {lib.fmt(n)} buque(s){extra}"


fl_txt = " · ".join(_fl(r_, v_) for r_, v_ in k["fleet"].items())
if fl_txt:
    st.markdown(f'<div class="gls-note">Flota: {fl_txt}.</div>', unsafe_allow_html=True)
lib.label("Cómo leer esta alternativa")
gestion.show_diagnostics(gestion.diagnostics(k))
