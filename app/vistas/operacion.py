import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import copy
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib
from gls.config.scenario import load_scenario
from gls.operations import fleet_opt as fo

lib.header("B3 · Operación",
           "Primero se define la flota y el buque; después los valores operativos de cada isla; con eso se simula el año "
           "de operación. Abre cada sección para ver el detalle.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
NAN = float("nan")
LINE_LABEL = {"principal": "Rutas 1-2", "ruta3": "Ruta 3"}

# ============================================================== definición
lib.step(0 + 1, "Alternativa, demanda y línea")
c = st.columns([3, 2, 2, 1, 1])
alt = c[0].selectbox("Alternativa", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = c[1].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
year = c[2].slider("Año", 2025, 2061, 2025, help="Año de demanda con el que se dimensiona la flota y se simula la operación")
q = c[3].selectbox("Percentil", [50, 75, 90], index=0, format_func=lambda v: f"P{v}", help="Percentil de la demanda de ese año")
role = c[4].selectbox("Línea", ["principal", "ruta3"], format_func=lambda x: LINE_LABEL[x])

s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                "dem.vis.noise_sd": 0.079}.items())))
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_y = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
reg0 = load_scenario(sc).resolved_registry()
plan, lines, notes = lib.plan_and_lines(reg0, alt, dem_base, dem_y)
line0 = next((ln for ln in lines if ln.role == role), None)
if line0 is None:
    st.markdown('<div class="gls-note">Esta alternativa no tiene esa línea (o se sirve con feeders desde el hub, aún no simulados).</div>',
                unsafe_allow_html=True)
    st.stop()
base_id = f"{role}.{line0.origin}.{line0.origin_option}"
offshore = {n for n in tb.nodes["id"] if tb.node(n)["kind"] == "fondeo"}
stops = [st_ for st_ in line0.patterns[0].stops if st_.islands]

# Las secciones se crean en orden de lectura y se rellenan en orden de cálculo (los valores operativos alimentan la flota).
exp1 = st.expander("2 · Flota y tipo de buque", expanded=True)
exp2 = st.expander("3 · Valores operativos por isla", expanded=True)
exp3 = st.expander("4 · Simulación del año de operación", expanded=True)
exp4 = st.expander("5 · Transbordo en gabarra")
exp5 = st.expander("6 · Tiempos reales de los buques (itinerarios SPTMF)")
exp6 = st.expander("7 · Detalle técnico")

