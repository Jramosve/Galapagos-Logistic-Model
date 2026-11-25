import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib
from gls.config.scenario import load_scenario
from gls.config.vocab import DESTINATION_ISLANDS

lib.header("B2 · Alternativas logísticas y red",
           "Cada alternativa es una combinación de decisiones independientes; el motor comprueba su compatibilidad y dimensiona la red.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")

st.session_state.setdefault("reset_n", 0)
lib.step(1, "Alternativa de partida y demanda de diseño", "Elige una alternativa predefinida; cualquier cambio en los pasos 2 a 4 crea una combinación propia.")
c = st.columns([3, 2, 2, 1, 1.3], vertical_alignment="bottom")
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


# ============================================================== 2–4 · decisiones
with lib.section(2, "Continente · Guayaquil", expanded=True):
    c = st.columns(3)
    pick(c[0], "guayaquil")

with lib.section(3, "Transporte marítimo", expanded=True):
    c = st.columns(3)
    pick(c[0], "buque_principal")
    pick(c[1], "itinerario", "Itinerario de las rutas 1 y 2")
    pick(c[2], "ruta3", "Ruta 3 (Isabela y Floreana)")
    if cfg["ruta3"] == "actual_paletizada":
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

with lib.section(4, "Galápagos · operación y obras por isla", expanded=True):
    st.markdown('<div class="gls-note">Arriba, cómo se descarga en cada isla; abajo, la obra que lo hace posible.</div>', unsafe_allow_html=True)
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
    with st.expander("Supuestos de prueba · no se guardan; sin marcar = dato pendiente"):
        cols = st.columns(3)

        def opt_num(col, label, pid, lo, hi, step, fmt="%.2f"):
            if col.checkbox(label, key=f"chk:{pid}"):
                tests[pid] = col.number_input(pid, lo, hi, (lo + hi) / 2, step, format=fmt, key=f"num:{pid}",
                                              label_visibility="collapsed")

        opt_num(cols[0], "Disponibilidad anual del buque", "net.vessel.convencional.availability", 0.5, 1.0, 0.01)
        opt_num(cols[1], "Horas de trabajo offshore al día", "ops.offshore.work_hours_per_day", 6.0, 24.0, 1.0, "%.0f")

changed = [d for d in cfg if cfg[d] != cfg0[d]]

# ============================================================== 5 · resultado
lib.step(5, "Resultado")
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
st.markdown(f'<div class="gls-status">{name} &nbsp;·&nbsp; <span class="tag" style="color:{col}">{verdict}</span>'
            + (f'<br><span class="gls-note">Cambia {", ".join(lib.DECISION_LABEL.get(d, d).lower() for d in changed)} respecto a {preset}.</span>'
               if changed else "") + "</div>", unsafe_allow_html=True)
if plan.status != "inviable":        # la solución definida la leen B3 y el visor del sistema
    st.session_state["solucion"] = {"preset": preset, "cfg": dict(cfg), "family": family, "tests": dict(tests), "changed": changed,
                                    "sc": sc, "name": name}
    st.markdown('<div class="gls-note">Esta es ahora la <b>solución definida</b>: B3 (flota y operación) y el visor del sistema '
                "trabajan con ella.</div>", unsafe_allow_html=True)
if plan.status == "inviable":
    lib.label("Por qué no funciona y cómo arreglarlo")
    lib.bullet_list(lib.humanize(plan), lib.RED)
    st.stop()
if plan.studies:
    lib.label("Se simula como si las obras fueran viables · a validar en fases siguientes")
    lib.bullet_list([f"<b>{r}</b> — {v}" if v else r for r, v in lib.studies(plan)])
if plan.redundant:
    lib.label("Inversiones que esta combinación no usa")
    lib.bullet_list([f"{lib.DECISION_LABEL.get(x.split('=')[0], x)}: {tb.option(*x.split('='))['label']}" for x in plan.redundant], lib.AMBER)

