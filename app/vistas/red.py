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

st.session_state.setdefault("reset_n", 0)
lib.step(1, "Alternativa de partida y demanda de diseño", "Elige una alternativa predefinida; cualquier cambio en los pasos 2 a 4 crea una combinación propia.")
c = st.columns([3, 2, 2, 1, 1], vertical_alignment="bottom")
preset = lib.sticky(c[0].selectbox, "Alternativa de partida", "b2:preset", options=tb.preset_ids,
                    format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = lib.sticky(c[1].selectbox, "Escenario de demanda", "b2:sc", options=lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
s = lib.demand_summary(sc, 500, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                               "dem.vis.noise_sd": 0.079}.items())))
year = lib.sticky(c[2].slider, "Año de dimensionamiento", "b2:year", min_value=s["years"][0], max_value=s["years"][-1], value=2045)
q = lib.sticky(c[3].selectbox, "Percentil", "b2:q", options=[50, 75, 90], index=2, format_func=lambda v: f"P{v}")
if c[4].button("Restablecer", help="Vuelve a las decisiones de la alternativa de partida", width="stretch"):
    st.session_state["reset_n"] += 1

cfg0 = tb.preset(preset)
cfg = dict(cfg0)
tests = {}
base_reg = load_scenario(sc).resolved_registry()


def pick(col, d, label=None, show_label=True):
    opts = tb.options(d)
    cfg[d] = lib.sticky(col.selectbox, label or lib.DECISION_LABEL.get(d, d), f"{preset}:{d}:{st.session_state['reset_n']}",
                        options=opts, index=opts.index(cfg0[d]), format_func=lambda o, d=d: tb.option(d, o)["label"],
                        label_visibility="visible" if show_label else "collapsed")


lib.step(2, "Continente · Guayaquil")
c = st.columns(3)
pick(c[0], "guayaquil")

lib.step(3, "Transporte marítimo")
c = st.columns(3)
pick(c[0], "buque_principal")
pick(c[1], "itinerario", "Itinerario de las rutas 1 y 2")
pick(c[2], "ruta3", "Ruta 3 (Isabela y Floreana)")
if tb.option("ruta3", cfg["ruta3"])["option"] == "actual_paletizada":
    pick(c[2], "origen_ruta3", "Muelle de salida de la Ruta 3 en Guayaquil")
    if cfg["guayaquil"] == "G1" and cfg["origen_ruta3"] == "mismo_terminal":
        c[2].markdown('<div class="gls-note">La terminal RoRo de PuertoGal no atiende la carga paletizada: '
                      "elija Caraguay o StoreOcean.</div>", unsafe_allow_html=True)
else:
    cfg["origen_ruta3"] = "mismo_terminal"
    c[2].markdown('<div class="gls-note">Sin buque propio de la Ruta 3: sale con el buque principal o desde el hub.</div>',
                  unsafe_allow_html=True)
if cfg["itinerario"] == "mixto":
    f0 = float(base_reg.get("net.itinerary.multistop_share"))
    pct = lib.sticky(c[1].slider, "% de escalas que hacen las dos islas en el mismo viaje", f"mix:{st.session_state['reset_n']}",
                     min_value=0, max_value=100, value=int(round(f0 * 100)), step=5,
                     help="El resto va a una sola isla. Itinerario SPTMF nov–dic 2026: 100 %.")
    tests["net.itinerary.multistop_share"] = pct / 100
else:
    c[1].markdown('<div class="gls-note">' + ("Todas las escalas hacen las dos islas (100 %)." if cfg["itinerario"] == "multiescala"
                  else "Cada escala va a una sola isla (0 % multiescala).") + "</div>", unsafe_allow_html=True)

lib.step(4, "Galápagos · operación y obras por isla", "Arriba, cómo se descarga en cada isla; abajo, la obra que lo hace posible.")
ISL = ["san_cristobal", "santa_cruz", "isabela", "floreana"]
GRID = [1, 3, 3, 1.6, 1.6]
hdr = st.columns(GRID)
for col, i in zip(hdr[1:], ISL):
    col.markdown(f'<div style="font-weight:700;color:{lib.NAVY};border-bottom:2px solid {lib.ISLAND_COLOR[i]};padding-bottom:3px">'
                 f'{lib.ISLAND_LABEL[i]}</div>', unsafe_allow_html=True)