# ============================================================== 3 · valores operativos
with exp2:
    st.markdown("Ritmo de descarga en cada isla = el menor entre lo que mueve la gabarra y lo que retiran los camiones, por las horas de "
                "trabajo al día. Los valores por defecto reproducen la operación actual (itinerarios SPTMF y lámina ALG).")
    t_cont = reg0.get("net.unit.t_per_container")
    prods, ops_ov, rates = {}, {}, {}
    cols = st.columns(max(1, len(stops)))
    for col, s_ in zip(cols, stops):
        isl = s_.islands[0]
        col.markdown(f'<div style="font-weight:700;color:{lib.NAVY};border-bottom:2px solid {lib.ISLAND_COLOR.get(isl, lib.GREY)};'
                     f'padding-bottom:3px;margin-bottom:6px">{lib.ISLAND_LABEL.get(isl, isl)} · {lib.NODE_SHORT.get(s_.node, s_.node)}</div>',
                     unsafe_allow_html=True)
        k = f"{alt}:{role}:{s_.node}"
        g = lambda pid, d=NAN: reg0.get(pid) if pid in reg0 else d
        if s_.node in offshore and f"ops.barge.{s_.node}.cycle_hours" in reg0:
            nb = col.number_input("Gabarras", 0.0, 10.0, float(g(f"net.barge.gabarras_actuales.{s_.node}.count", 1)), 1.0, key=k + "nb")
            cpt = col.number_input("Contenedores por viaje de gabarra", 1.0, 20.0, float(g("net.barge.gabarras_actuales.capacity_containers", 2)), 1.0, key=k + "cpt")
            cyc = col.number_input("Ciclo de la gabarra (min)", 10.0, 600.0, float(round(g(f"ops.barge.{s_.node}.cycle_hours") * 60)), 5.0, key=k + "cyc")
            itr = {"sc_fondeo": "san_cristobal", "itabaca_fondeo": "santa_cruz"}.get(s_.node, isl)
            ntr = col.number_input("Camiones", 0.0, 50.0, float(g(f"ops.truck.{itr}.count", NAN)) if f"ops.truck.{itr}.count" in reg0 else 0.0, 1.0, key=k + "ntr",
                                   help="0 = sin dato: el camión no limita")
            ctr_def = g(f"ops.truck.{itr}.cycle_minutes", NAN)
            ctr = col.number_input("Ciclo del camión, ida y vuelta (min)", 0.0, 600.0, float(ctr_def) if not math.isnan(ctr_def) else 0.0, 5.0,
                                   key=k + "ctr", help="0 = sin dato")
            hrs = col.number_input("Horas de trabajo al día", 1.0, 24.0, float(g(f"ops.work_hours.{s_.node}.hours_per_day", 12)), 0.5, key=k + "hrs")
            r_ = fo.discharge_rate(nb, cpt, t_cont, cyc, ntr if ntr else NAN, ctr if ctr else NAN, hrs)
            prods[s_.node] = r_["t_per_day"]
            rates[s_.node] = {**r_, "barges": nb, "hours": hrs, "cycle_min": cyc, "containers_per_trip": cpt}
            col.markdown(f'<div class="gls-status" style="font-size:.85rem">{lib.fmt(r_["t_per_h"], 1)} t/h · <b>{lib.fmt(r_["t_per_day"])} t/día</b> · '
                         f'{lib.fmt(r_["h_per_t"] * 60, 1)} min por tonelada<br><span class="gls-note">Limita: {r_["bottleneck"]}'
                         + (f' (gabarra {lib.fmt(r_["barge_t_per_h"], 1)} t/h, camiones {lib.fmt(r_["truck_t_per_h"], 1)} t/h)' if not math.isnan(r_["truck_t_per_h"]) else "")
                         + "</span></div>", unsafe_allow_html=True)
        else:
            pr = col.number_input("Ritmo de descarga (t/día)", 0.0, 10000.0, float(s_.prod_t_per_day) if not math.isnan(s_.prod_t_per_day) else 0.0,
                                  5.0, key=k + "pr", help="Barcaza local o atraque directo: ritmo global de la escala")
            prods[s_.node] = pr if pr else NAN
        dw = col.number_input("Permanencia tras la descarga (d)", 0.0, 20.0, float(s_.dwell_days), 0.25, key=k + "dw", help="Espera por vacíos en la isla")
        rc = col.number_input("Escala de retorno por vacíos (d)", 0.0, 20.0, float(s_.return_call_days), 0.25, key=k + "rc")
        ops_ov[f"ops.prod.{role}.{s_.node}.{s_.option}.t_per_day"] = prods[s_.node]
        ops_ov[f"ops.dwell.{role}.{s_.node}.{s_.option}.days"] = dw
        ops_ov[f"ops.return_call.{role}.{s_.node}.{s_.option}.days"] = rc
    lib.label("Guayaquil")
    cg = st.columns(4)
    lp_id = f"ops.loadprod.{base_id}.t_per_day"
    load_prod = cg[0].number_input("Ritmo de carga del buque (t/día)", 0.0, 20000.0, float(reg0.get(lp_id)) if lp_id in reg0 else 0.0, 10.0,
                                   key=f"{alt}:{role}:lp") or NAN
    rec_id = f"ops.reception.{base_id}.days"
    reception = cg[1].number_input("Ventana de recepción de carga (d)", 0.0, 40.0, float(reg0.get(rec_id)) if rec_id in reg0 else 0.0, 0.25,
                                   key=f"{alt}:{role}:rec") or NAN
    ops_ov[rec_id] = reception

# Línea con los valores operativos del usuario
line = copy.deepcopy(line0)
for s_ in line.patterns[0].stops:
    if s_.node in prods:
        s_.prod_t_per_day = prods[s_.node]
        s_.dwell_days = ops_ov[f"ops.dwell.{role}.{s_.node}.{s_.option}.days"]
        s_.return_call_days = ops_ov[f"ops.return_call.{role}.{s_.node}.{s_.option}.days"]