# ============================================================== 6 · cadena logística
with lib.section(6, "Cadena logística", expanded=True):
    gye, isl_cards = lib.chain_cards(plan, reg, dem_design, dem_base)
    lib.label(f"En el continente · de la entrega en PuertoGal al zarpe · demanda de diseño {year} P{q}")
    st.markdown(gye, unsafe_allow_html=True)
    lib.label("Cómo se recibe y se estiba la carga antes del zarpe")
    cat = s["cat"][iy] if np.ndim(s["cat"]) == 2 else s["cat"]
    st.markdown(lib.loading_html(dict(zip(s["cats"], np.asarray(cat) / np.nansum(cat)))), unsafe_allow_html=True)
    lib.label(f"Del barco al patio en cada isla · demanda de diseño {year} P{q}")
    st.markdown(isl_cards, unsafe_allow_html=True)
    st.markdown('<div class="gls-note">Con itinerario mixto se muestra el viaje que hace las dos islas. Las escalas, la flota y los días '
                'hasta el patio están en la operativa simulada (7) y en B3.</div>', unsafe_allow_html=True)

# ============================================================== 7 · operativa simulada
with lib.section(7, "Operativa simulada", expanded=True):
    st.markdown(f"Un año ({year}) de operación simulado con SimPy y 200 simulaciones de demanda, **como si todas las obras fueran "
                "viables**, sin restricciones de clima, medio ambiente ni autorizaciones. Flota y calendario del registro (en el "
                "comparador, la flota actual); en B3 se ajustan.")
    extra = {}
    key_cfg = tuple(sorted(cfg.items()))
    o = lib.ops_for_config(sc, key_cfg, family, year, 200, tuple(sorted(tests.items())))
    need = dict(o["pending"])
    if need:
        with st.expander(f"Datos de diseño que faltan para simular ({len(need)})", expanded=o["calibration"].empty):
            cols = st.columns(3)
            for k_, (pid, why) in enumerate(sorted(need.items())):
                v_ = cols[k_ % 3].number_input(lib.pending_label(pid, why), min_value=0.0, value=None, step=10.0, key=f"ops:{pid}", help=pid)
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
        line_cards = [lib.card(lib.LINE_NAME.get(ln, ln), lib.fmt(fleets.get(ln, float("nan"))), "buques",
                               [("Un zarpe cada", f"{lib.fmt(x['headway'], 1)} d"), ("Zarpes al año", lib.fmt(x["departures"])),
                                ("Ciclo del buque", f"{lib.fmt(x['rotation'], 1)} d"), ("Espera en Guayaquil", f"{lib.fmt(x['wait_origin'], 1)} d"),
                                ("Carga por escala", f"{lib.fmt(x['t_per_call'])} t")], lib.LINE_COLOR.get(ln, lib.NAVY))
                      for ln, x in cal.iterrows()]
        contour = reg.get("ops.contour.e2e_max_days")
        autonomy = reg.get("ops.res.autonomy.perishable")
        sys_cards = [lib.card("Carga dentro del plazo", f"{np.nanmean(o['comp']):.0%}".replace(".", ","), "",
                              [("Plazo máximo de servicio", f"{lib.fmt(contour)} d")]),
                     lib.card("Intervalos por encima de la autonomía", f"{np.nanmean(o['pgap']):.0%}".replace(".", ","), "",
                              [("Autonomía de perecederos", f"{lib.fmt(autonomy)} d")], lib.RED)]
        st.markdown(lib.cards(line_cards + sys_cards, 4), unsafe_allow_html=True)
        isl_ = list(o["islands"])
        ic = []
        for i in DESTINATION_ISLANDS:
            j = isl_.index(i)
            ok_ = np.isfinite(o["e2e"][:, j]).any()
            ic.append(lib.card(lib.ISLAND_LABEL[i], lib.fmt(np.nanmedian(o["e2e"][:, j]) if ok_ else float("nan"), 1), "días hasta el patio",
                               [("Plazo máximo", f"{lib.fmt(np.nanmedian(o['e2e_max'][:, j]) if ok_ else float('nan'), 1)} d"),
                                ("Escalas al mes", lib.fmt(np.nanmean(o["freq"][:, j]) if ok_ else float("nan"), 2))], lib.ISLAND_COLOR[i]))
        st.markdown(lib.cards(ic, 4), unsafe_allow_html=True)
        st.markdown('<div class="gls-note">Días hasta el patio: desde que la carga se entrega en PuertoGal hasta que llega al patio de destino '
                    '(mediana de las simulaciones). Plazo máximo: carga entregada el primer día de la recepción y descargada la última. '
                    'Ciclo del buque: de una llegada a Guayaquil a la siguiente, con la espera. «—»: isla servida por una línea aún no '
                    'simulada (feeders del hub).</div>', unsafe_allow_html=True)