r3 = tb.option("ruta3", cfg["ruta3"])["label"]
row = st.columns(GRID)
row[0].markdown('<div class="gls-label" style="margin-top:10px">Operación</div>', unsafe_allow_html=True)
pick(row[1], "op_sc", show_label=False)
pick(row[2], "op_sz", show_label=False)
for col in row[3:]:
    col.markdown(f'<div class="gls-note" style="padding-top:8px">{r3} (paso 3)</div>', unsafe_allow_html=True)
row = st.columns(GRID)
row[0].markdown('<div class="gls-label" style="margin-top:10px">Obras</div>', unsafe_allow_html=True)
pick(row[1], "infra_sc", show_label=False)
pick(row[2], "infra_sz", show_label=False)
for col in row[3:]:
    col.markdown('<div class="gls-note" style="padding-top:8px">Sin obras previstas</div>', unsafe_allow_html=True)
row = st.columns([1, 4, 4])
row[0].markdown('<div class="gls-label" style="margin-top:10px">Archipiélago</div>', unsafe_allow_html=True)
pick(row[1], "hub", "Hub logístico")
pick(row[2], "flota_transbordo", "Flota de transbordo (gabarras)")

changed = [d for d in cfg if cfg[d] != cfg0[d]]
if changed:
    st.markdown('<div class="gls-note">Combinación propia: cambia ' + ", ".join(lib.DECISION_LABEL.get(d, d).lower() for d in changed)
                + f" respecto a {preset}.</div>", unsafe_allow_html=True)

with st.expander("Supuestos de prueba · no se guardan; sin marcar = dato pendiente"):
    cols = st.columns(3)

    def opt_num(col, label, pid, lo, hi, step, fmt="%.2f"):
        if col.checkbox(label, key=f"chk:{pid}"):
            tests[pid] = col.number_input(pid, lo, hi, (lo + hi) / 2, step, format=fmt, key=f"num:{pid}",
                                          label_visibility="collapsed")

    opt_num(cols[0], "Disponibilidad anual del buque", "net.vessel.convencional.availability", 0.5, 1.0, 0.01)
    opt_num(cols[1], "Horas de trabajo offshore al día", "ops.offshore.work_hours_per_day", 6.0, 24.0, 1.0, "%.0f")

st.subheader("Resultado")
reg = lib.registry_with(base_reg, tests)
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_design = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
family = alts.loc[preset, "family"]
plan = lib.plan_for(reg, cfg, family, dem_base, dem_design)

col = lib.STATUS_COLOR[plan.status]
name = f"Combinación propia (basada en {preset})" if changed else f"Alternativa {preset} · {alts.loc[preset, 'label']}"
verdict = {"viable": "Viable", "condicionado_inversion": "Viable con inversión", "requiere_estudio": "Viable a falta de estudios",
           "inviable": "No viable"}[plan.status]
st.markdown(f'<div class="gls-status">{name} &nbsp;·&nbsp; <span class="tag" style="color:{col}">{verdict}</span></div>',
            unsafe_allow_html=True)
if plan.status != "inviable":        # la solución definida la leen B3 y el visor del sistema
    st.session_state["solucion"] = {"preset": preset, "cfg": dict(cfg), "family": family, "tests": dict(tests), "changed": changed,
                                    "sc": sc, "name": name}
    st.markdown('<div class="gls-note">Esta es ahora la <b>solución definida</b>: B3 (flota y operación) y el visor del sistema '
                "trabajan con ella.</div>", unsafe_allow_html=True)
if plan.status == "inviable":
    lib.label("Por qué no funciona y cómo arreglarlo")
    lib.bullet_list(lib.humanize(plan), lib.RED)
if plan.studies:
    lib.label("Se simula como si las obras fueran viables · a validar en fases siguientes")
    lib.bullet_list([f"<b>{r}</b> — {v}" if v else r for r, v in lib.studies(plan)])
if plan.redundant:
    lib.label("Inversiones que esta combinación no usa")
    lib.bullet_list([f"{lib.DECISION_LABEL.get(x.split('=')[0], x)}: {tb.option(*x.split('='))['label']}" for x in plan.redundant], lib.AMBER)