# ============================================================== 2 · flota y tipo de buque
with exp1:
    c = st.columns(4)
    max_h = c[0].number_input("Intervalo máximo entre escalas (d)", 3.0, 30.0, float(reg0.get("ops.contour.max_headway_days")), 0.5,
                              help="Requisito de servicio (lo fija el cliente). La autonomía de perecederos es de 10 días.")
    u = c[1].number_input("Ocupación máxima del buque", 0.5, 1.0, float(reg0.get("ops.design.max_load_factor")), 0.05)
    cv_id = "ops.sptmf.r12.payload_cv" if role == "principal" else "ops.sptmf.r3.payload_cv"
    z = c[2].number_input("Margen de punta (z)", 0.0, 3.0, float(reg0.get("ops.design.peak_z")), 0.1, help="1,28 = escala P90")
    cv = c[3].number_input("Variabilidad de la carga por escala", 0.0, 1.0, float(reg0.get(cv_id)), 0.01)
    peak = 1 + z * cv
    cat = lib.catalog()
    t_teu = reg0.get("net.unit.t_per_teu")
    cat["capacity_t"] = cat["capacity_t"].where(cat["capacity_t"].notna(), cat["capacity_teu"] * t_teu)
    specs = [fo.VesselSpec(r_.id, r_.label, r_.type, float(r_.capacity_t), float(r_.speed_kn), float(r_.capacity_teu)) for r_ in cat.itertuples()]
    mode = st.radio("Variable que fijas", ["buque", "escalas"], horizontal=True,
                    format_func=lambda m: {"buque": "Fijo el buque tipo → el modelo calcula escalas y buques",
                                           "escalas": "Fijo las escalas → el modelo calcula el buque y los buques"}[m])
    if mode == "buque":
        c = st.columns([3, 2])
        opts = [v.id for v in specs] + ["__nuevo__"]
        pick = c[0].selectbox("Buque tipo", opts, format_func=lambda i: "Nuevo buque tipo…" if i == "__nuevo__" else
                              next(f"{v.label} · {lib.fmt(v.capacity_t)} t" + (f" ({lib.fmt(v.capacity_teu)} TEU)" if not math.isnan(v.capacity_teu) else "")
                                   for v in specs if v.id == i))
        if pick == "__nuevo__":
            cc = st.columns(5)
            name = cc[0].text_input("Nombre", "RoRo 100 TEU")
            vtype = cc[1].selectbox("Tipo", ["roro", "lolo", "multiproposito", "convencional", "ruta3"])
            teu = cc[2].number_input("Capacidad (TEU)", 0.0, 3000.0, value=None, step=10.0)
            cap_t = cc[3].number_input("o capacidad (t)", 0.0, 20000.0, value=None, step=100.0)
            spd = cc[4].number_input("Velocidad (nudos)", 0.0, 25.0, value=None, step=0.5)
            cap = cap_t if cap_t else (teu * t_teu if teu else NAN)
            vessel = fo.VesselSpec("nuevo", name, vtype, cap, spd if spd else NAN, teu if teu else NAN)
            if st.button("Guardar en el catálogo de buques tipo", disabled=math.isnan(cap) or not spd):
                lib.save_vessel({"id": name.lower().replace(" ", "_"), "label": name, "type": vtype, "capacity_teu": teu, "capacity_t": cap_t,
                                 "speed_kn": spd, "source": f"Usuario del dashboard ({date.today():%d/%m/%Y})", "status": "supuesto", "notes": ""})
                st.rerun()
        else:
            vessel = next(v for v in specs if v.id == pick)
        design = fo.solve_for_vessel(line, dem_y, vessel, load_prod, u, peak, max_h)
    else:
        c = st.columns([2, 2, 2])
        how = c[0].radio("Fijar", ["escalas/año", "intervalo (días)"], horizontal=True)
        n_calls = c[1].number_input("Escalas al año", 4.0, 200.0, 28.0, 1.0) if how == "escalas/año" else \
            365 / c[1].number_input("Intervalo entre zarpes (días)", 2.0, 60.0, 13.0, 0.5)
        spd = c[2].number_input("Velocidad del buque (nudos)", 0.0, 25.0, float(line.speed_kn) if not math.isnan(line.speed_kn) else 9.12, 0.5)
        need, d2 = fo.solve_for_calls(line, dem_y, n_calls, [fo.VesselSpec(v.id, v.label, v.type, v.capacity_t, spd, v.capacity_teu) for v in specs],
                                      load_prod, u, peak, max_h)
        vessel = fo.VesselSpec("requerido", f"Buque de {lib.fmt(need)} t", line.vessel_type, need, spd, need / t_teu)
        design = d2 if d2 is not None else fo.evaluate(line, dem_y, vessel, n_calls, load_prod, u, peak, max_h)
        if d2 is not None:
            vessel = next(v for v in specs if v.label == d2.vessel)
            vessel = fo.VesselSpec(vessel.id, vessel.label, vessel.type, vessel.capacity_t, spd, vessel.capacity_teu)
        st.markdown(f'<div class="gls-note">Capacidad necesaria por escala: {lib.fmt(need)} t (≈ {lib.fmt(need / t_teu)} TEU).'
                    + ("" if d2 is not None else " Ningún buque del catálogo llega: se usa el buque exacto necesario.") + "</div>",
                    unsafe_allow_html=True)

    ok = design.feasible_capacity and design.feasible_service and not math.isnan(design.fleet)
    m = st.columns(5)
    m[0].metric("Buques necesarios", lib.fmt(design.fleet), f"uso de la flota {design.fleet_utilization:.0%}".replace(".", ",")
                if not math.isnan(design.fleet_utilization) else "—", delta_color="off", delta_arrow="off")
    m[1].metric("Escalas al año", lib.fmt(design.calls_year), f"un zarpe cada {lib.fmt(design.headway_days, 1)} días", delta_color="off", delta_arrow="off")
    m[2].metric("Rotación del buque", f"{lib.fmt(design.rotation_days, 1)} d", "sin esperas en origen", delta_color="off", delta_arrow="off")
    m[3].metric("Carga por escala", f"{lib.fmt(design.cargo_per_call_t)} t", f"ocupación {design.load_factor_mean:.0%}".replace(".", ",")
                if not math.isnan(design.load_factor_mean) else "—", delta_color="off", delta_arrow="off")
    m[4].metric("Buque tipo", design.vessel[:22], f"{lib.fmt(design.capacity_t)} t", delta_color="off", delta_arrow="off")
    if not ok:
        st.markdown(f'<div class="gls-note" style="color:{lib.RED}">No cumple: {design.binding or "faltan datos"}.</div>', unsafe_allow_html=True)

    lib.label("Cómo se calcula el número de buques")
    rows = []
    for s_ in line.patterns[0].stops:
        if not s_.islands:
            continue
        t_call = sum(dem_y.get(i, 0) for i in s_.islands) / design.calls_year
        dis = max(s_.min_stay_days, t_call / s_.prod_t_per_day) if s_.prod_t_per_day else NAN
        rows.append({"Isla": ", ".join(lib.ISLAND_LABEL.get(i, i) for i in s_.islands), "t/año": sum(dem_y.get(i, 0) for i in s_.islands),
                     "t por escala": t_call, "Ritmo de descarga (t/día)": s_.prod_t_per_day, "Días de descarga": dis,
                     "Espera por vacíos (d)": s_.dwell_days + s_.return_call_days, "Días en la isla": dis + s_.dwell_days + s_.return_call_days})
    lib.grid(lib.table(pd.DataFrame(rows), {"t/año": 0, "t por escala": 0, "Ritmo de descarga (t/día)": 0, "Días de descarga": 2,
                                            "Espera por vacíos (d)": 2, "Días en la isla": 2}))
    st.markdown(f'<div class="gls-status">Rotación = carga en Guayaquil <b>{lib.fmt(design.load_days, 1)} d</b> + navegación '
                f'<b>{lib.fmt(design.sea_days, 1)} d</b> + días en las islas <b>{lib.fmt(design.stop_days, 1)} d</b> = '
                f'<b>{lib.fmt(design.rotation_days, 1)} d</b>. &nbsp; Buques = rotación ÷ intervalo = {lib.fmt(design.rotation_days, 1)} ÷ '
                f'{lib.fmt(design.headway_days, 1)} = {lib.fmt(design.rotation_days / design.headway_days, 2) if design.headway_days else "—"} → '
                f'<b>{lib.fmt(design.fleet)}</b>.</div>', unsafe_allow_html=True)

    lib.label(f"Buques y escalas necesarios según el año (demanda P{q}, {design.vessel})")
    yrs, fl, ca = [], [], []
    for k_, y_ in enumerate(s["years"]):
        dy = dict(zip(islands, np.percentile(s["island"][:, k_, :], q, axis=0)))
        d_ = fo.solve_for_vessel(line, dy, fo.VesselSpec("v", design.vessel, line.vessel_type, design.capacity_t, vessel.speed_kn),
                                 load_prod, u, peak, max_h) if mode == "buque" else \
            fo.evaluate(line, dy, fo.VesselSpec("v", design.vessel, line.vessel_type, design.capacity_t, vessel.speed_kn),
                        design.calls_year, load_prod, u, peak, max_h)
        yrs.append(y_)
        fl.append(d_.fleet)
        ca.append(d_.calls_year)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=yrs, y=fl, mode="lines", line=dict(shape="hv", color=lib.NAVY, width=2.5), name="Buques",
                             hovertemplate="%{x}: %{y} buques<extra></extra>"))
    lib.style_fig(fig, 250)
    fig.update_layout(yaxis_title="buques", margin=dict(l=60, r=30, t=20, b=40), showlegend=False)
    fig.update_yaxes(dtick=1, rangemode="tozero")
    fig.add_vline(x=year, line=dict(color="#C9D3DE", dash="dot"))
    st.plotly_chart(fig, width="stretch")
    st.markdown('<div class="gls-note">Escalón: año en que la demanda obliga a añadir un buque (con el buque tipo y el intervalo máximo '
                f'elegidos). Escalas al año: de {lib.fmt(ca[0])} en {yrs[0]} a {lib.fmt(ca[-1])} en {yrs[-1]}.</div>', unsafe_allow_html=True)

