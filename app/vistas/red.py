import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib
from gls.config.scenario import load_scenario

lib.header("B2 · Alternativas logísticas y red",
           "Cada alternativa es una combinación de decisiones independientes; el motor comprueba su compatibilidad y dimensiona la red.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")

st.subheader("Definición de la alternativa")
st.session_state.setdefault("reset_n", 0)
c = st.columns([3, 2, 2, 1, 1], vertical_alignment="bottom")
preset = c[0].selectbox("Alternativa de partida", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = c[1].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
s = lib.demand_summary(sc, 500, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                               "dem.vis.noise_sd": 0.079}.items())))
year = c[2].slider("Año de dimensionamiento", s["years"][0], s["years"][-1], 2045)
q = c[3].selectbox("Percentil", [50, 75, 90], index=2, format_func=lambda v: f"P{v}")
if c[4].button("Restablecer", help="Vuelve a las decisiones de la alternativa de partida", width="stretch"):
    st.session_state["reset_n"] += 1

cfg0 = tb.preset(preset)
cfg = {}
AREAS = [("continente", "Decisiones en el continente · Guayaquil"), ("maritimo", "Decisiones marítimas"),
         ("galapagos", "Decisiones en Galápagos")]
area_of = dict(zip(tb.decisions["decision"], tb.decisions["area"]))
for area, title in AREAS:
    names = [d for d in tb.decision_names if area_of.get(d) == area]
    if not names:
        continue
    st.subheader(title)
    for i in range(0, len(names), 3):
        cols = st.columns(3)
        for col, d in zip(cols, names[i:i + 3]):
            opts = tb.options(d)
            cfg[d] = col.selectbox(lib.DECISION_LABEL.get(d, d), opts, index=opts.index(cfg0[d]),
                                   key=f"{preset}:{d}:{st.session_state['reset_n']}",
                                   format_func=lambda o, d=d: tb.option(d, o)["label"])
for d in tb.decision_names:                       # decisiones sin área: valor de la alternativa de partida
    cfg.setdefault(d, cfg0[d])
if cfg != cfg0:
    st.markdown('<div class="gls-note">Combinación propia: difiere de la alternativa de partida en '
                + ", ".join(lib.DECISION_LABEL.get(d, d).lower() for d in cfg if cfg[d] != cfg0[d]) + ".</div>",
                unsafe_allow_html=True)

tests = {}
with st.expander("Supuestos de prueba · no se guardan; sin marcar = dato pendiente"):
    cols = st.columns(3)

    def opt_num(col, label, pid, lo, hi, step, fmt="%.2f"):
        if col.checkbox(label, key=f"chk:{pid}"):
            tests[pid] = col.number_input(pid, lo, hi, (lo + hi) / 2, step, format=fmt, key=f"num:{pid}",
                                          label_visibility="collapsed")

    opt_num(cols[0], "Fracción de viajes a las dos islas (f)", "net.itinerary.multistop_share", 0.0, 1.0, 0.05)
    opt_num(cols[1], "Disponibilidad anual del buque", "net.vessel.convencional.availability", 0.5, 1.0, 0.01)
    opt_num(cols[2], "Horas de trabajo offshore al día", "ops.offshore.work_hours_per_day", 6.0, 24.0, 1.0, "%.0f")

st.subheader("Resultado")
base_reg = load_scenario(sc).resolved_registry()
reg = lib.registry_with(base_reg, tests)
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_design = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
plan = lib.plan_for(reg, cfg, alts.loc[preset, "family"] if cfg == cfg0 else preset[:1], dem_base, dem_design)

col = lib.STATUS_COLOR[plan.status]
name = "Combinación propia" if cfg != cfg0 else f"Alternativa {preset} · {alts.loc[preset, 'label']}"
conds = ", ".join(lib.STATUS_LABEL.get(c, c).lower() for c in plan.conditions)
st.markdown(f'<div class="gls-status">{name} &nbsp;·&nbsp; familia {plan.family} &nbsp;·&nbsp; '
            f'<span class="tag" style="color:{col}">{lib.STATUS_LABEL[plan.status]}</span>'
            f'&nbsp;&nbsp;<span class="gls-note">({conds})</span></div>', unsafe_allow_html=True)