# ============================================================== 8 · mapa
with lib.section(8, "Mapa", expanded=True):
    c1, c2 = st.columns([3, 1])
    with c2:
        vista = st.radio("Vista", ["ruta", "archipielago", "guayaquil"], format_func=lambda v: {"ruta": "Guayaquil – Galápagos",
                         "archipielago": "Archipiélago", "guayaquil": "Guayaquil"}[v])
        lib.label(f"Demanda de diseño {year} · P{q}")
        lib.grid(lib.table(pd.DataFrame({"Isla": [lib.ISLAND_LABEL[i] for i in islands], "2025": [dem_base[i] for i in islands],
                                         f"{year}": [dem_design[i] for i in islands]}), {"2025": 0, f"{year}": 0}))
        st.markdown('<div class="gls-note">Grosor proporcional a las t/año de diseño. Derrotas, muelles y fondeaderos '
                    'del KML de ALG (aproximados); patios de destino aproximados.</div>', unsafe_allow_html=True)
    with c1:
        fig, missing = lib.satellite_map(plan, vista, height=600)
        st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
        if missing:
            st.markdown(f'<div class="gls-note">Sin ubicación todavía (no se dibujan): {", ".join(missing)}.</div>', unsafe_allow_html=True)

# ============================================================== 9 · detalle por isla
with lib.section(9, "Detalle por isla"):
    views, _ = lib.map_tables()
    det = views[views["nodes"].notna() & (views["nodes"] != "")]
    vid = st.selectbox("Isla o puerto", list(det["id"]), format_func=lambda v: det.set_index("id").loc[v, "label"])
    vnodes = det.set_index("id").loc[vid, "nodes"].split(";")
    c1, c2 = st.columns([3, 2])
    nd = tb.nodes.set_index("id")
    with c1:
        fig, _ = lib.satellite_map(plan, vid, height=520)
        xy = {n: (float(nd.loc[n, "lat"]), float(nd.loc[n, "lon"])) for n in vnodes if nd.loc[n, "lat"] != ""}
        fig.add_trace(go.Scattermap(lat=[xy[n][0] for n in xy], lon=[xy[n][1] for n in xy], mode="markers+text",
                                    marker=dict(size=18, color=[lib.KIND_COLOR.get(nd.loc[n, "kind"], "#FFFFFF") for n in xy], opacity=0.9),
                                    text=[f"{lib.KIND_LABEL.get(nd.loc[n, 'kind'], '')}: {lib.NODE_SHORT.get(n, n)}" for n in xy],
                                    textposition="bottom right", textfont=dict(color="#FFFFFF", size=13), showlegend=False,
                                    hoverinfo="skip"))
        st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
        st.markdown('<div class="gls-note">Fondeadero en amarillo, muelle en blanco, patios en azul claro.</div>', unsafe_allow_html=True)
    with c2:
        flows = [lib.card(nd.loc[n, "name"], lib.fmt(plan.node_flows_t.get(n, float("nan"))) if n in plan.active_nodes else "no se usa",
                          "t/año" if n in plan.active_nodes else "", [("Tipo", lib.KIND_LABEL.get(nd.loc[n, "kind"], nd.loc[n, "kind"]))])
                 for n in vnodes]
        st.markdown(lib.cards(flows, 1), unsafe_allow_html=True)
        notes = [f"<b>{lib.NODE_SHORT.get(n, n)}</b>: {nd.loc[n, 'notes']}" for n in vnodes if nd.loc[n, "notes"]]
        if notes:
            lib.label("Situación actual")
            lib.bullet_list(notes)
    lib.label("Parámetros del registro (fuente y estado)")
    lib.grid(lib.island_parameters(reg, vid, vnodes))