tab_cad, tab_ops, tab_sat, tab_isla, tab_esq = st.tabs(["Cadena logística", "Operativa simulada", "Mapa", "Detalle por isla", "Esquema y rutas"])

with tab_cad:
    if plan.status == "inviable":
        st.markdown('<div class="gls-note">Corrige las incompatibilidades para ver la cadena.</div>', unsafe_allow_html=True)
    else:
        st.markdown(lib.chain_html(plan, reg, dem_design), unsafe_allow_html=True)
        st.markdown(f'<div class="gls-note">Demanda de diseño {year} P{q}. Con itinerario mixto se muestra el viaje multiescala; '
                    'el detalle de tiempos y buques está en «Operativa simulada» y en B3.</div>', unsafe_allow_html=True)

with tab_ops:
    if plan.status == "inviable":
        st.markdown('<div class="gls-note">Una combinación no viable no se simula.</div>', unsafe_allow_html=True)
    else:
        st.markdown("Un año de operación simulado (SimPy, 200 simulaciones de demanda) **como si todas las obras fueran viables**, "
                    "sin restricciones de clima, medio ambiente ni autorizaciones.")
        extra = {}
        key_cfg = tuple(sorted(cfg.items()))
        o = lib.ops_for_config(sc, key_cfg, family, year, 200, tuple(sorted(tests.items())))
        need = {k: v for k, v in o["pending"].items()}
        if need:
            with st.expander(f"Datos de diseño que faltan para simular ({len(need)}) · rellénalos", expanded=o["calibration"].empty):
                cols = st.columns(3)
                for k_, (pid, why) in enumerate(sorted(need.items())):
                    v_ = cols[k_ % 3].number_input(why, min_value=0.0, value=None, step=10.0, key=f"ops:{pid}", help=pid)
                    if v_:
                        extra[pid] = v_
            if extra:
                o = lib.ops_for_config(sc, key_cfg, family, year, 200, tuple(sorted({**tests, **extra}.items())))
        if o["calibration"].empty:
            simpy_note = [n_ for n_ in o["notes"] if "SimPy" in n_]
            st.markdown('<div class="gls-note">' + (simpy_note[0] if simpy_note else "Faltan datos de diseño para simular esta combinación (arriba).")
                        + "</div>", unsafe_allow_html=True)
        else:
            cal = o["calibration"].groupby("line").mean(numeric_only=True)
            fleets = {l["role"]: l["fleet"] for l in o["lines"]}
            rows = [{"Línea": {"principal": "Rutas 1-2", "ruta3": "Ruta 3"}.get(ln, ln), "Buques": fleets.get(ln, float("nan")),
                     "Zarpes al año": x["departures"], "Intervalo (d)": x["headway"], "Rotación (d)": x["rotation"],
                     "Espera en origen (d)": x["wait_origin"], "Carga por escala (t)": x["t_per_call"]} for ln, x in cal.iterrows()]
            lib.grid(lib.table(pd.DataFrame(rows), {"Buques": 0, "Zarpes al año": 0, "Intervalo (d)": 1, "Rotación (d)": 1,
                                                    "Espera en origen (d)": 1, "Carga por escala (t)": 0}))
            isl_ = o["islands"]
            rows = [{"Isla": lib.ISLAND_LABEL[i], "Extremo a extremo medio (d)": np.nanmedian(o["e2e"][:, j]),
                     "Plazo máximo (d)": np.nanmedian(o["e2e_max"][:, j]), "Escalas al mes": np.nanmean(o["freq"][:, j])}
                    for j, i in enumerate(isl_)]
            lib.grid(lib.table(pd.DataFrame(rows), {"Extremo a extremo medio (d)": 1, "Plazo máximo (d)": 1, "Escalas al mes": 2}))
            st.markdown(f'<div class="gls-note">Año simulado {year}. Carga dentro del plazo: {np.nanmean(o["comp"]):.0%}; '
                        f'intervalos por encima de la autonomía: {np.nanmean(o["pgap"]):.0%}. Islas en «—»: servidas por una línea aún no simulada '
                        '(feeders del hub).</div>'.replace(".0%", "%"), unsafe_allow_html=True)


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
                    'del KML de ALG (aproximados); patios de destino aproximados.</div>', unsafe_allow_html=True)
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