if plan.violations:
    lib.label("Incompatibilidades")
    lib.bullet_list(plan.violations, lib.RED)
if plan.studies:
    lib.label("Estudios que exige")
    lib.bullet_list(plan.studies)
if plan.redundant:
    lib.label("Inversiones sin uso (configuración dominada)")
    lib.bullet_list(plan.redundant, lib.AMBER)

tab_sat, tab_isla, tab_esq = st.tabs(["Mapa", "Detalle por isla", "Esquema y rutas"])

with tab_sat:
    c1, c2 = st.columns([3, 1])
    with c2:
        vista = st.radio("Vista", ["ruta", "archipielago", "guayaquil"], format_func=lambda v: {"ruta": "Guayaquil – Galápagos",
                         "archipielago": "Archipiélago", "guayaquil": "Guayaquil"}[v])
        lib.label(f"Demanda de diseño {year} · P{q}")
        lib.grid(lib.table(pd.DataFrame({"Isla": [lib.ISLAND_LABEL[i] for i in islands], "2025": [dem_base[i] for i in islands],
                                             f"{year}": [dem_design[i] for i in islands]}), {"2025": 0, f"{year}": 0}),
                     hide_index=True, width="stretch")
        st.markdown('<div class="gls-note">Grosor proporcional a las t/año de diseño. Derrotas, muelles y fondeaderos '
                    'del KML de Javi (aproximados); patios de destino aproximados.</div>', unsafe_allow_html=True)
    with c1:
        fig, missing = lib.satellite_map(plan, vista, height=600)
        st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
        if missing:
            st.markdown(f'<div class="gls-note">Sin ubicación todavía (no se dibujan): {", ".join(missing)}.</div>', unsafe_allow_html=True)

with tab_isla:
    views, _ = lib.map_tables()
    det = views[views["nodes"].notna() & (views["nodes"] != "")]
    vid = st.selectbox("Isla o puerto", list(det["id"]), format_func=lambda v: det.set_index("id").loc[v, "label"])
    vnodes = det.set_index("id").loc[vid, "nodes"].split(";")
    c1, c2 = st.columns([3, 2])
    with c1:
        fig, _ = lib.satellite_map(plan, vid, height=560)
        nd = tb.nodes.set_index("id")
        xy = {n: (float(nd.loc[n, "lat"]), float(nd.loc[n, "lon"])) for n in vnodes if nd.loc[n, "lat"] != ""}
        fig.add_trace(go.Scattermap(lat=[xy[n][0] for n in xy], lon=[xy[n][1] for n in xy], mode="markers+text",
                                    marker=dict(size=18, color=[lib.KIND_COLOR.get(nd.loc[n, "kind"], "#FFFFFF") for n in xy], opacity=0.9),
                                    text=[f"{lib.KIND_LABEL.get(nd.loc[n, 'kind'], '')}: {lib.NODE_SHORT.get(n, n)}" for n in xy],
                                    textposition="bottom right", textfont=dict(color="#FFFFFF", size=13), showlegend=False,
                                    hoverinfo="skip"))
        st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
        st.markdown('<div class="gls-note">Fondeadero en amarillo, muelle en blanco, patios en azul claro.</div>', unsafe_allow_html=True)
    with c2:
        active = [n for n in vnodes if n in plan.active_nodes]
        lib.label("Nodos y flujos en esta alternativa")
        lib.grid(lib.table(pd.DataFrame([{"Nodo": nd.loc[n, "name"], "Tipo": lib.KIND_LABEL.get(nd.loc[n, "kind"], nd.loc[n, "kind"]),
                                              "Activo": "sí" if n in active else "no",
                                              f"t/año {year}": plan.node_flows_t.get(n, float("nan"))} for n in vnodes]),
                               {f"t/año {year}": 0}), hide_index=True, width="stretch")
        stops = [v for v in plan.vessels if set(v["stops"]) & set(vnodes)]
        if stops:
            lib.label("Buques que escalan aquí")
            lib.grid(lib.table(pd.DataFrame([{"Rol": v["role"], "Itinerario": v.get("itinerary", ""), "Tipo": v["type"],
                                                  f"Escalas {year}": v["calls_year"], "Intervalo (d)": v["interval_days"]} for v in stops]),
                                   {f"Escalas {year}": 1, "Intervalo (d)": 1}), hide_index=True, width="stretch")
        bg = [b for b in plan.intra_island if b.get("anchorage") in vnodes]
        if bg:
            lib.label("Transbordo a gabarra")
            lib.grid(lib.table(pd.DataFrame([{"Fondeo": lib.NODE_SHORT.get(b["anchorage"], b["anchorage"]), "Itinerario": b.get("itinerary", ""),
                                                  "t/escala": b["t_per_call"], "Viajes/escala": b["trips_per_call"],
                                                  "Gabarras": b["barges_required"]} for b in bg]),
                                   {"t/escala": 0, "Viajes/escala": 1, "Gabarras": 0}), hide_index=True, width="stretch")
        notes = [f"<b>{lib.NODE_SHORT.get(n, n)}</b>: {nd.loc[n, 'notes']}" for n in vnodes if nd.loc[n, "notes"]]
        if notes:
            lib.label("Situación actual")
            lib.bullet_list(notes)
    lib.label("Parámetros del registro (fuente y estado)")
    lib.grid(lib.island_parameters(reg, vid, vnodes), hide_index=True, width="stretch")