# ============================================================== 4 · simulación
with exp3:
    if not ok:
        st.markdown('<div class="gls-note">Define en la sección 2 una flota que cumpla para simular.</div>', unsafe_allow_html=True)
        r = None
    else:
        sim_ov = {**ops_ov, f"ops.sched.{base_id}.headway_days": design.headway_days, f"ops.sched.{base_id}.fleet": design.fleet,
                  f"ops.load.{base_id}.days": design.load_days, f"net.vessel.{line.vessel_type}.capacity_t": design.capacity_t,
                  f"net.vessel.{line.vessel_type}.payload_t": design.cargo_per_call_t, f"net.vessel.{line.vessel_type}.speed_kn": vessel.speed_kn}
        sim_ov = {k: float(v) for k, v in sim_ov.items() if not (isinstance(v, float) and math.isnan(v))}
        n_s = st.select_slider("Simulaciones de demanda", [50, 100, 250, 500], value=100, key="nsim")
        r = lib.ops_sim(sc, alt, year, n_s, tuple(sorted(sim_ov.items())))
        if r["calibration"].empty:
            lib.bullet_list(r["notes"][:3])
        else:
            cal = r["calibration"].groupby("line").mean(numeric_only=True)
            cl = cal.loc[role] if role in cal.index else None
            jj = [i for i, x in enumerate(r["islands"]) if np.isfinite(r["e2e"][:, i]).any()]
            m = st.columns(5)
            if cl is not None:
                m[0].metric(f"Zarpes simulados · {LINE_LABEL[role]}", lib.fmt(cl["departures"]), f"cada {lib.fmt(cl['headway'], 1)} días", delta_color="off", delta_arrow="off")
                m[1].metric("Rotación simulada", f"{lib.fmt(cl['rotation'], 1)} d", f"espera en Guayaquil {lib.fmt(cl['wait_origin'], 1)} d", delta_color="off", delta_arrow="off")
            m[2].metric("Carga que se queda en tierra", f"{lib.fmt(cl['backlog_t'] if cl is not None else NAN)} t", "por zarpe, de media", delta_color="off", delta_arrow="off")
            m[3].metric("Carga dentro del plazo", f"{np.nanmean(r['comp']):.0%}".replace(".", ","), f"plazo máximo {lib.fmt(r['contour'])} d", delta_color="off", delta_arrow="off")
            m[4].metric("Intervalos > autonomía", f"{np.nanmean(r['pgap']):.0%}".replace(".", ","), f"perecederos {lib.fmt(r['autonomy'])} d", delta_color="off", delta_arrow="off")
            lib.grid(lib.table(pd.DataFrame([{"Isla": lib.ISLAND_LABEL[r["islands"][j]], "Días medios de la carga hasta el patio": np.nanmean(r["e2e"][:, j]),
                                              "Días máximos": np.nanmean(r["e2e_max"][:, j]), "Escalas al mes": np.nanmean(r["freq"][:, j]),
                                              "Ocupación del fondeo o muelle": np.nanmean(r["occ"][:, j])} for j in jj]),
                               {"Días medios de la carga hasta el patio": 1, "Días máximos": 1, "Escalas al mes": 2, "Ocupación del fondeo o muelle": 2}))
            st.markdown('<div class="gls-note">Días de la carga: desde que se entrega en Guayaquil hasta que llega al patio de destino. '
                        'Máximos: carga entregada el primer día de la ventana de recepción y descargada la última.</div>', unsafe_allow_html=True)
            t_g, t_m = st.tabs(["Flota en el tiempo", "Recorrido de un contenedor (mapa)"])
            with t_g:
                tr = r["trace"]
                win = st.slider("Ventana (días del año simulado)", 0, 365, (0, 120))
                t_ = tr[(tr["end"] >= win[0]) & (tr["start"] <= win[1])].copy()
                t_["start"] = t_["start"].clip(lower=win[0])
                t_["end"] = t_["end"].clip(upper=win[1])
                t_["buque"] = t_["line"].map(LINE_LABEL) + " · buque " + (t_["vessel"] + 1).astype(str)
                stage_col = {"Espera en Guayaquil": "#C9D3DE", "Carga en Guayaquil": lib.NAVY, "Navegación y retorno": "#9CC3E6",
                             "Escala de retorno (vacíos)": "#F2C38F"}
                fig = go.Figure()
                order = sorted(t_["buque"].unique(), reverse=True)
                for stage in ["Navegación y retorno", "Espera en Guayaquil", "Carga en Guayaquil", "Escala de retorno (vacíos)"] + sorted(
                        x for x in t_["stage"].unique() if x.startswith("Escala ") and "retorno" not in x):
                    x = t_[t_["stage"] == stage]
                    if x.empty:
                        continue
                    node = stage.replace("Escala ", "")
                    isl = tb.node(node)["island"] if node in set(tb.nodes["id"]) else ""
                    label = stage if not stage.startswith("Escala ") or "retorno" in stage else f"Descarga en {lib.NODE_SHORT.get(node, node)}"
                    fig.add_trace(go.Bar(y=x["buque"], x=x["end"] - x["start"], base=x["start"], orientation="h", name=label,
                                         marker=dict(color=stage_col.get(stage, lib.ISLAND_COLOR.get(isl, lib.GREY)), line=dict(color="white", width=1)),
                                         customdata=np.c_[x["start"], x["end"]],
                                         hovertemplate=f"{label}<br>días %{{customdata[0]:.1f}} – %{{customdata[1]:.1f}}<extra>%{{y}}</extra>"))
                lib.style_fig(fig, 80 + 46 * max(1, len(order)))
                fig.update_layout(barmode="overlay", bargap=0.35, xaxis_title="día del año simulado", margin=dict(l=150, r=30, t=50, b=40))
                fig.update_yaxes(categoryorder="array", categoryarray=order, showgrid=False, tickformat="")
                fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", range=list(win))
                st.plotly_chart(fig, width="stretch")
                st.markdown('<div class="gls-note">Una simulación. La barra azul claro es el viaje completo; encima, las escalas. '
                            'Gris: espera en Guayaquil hasta el embarque; azul marino: carga.</div>', unsafe_allow_html=True)
            with t_m:
                cargo_call = {i: dem_y.get(i, 0) / design.calls_year for s_ in line.patterns[0].stops for i in s_.islands}
                actors, T = lib.journey_timeline(line, cargo_call, prods, design.load_days, vessel.speed_kn, reg0)
                view = st.radio("Vista", ["ruta", "guayaquil", "san_cristobal", "santa_cruz", "isabela", "floreana"], horizontal=True,
                                format_func=lambda v_: {"ruta": "Ruta completa", "guayaquil": "Guayaquil", "san_cristobal": "San Cristóbal",
                                                        "santa_cruz": "Santa Cruz", "isabela": "Isabela", "floreana": "Floreana"}[v_])
                st.plotly_chart(lib.journey_figure(actors, T, view), width="stretch")
                st.markdown('<div class="gls-note">Un viaje tipo con la flota y los valores operativos definidos: el contenedor sale de PuertoGal, '
                            'se embarca en Guayaquil, llega en el buque, pasa a la gabarra, va en camión al centro de desconsolidación y vuelve '
                            'vacío al buque (logística inversa). Las carreteras de las islas son aproximadas hasta incorporar el KML de ALG.</div>',
                            unsafe_allow_html=True)

