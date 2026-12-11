import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
import pandas as pd
import streamlit as st

import lib
from gls.config.scenario import load_scenario

lib.header("B2 · Alternativas logísticas y red",
           "Cada alternativa es una combinación de decisiones independientes; el motor comprueba su compatibilidad y dimensiona la red.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")

st.session_state.setdefault("reset_n", 0)
lib.divider("Decisiones", "cómo se abastece cada isla: es lo que eliges")
lib.step(1, "Alternativa de partida y demanda de diseño", "Elige una alternativa predefinida; cualquier cambio en los pasos 2 a 4 crea una combinación propia.")
c = st.columns([3, 2, 2, 1, 1.3], vertical_alignment="bottom")
preset = lib.sticky(c[0].selectbox, "Alternativa de partida", "b2:preset", options=tb.menu_ids + [x for x in tb.preset_ids if x not in tb.menu_ids],
                    format_func=lambda x: tb.preset_label(x) if x in tb.menu_ids else f"{x} · {alts.loc[x, 'label']} (técnica)")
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

# ============================================================== resultados
lib.divider("Resultados", "la red que sale de estas decisiones; los tiempos, la flota y la operación se calculan en B3")
reg = lib.registry_with(base_reg, tests)
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_design = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
family = alts.loc[preset, "family"]
plan = lib.plan_for(reg, cfg, family, dem_base, dem_design)

col = lib.STATUS_COLOR[plan.status]
name = f"Combinación propia (basada en {tb.preset_label(preset)})" if changed else tb.preset_label(preset)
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
    import gestion
    gestion.save_box("b2")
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
with lib.section(5, "Cadena logística", expanded=True):
    gye, isl_cards = lib.chain_cards(plan, reg, dem_design, dem_base)
    lib.label(f"En el continente · de la entrega en PuertoGal al zarpe · demanda de diseño {year} P{q}")
    st.markdown(gye, unsafe_allow_html=True)
    lib.label(f"Del barco al patio en cada isla · demanda de diseño {year} P{q}")
    st.markdown(isl_cards, unsafe_allow_html=True)
    st.markdown('<div class="gls-note">Con itinerario mixto se muestra el viaje que hace las dos islas. Los tiempos (carga en Guayaquil, '
                'navegación, descarga), las escalas y la flota dependen de la terminal, del buque y del tipo de descarga elegidos: se calculan '
                'en B3.</div>', unsafe_allow_html=True)

# ============================================================== 6 · mapa
with lib.section(6, "Mapa", expanded=True):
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
        fig, missing = lib.satellite_map(plan, vista, height=600, feeder_stops=lib.feeder_tour(plan, reg))
        st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})
        if missing:
            st.markdown(f'<div class="gls-note">Sin ubicación todavía (no se dibujan): {", ".join(missing)}.</div>', unsafe_allow_html=True)

# ============================================================== 7 · detalle técnico
with lib.section(7, "Detalle técnico"):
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