with tab_esq:
    c1, c2 = st.columns([3, 2])
    with c1:
        fig = go.Figure()
        nodes = set()
        for leg in plan.legs:
            a, b = leg["from"], leg["to"]
            if a not in lib.NODE_XY or b not in lib.NODE_XY:
                continue
            nodes |= {a, b}
            colr, dash, w = lib.MODE_STYLE[leg["mode"]]
            t = leg["t_year_design"]
            fig.add_trace(go.Scatter(x=[lib.NODE_XY[a][0], lib.NODE_XY[b][0]], y=[lib.NODE_XY[a][1], lib.NODE_XY[b][1]],
                                     mode="lines", line=dict(color=colr, dash=dash, width=w), showlegend=False,
                                     hovertext=f"{leg['link']} · {leg['mode']} · {lib.fmt(t)} t/año", hoverinfo="text"))
        nd = tb.nodes.set_index("id")
        xs = [lib.NODE_XY[n][0] for n in nodes]
        ys = [lib.NODE_XY[n][1] for n in nodes]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers+text", text=[lib.NODE_SHORT.get(n, n) for n in nodes], textposition=[lib.NODE_TEXTPOS.get(n, "top center") for n in nodes],
                                 textfont=dict(size=11), marker=dict(size=10, color=[lib.RED if nd.loc[n, "existing"] == "0" else lib.BLUE for n in nodes]),
                                 showlegend=False, hovertext=[f"{n}: {lib.fmt(plan.node_flows_t.get(n, float('nan')))} t/año" for n in nodes],
                                 hoverinfo="text"))
        for m, (colr, dash, w) in lib.MODE_STYLE.items():
            fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=colr, dash=dash, width=w), name=m.replace("maritimo_", "marítimo ")))
        fig.add_annotation(x=10.0, y=3.9, text="Guayaquil (≈600 mn)", showarrow=False, font=dict(size=10, color=lib.GREY))
        fig.update_layout(height=460, margin=dict(t=10, b=10, l=10, r=10), xaxis=dict(visible=False), yaxis=dict(visible=False, range=[-0.2, 6.3]), xaxis_range=[-0.8, 10.8],
                          legend=dict(orientation="h", y=-0.05), plot_bgcolor="white")
        st.plotly_chart(fig, width="stretch")
        st.markdown('<div class="gls-note">Nodos en rojo: infraestructura nueva. Posiciones esquemáticas.</div>', unsafe_allow_html=True)
    with c2:
        lib.label(f"Demanda de diseño {year} · P{q} y año base 2025")
        lib.grid(lib.table(pd.DataFrame({"Isla": [lib.ISLAND_LABEL[i] for i in islands], "2025 (t)": [dem_base[i] for i in islands],
                                   f"{year} P{q} (t)": [dem_design[i] for i in islands]}), {"2025 (t)": 0, f"{year} P{q} (t)": 0}),
                     hide_index=True, width="stretch")
        lib.label("Rutas por isla")
        lib.grid(pd.DataFrame([{"Isla / tramo": k, "Enlaces": " → ".join(p)} for k, p in plan.routes.items()]),
                     hide_index=True, width="stretch")