# ============================================================== 5 · transbordo
with exp4:
    off_stops = [s_ for s_ in line.patterns[0].stops if s_.node in rates]
    if not off_stops or not ok:
        st.markdown('<div class="gls-note">Esta línea no descarga en fondeo con gabarra.</div>', unsafe_allow_html=True)
    else:
        rows, tot_h, tot_trips, tot_cont, tot_vd = [], 0.0, 0.0, 0.0, 0.0
        for s_ in off_stops:
            rr = rates[s_.node]
            t_call = sum(dem_y.get(i, 0) for i in s_.islands) / design.calls_year
            cont = t_call / t_cont
            trips = cont / rr["containers_per_trip"]
            hours_call = trips * rr["cycle_min"] / 60
            dis = t_call / s_.prod_t_per_day
            stay = dis + s_.dwell_days + s_.return_call_days
            rows.append({"Isla": lib.ISLAND_LABEL.get(s_.islands[0]), "Contenedores por escala": cont, "Viajes de gabarra por escala": trips,
                         "Horas de gabarra por escala": hours_call, "Horas de gabarra al año": hours_call * design.calls_year,
                         "Días de descarga por escala": dis, "Días de buque fondeado al año": stay * design.calls_year})
            tot_h += hours_call * design.calls_year
            tot_trips += trips * design.calls_year
            tot_cont += cont * design.calls_year
            tot_vd += stay * design.calls_year
        m = st.columns(4)
        m[0].metric("Horas de operación de gabarras al año", lib.fmt(tot_h), f"{lib.fmt(tot_trips)} viajes", delta_color="off", delta_arrow="off")
        m[1].metric("Días de buque fondeado al año", lib.fmt(tot_vd), f"{tot_vd / design.vessel_days_used:.0%} del tiempo de la flota".replace(".", ","),
                    delta_color="off", delta_arrow="off")
        m[2].metric("Contenedores con doble manipulación", lib.fmt(tot_cont), "buque → gabarra → muelle", delta_color="off", delta_arrow="off")
        m[3].metric("Contenedores vacíos de vuelta en gabarra", lib.fmt(tot_cont), "logística inversa", delta_color="off", delta_arrow="off")
        lib.grid(lib.table(pd.DataFrame(rows), {"Contenedores por escala": 0, "Viajes de gabarra por escala": 0, "Horas de gabarra por escala": 1,
                                                "Horas de gabarra al año": 0, "Días de descarga por escala": 2, "Días de buque fondeado al año": 0}))
        st.markdown('<div class="gls-note">Horas de gabarra cargada (ida al muelle y vuelta); la devolución de vacíos se hace en los mismos viajes de vuelta. '
                    'Además del tiempo de buque, el transbordo expone la operación al oleaje (fondeo de Tijeretas) y depende de una gabarra por isla.</div>',
                    unsafe_allow_html=True)