# ============================================================== 10 · buques, transbordo e inversiones
with lib.section(10, "Buques, transbordo e inversiones"):
    rows = [{"Línea": lib.LINE_NAME.get(v["role"], v["role"]) + (f" ({v['itinerary']})" if v.get("itinerary") else ""),
             "Islas": ", ".join(lib.ISLAND_LABEL.get(i, i) for i in v["islands"]), "t/año": v["t_year"], "t por escala": v["payload_t"],
             "Escalas 2025": v.get("calls_year_base", float("nan")), f"Escalas {year}": v["calls_year"], "Un zarpe cada (d)": v["interval_days"],
             "Días en puerto": v["port_days"], "Días de mar": v["sea_days"], "Rotación (d)": v["rotation_days"], "Buques": v["vessels"]}
            for v in plan.vessels]
    lib.label("Dimensionamiento preliminar de la flota (B2; el definitivo, en B3)")
    lib.grid(lib.table(pd.DataFrame(rows), {"t/año": 0, "t por escala": 0, "Escalas 2025": 1, f"Escalas {year}": 1, "Un zarpe cada (d)": 1,
                                            "Días en puerto": 1, "Días de mar": 1, "Rotación (d)": 1, "Buques": 1}))
    c1, c2 = st.columns(2)
    with c1:
        lib.label("Transbordo (gabarras) y cruce del canal")
        br = [{"Fondeo": lib.NODE_SHORT.get(b.get("anchorage", ""), b.get("link")), "t por escala": b.get("t_per_call", float("nan")),
               "Viajes por escala": b.get("trips_per_call", float("nan")), "Horas de gabarra por escala": b.get("barge_hours_per_call", float("nan")),
               "Gabarras hoy": b.get("barges_available", float("nan")), "Gabarras necesarias": b.get("barges_required", float("nan"))}
              for b in plan.intra_island]
        if br:
            lib.grid(lib.table(pd.DataFrame(br), {"t por escala": 0, "Viajes por escala": 1, "Horas de gabarra por escala": 1,
                                                  "Gabarras hoy": 0, "Gabarras necesarias": 0}))
        else:
            st.markdown('<div class="gls-note">Sin transbordo en esta configuración.</div>', unsafe_allow_html=True)
    with c2:
        lib.label("Inversiones que exige")
        if plan.infra_needs:
            lib.grid(lib.table(pd.DataFrame([{"Qué": tb.option(i["decision"], i["option"])["label"],
                                              "Dónde": ", ".join(lib.NODE_SHORT.get(n, n) for n in i["nodes"]),
                                              "t/año en el nodo": i["t_year"]} for i in plan.infra_needs]), {"t/año en el nodo": 0}))
        else:
            st.markdown('<div class="gls-note">Ninguna.</div>', unsafe_allow_html=True)

# ============================================================== 11 · detalle técnico
with lib.section(11, "Detalle técnico"):
    lib.label("Recorrido de la carga por isla")
    rr = []
    for k, path in plan.routes.items():
        isl = k.split("|")[0]
        variant = k.split("|")[1] if "|" in k else ""
        nodes = [tb.ends(path[0], plan.origin, plan.origin_r3)[0]] + [tb.ends(l, plan.origin, plan.origin_r3)[1] for l in path]
        what = "Retorno del buque (vacíos)" if isl.startswith("retorno") else lib.ISLAND_LABEL.get(isl, isl)
        rr.append({"Carga": what, "Itinerario": {"multiescala": "las dos islas en el mismo viaje", "punto_a_punto": "una isla por viaje"}.get(variant, ""),
                   "Recorrido": " → ".join(lib.NODE_SHORT.get(n, n) for n in nodes)})
    lib.grid(pd.DataFrame(rr))
    lib.label("Flujos por tramo")
    lib.grid(lib.table(pd.DataFrame([{"Desde": lib.node_name(l["from"]), "Hasta": lib.node_name(l["to"]),
                                      "Modo": lib.MODE_LABEL.get(l["mode"], l["mode"]), "t/año 2025": l["t_year_base"],
                                      f"t/año {year} P{q}": l["t_year_design"]} for l in plan.legs]), {"t/año 2025": 0, f"t/año {year} P{q}": 0}))
    if plan.pending_inputs:
        lib.label(f"Datos pendientes de esta configuración ({len(plan.pending_inputs)})")
        lib.grid(pd.DataFrame([{"Dato": lib.pending_label(k, v), "Id del registro": k} for k, v in plan.pending_inputs.items()]))
    if plan.calibration:
        lib.label("Calibración con 2025")
        lib.grid(lib.table(pd.DataFrame(plan.calibration), {"observed_calls_2025": 0, "model_calls": 1, "observed_t_2025": 0, "model_t": 0}))
    if plan.notes:
        st.markdown('<div class="gls-note">' + "<br>".join(plan.notes) + "</div>", unsafe_allow_html=True)