st.subheader("Buques, escalas y flota")
rows = []
for v in plan.vessels:
    rows.append({"Rol": v["role"], "Itinerario": v.get("itinerary", ""), "Tipo": v["type"], "Islas": ", ".join(lib.ISLAND_LABEL.get(i, i) for i in v["islands"]),
                 "t/año": v["t_year"], "t/escala": v["payload_t"], "Escalas 2025": v.get("calls_year_base", float("nan")),
                 f"Escalas {year}": v["calls_year"], "Intervalo (d)": v["interval_days"], "Puerto (d)": v["port_days"],
                 "Mar (d)": v["sea_days"], "Rotación (d)": v["rotation_days"], "Buques": v["vessels"]})
fmt2 = {c: (lambda x: lib.fmt(x, 1)) for c in ["Escalas 2025", f"Escalas {year}", "Intervalo (d)", "Puerto (d)", "Mar (d)", "Rotación (d)", "Buques"]}
fmt2 |= {c: (lambda x: lib.fmt(x)) for c in ["t/año", "t/escala"]}
dec = {c: 1 for c in ["Escalas 2025", f"Escalas {year}", "Intervalo (d)", "Puerto (d)", "Mar (d)", "Rotación (d)", "Buques"]} | {"t/año": 0, "t/escala": 0}
lib.grid(lib.table(pd.DataFrame(rows), dec), hide_index=True, width="stretch")

c1, c2 = st.columns(2)
with c1:
    lib.label("Transbordo (gabarras) y cruce del canal")
    br = [{"Fondeo": lib.NODE_SHORT.get(b.get("anchorage", ""), b.get("link")), "t/escala": b.get("t_per_call", float("nan")),
           "Viajes/escala": b.get("trips_per_call", float("nan")), "Horas de gabarra/escala": b.get("barge_hours_per_call", float("nan")),
           "Gabarras hoy": b.get("barges_available", float("nan")), "Horas/día necesarias": b.get("required_hours_per_day", float("nan")),
           "Gabarras necesarias": b.get("barges_required", float("nan"))}
          for b in plan.intra_island]
    if br:
        lib.grid(lib.table(pd.DataFrame(br), {"t/escala": 0, "Viajes/escala": 1, "Horas de gabarra/escala": 1, "Gabarras hoy": 0, "Horas/día necesarias": 1, "Gabarras necesarias": 0}),
                     hide_index=True, width="stretch")
    else:
        st.markdown('<div class="gls-note">Sin transbordo en esta configuración.</div>', unsafe_allow_html=True)
with c2:
    lib.label("Inversiones que exige")
    if plan.infra_needs:
        lib.grid(pd.DataFrame([{"Decisión": i["decision"], "Opción": i["option"], "Nodos": ", ".join(i["nodes"]),
                                    "t/año en el nodo": i["t_year"]} for i in plan.infra_needs]).pipe(lib.table, {"t/año en el nodo": 0}),
                     hide_index=True, width="stretch")
    else:
        st.markdown('<div class="gls-note">Ninguna.</div>', unsafe_allow_html=True)

with st.expander("Flujos por enlace"):
    lib.grid(lib.table(pd.DataFrame(plan.legs), {"t_year_base": 0, "t_year_design": 0}),
                 hide_index=True, width="stretch")
with st.expander(f"Datos pendientes de esta configuración ({len(plan.pending_inputs)})"):
    lib.grid(pd.DataFrame([{"id": k, "para qué": v} for k, v in plan.pending_inputs.items()]), hide_index=True, width="stretch")
if plan.calibration:
    with st.expander("Calibración con 2025"):
        lib.grid(lib.table(pd.DataFrame(plan.calibration), {"observed_calls_2025": 0, "model_calls": 1, "observed_t_2025": 0, "model_t": 0}),
                     hide_index=True, width="stretch")
if plan.notes:
    st.markdown('<div class="gls-note">' + "<br>".join(plan.notes) + "</div>", unsafe_allow_html=True)