# ============================================================== 6 · itinerarios reales
with exp5:
    st.markdown("Tiempos de cada buque en los itinerarios publicados por la SPTMF (ruta 1-2 del 12/11/2026 y ruta 3 del 22/10/2026). "
                "Son los datos reales con los que se han fijado los valores por defecto de las secciones 2 y 3.")
    it = lib.itineraries()
    show = it.copy()
    for col_ in ("Llegada a Guayaquil", "Zarpe"):
        show[col_] = show[col_].dt.strftime("%d/%m/%Y")
    lib.grid(show.dropna(axis=1, how="all"))

# ============================================================== 7 · detalle técnico
with exp6:
    lib.grid(pd.DataFrame([{"Línea": LINE_LABEL.get(ln.role, ln.role), "Buque": ln.vessel_type,
                            "Escalas": " · ".join(" → ".join(lib.NODE_SHORT.get(st_.node, st_.node) for st_ in p_.stops) for p_ in ln.patterns)}
                           for ln in lines]))
    if r is not None and r["notes"]:
        lib.label("Notas de la simulación")
        lib.bullet_list(r["notes"])
    if line0.pending:
        lib.label("Datos que faltan en el registro para esta línea")
        lib.grid(pd.DataFrame([{"Dato": k, "Para qué": v} for k, v in line0.pending.items()]))
