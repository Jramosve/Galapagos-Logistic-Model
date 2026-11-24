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

lib.header("B3 · Flota y calendario",
           "El usuario fija el buque tipo o las escalas; el modelo calcula la otra variable, la rotación y el número de buques, "
           "y lo valida con la simulación.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
NAN = float("nan")

# ------------------------------------------------------------------ definición
st.subheader("Solución logística y demanda de diseño")
c = st.columns([3, 2, 2, 1, 1])
alt = c[0].selectbox("Alternativa", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = c[1].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
year = c[2].slider("Año de diseño", 2025, 2061, 2045)
q = c[3].selectbox("Percentil", [50, 75, 90], index=2, format_func=lambda v: f"P{v}")
role = c[4].selectbox("Línea", ["principal", "ruta3"], format_func=lambda r: {"principal": "Ruta 1-2", "ruta3": "Ruta 3"}[r])

s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                "dem.vis.noise_sd": 0.079}.items())))
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_design = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
reg0 = load_scenario(sc).resolved_registry()

# ------------------------------------------------------- datos que faltan (entrada del usuario)
plan, lines, notes = lib.plan_and_lines(reg0, alt, dem_base, dem_design)
gov_origin = lines[0].origin_option if lines else ""
origin = lines[0].origin if lines else ""
lp_id = f"ops.loadprod.{role}.{origin}.{gov_origin}.t_per_day"
needed = {}
line0 = next((ln for ln in lines if ln.role == role), None)
if line0 is not None:
    needed = {k: v for k, v in line0.pending.items() if k.startswith(("ops.prod.", "net.dist."))}
    if lp_id not in reg0:
        needed[lp_id] = f"Ritmo de carga en {origin} ({gov_origin})"
extra = {}
if needed:
    with st.expander(f"Datos de diseño que faltan para esta alternativa ({len(needed)}) · rellénalos para calcular", expanded=True):
        cols = st.columns(3)
        for k, (pid, why) in enumerate(sorted(needed.items())):
            v = cols[k % 3].number_input(why, min_value=0.0, value=None, step=10.0, key=f"need:{alt}:{pid}", help=pid)
            if v:
                extra[pid] = v
reg = lib.registry_with(reg0, extra)
plan, lines, notes = lib.plan_and_lines(reg, alt, dem_base, dem_design)
line = next((ln for ln in lines if ln.role == role), None)
if line is None:
    st.markdown('<div class="gls-note">Esta alternativa no tiene esa línea (o se sirve con feeders desde el hub, aún no modelados).</div>',
                unsafe_allow_html=True)
    st.stop()
load_prod = reg.get(lp_id) if lp_id in reg else NAN

# ------------------------------------------------------------ criterios
st.subheader("Criterios de servicio y de diseño")
c = st.columns(4)
max_h = c[0].number_input("Intervalo máximo entre escalas (días)", 3.0, 30.0, float(reg.get("ops.contour.max_headway_days")), 0.5,
                          help="Requisito de contorno (lo fija el cliente). La autonomía de perecederos es de 10 días.")
u = c[1].number_input("Ocupación máxima de diseño", 0.5, 1.0, float(reg.get("ops.design.max_load_factor")), 0.05)
z = c[2].number_input("Factor de punta (z)", 0.0, 3.0, float(reg.get("ops.design.peak_z")), 0.1, help="1,28 = escala P90")
cv_id = "ops.sptmf.r12.payload_cv" if role == "principal" else "ops.sptmf.r3.payload_cv"
cv = c[3].number_input("Variabilidad de la carga por escala (CV)", 0.0, 1.0, float(reg.get(cv_id)), 0.01, help=f"Serie SPTMF ({cv_id})")
peak = 1 + z * cv

# ------------------------------------------------------------ catálogo
cat = lib.catalog()
t_teu = reg.get("net.unit.t_per_teu")
cat["capacity_t"] = cat["capacity_t"].where(cat["capacity_t"].notna(), cat["capacity_teu"] * t_teu)
specs = [fo.VesselSpec(r.id, r.label, r.type, float(r.capacity_t), float(r.speed_kn), float(r.capacity_teu))
         for r in cat.itertuples()]

st.subheader("Variable que fija el usuario")
mode = st.radio("Modo", ["buque", "escalas"], horizontal=True, label_visibility="collapsed",
                format_func=lambda m: {"buque": "Fijo el buque tipo → el modelo calcula escalas y buques",
                                       "escalas": "Fijo las escalas → el modelo calcula el buque tipo y los buques"}[m])
demand_line = sum(dem_design.get(i, 0.0) for i in line.patterns[0].islands)
design = None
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
        spd = cc[4].number_input("Velocidad de servicio (nudos)", 0.0, 25.0, value=None, step=0.5)
        cap = cap_t if cap_t else (teu * t_teu if teu else NAN)
        vessel = fo.VesselSpec("nuevo", name, vtype, cap, spd if spd else NAN, teu if teu else NAN)
        if teu and not cap_t:
            st.markdown(f'<div class="gls-note">{lib.fmt(teu)} TEU × {lib.fmt(t_teu, 1)} t/TEU (supuesto del registro) = '
                        f'{lib.fmt(cap)} t.</div>', unsafe_allow_html=True)
        if st.button("Guardar en el catálogo de buques tipo", disabled=math.isnan(cap) or not spd):
            lib.save_vessel({"id": name.lower().replace(" ", "_"), "label": name, "type": vtype, "capacity_teu": teu,
                             "capacity_t": cap_t, "speed_kn": spd, "source": f"Usuario del dashboard ({date.today():%d/%m/%Y})",
                             "status": "supuesto", "notes": ""})
            st.rerun()
    else:
        vessel = next(v for v in specs if v.id == pick)
    if vessel.type not in (line.vessel_type, "convencional") and line.vessel_type != vessel.type:
        st.markdown(f'<div class="gls-note" style="color:{lib.AMBER}">El buque es {vessel.type} y la alternativa usa {line.vessel_type}: '
                    'la compatibilidad (rampas, grúas, fondeo) la valida B2.</div>', unsafe_allow_html=True)
    design = fo.solve_for_vessel(line, dem_design, vessel, load_prod, u, peak, max_h)
else:
    c = st.columns([2, 2, 3])
    how = c[0].radio("Fijar", ["escalas/año", "intervalo (días)"], horizontal=True)
    if how == "escalas/año":
        n_calls = c[1].number_input("Escalas al año", 4.0, 200.0, 36.0, 1.0)
    else:
        n_calls = 365 / c[1].number_input("Intervalo entre zarpes (días)", 2.0, 60.0, 10.0, 0.5)
    speed = c[2].number_input("Velocidad de servicio del buque (nudos)", 0.0, 25.0, float(line.speed_kn) if not math.isnan(line.speed_kn) else 9.12,
                              0.5, help="Por defecto, la de la flota de la línea")
    need, d2 = fo.solve_for_calls(line, dem_design, n_calls, [fo.VesselSpec(v.id, v.label, v.type, v.capacity_t, speed, v.capacity_teu)
                                                              for v in specs], load_prod, u, peak, max_h)
    st.markdown(f'<div class="gls-status">Capacidad necesaria por escala: <b>{lib.fmt(need)} t</b> '
                f'(≈ {lib.fmt(need / t_teu)} TEU a {lib.fmt(t_teu, 1)} t/TEU)</div>', unsafe_allow_html=True)
    vessel = fo.VesselSpec("requerido", f"Buque de {lib.fmt(need)} t", line.vessel_type, need, speed, need / t_teu)
    design = d2 if d2 is not None else fo.evaluate(line, dem_design, vessel, n_calls, load_prod, u, peak, max_h)
    if d2 is None:
        st.markdown('<div class="gls-note">Ningún buque del catálogo llega a esa capacidad: se muestra el buque exacto necesario.</div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------ resultado
st.subheader("Resultado")
ok = design.feasible_capacity and design.feasible_service and not math.isnan(design.fleet)
colr = lib.GREEN if ok else lib.RED
st.markdown(f'<div class="gls-status">Buque tipo <b>{design.vessel}</b> &nbsp;·&nbsp; demanda de diseño {year} P{q}: '
            f'<b>{lib.fmt(demand_line)} t/año</b> &nbsp;·&nbsp; <span class="tag" style="color:{colr}">'
            f'{"cumple" if ok else "no cumple"}</span>'
            + (f' &nbsp;<span class="gls-note">(limita: {design.binding})</span>' if design.binding else "") + "</div>",
            unsafe_allow_html=True)
m = st.columns(6)
m[0].metric("Buques", lib.fmt(design.fleet), f"uso de la flota {design.fleet_utilization:.0%}".replace(".", ",") if not math.isnan(design.fleet_utilization) else "—",
            delta_color="off", delta_arrow="off")
m[1].metric("Escalas al año", lib.fmt(design.calls_year), f"cada {lib.fmt(design.headway_days, 1)} días", delta_color="off", delta_arrow="off")
m[2].metric("Rotación", f"{lib.fmt(design.rotation_days, 1)} d", f"sin esperas en origen", delta_color="off", delta_arrow="off")
m[3].metric("Carga por escala", f"{lib.fmt(design.cargo_per_call_t)} t", f"diseño {lib.fmt(design.design_cargo_t)} t", delta_color="off", delta_arrow="off")
m[4].metric("Ocupación media", f"{design.load_factor_mean:.0%}".replace(".", ",") if not math.isnan(design.load_factor_mean) else "—",
            f"capacidad {lib.fmt(design.capacity_t)} t", delta_color="off", delta_arrow="off")
m[5].metric("Días de buque al año", lib.fmt(design.vessel_days_used), f"de {lib.fmt(design.fleet * 365)} disponibles" if not math.isnan(design.fleet) else "—",
            delta_color="off", delta_arrow="off")
fig = go.Figure(go.Bar(x=[design.load_days, design.sea_days, design.stop_days], y=["Carga en origen", "Navegación", "Escalas en islas"],
                       orientation="h", marker=dict(color=[lib.NAVY, "#9CC3E6", "#2F6DB5"]),
                       text=[f"{lib.fmt(v, 1)} d" for v in (design.load_days, design.sea_days, design.stop_days)], textposition="outside",
                       cliponaxis=False, hovertemplate="%{y}: %{x:.1f} días<extra></extra>"))
lib.style_fig(fig, 190)
fig.update_layout(margin=dict(l=130, r=60, t=10, b=30), xaxis_title="días de la rotación")
fig.update_yaxes(showgrid=False, tickformat="", autorange="reversed")
fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", tickformat=",.0f")
st.plotly_chart(fig, width="stretch")

# ------------------------------------------------------------ exploración
st.subheader("Exploración: buques necesarios según capacidad y escalas")
spd = vessel.speed_kn if not math.isnan(vessel.speed_kn) else line.speed_kn
caps = sorted(set([500 * k for k in range(1, 15)] + ([round(vessel.capacity_t)] if not math.isnan(vessel.capacity_t) else [])))
grid = [fo.VesselSpec(f"c{cp}", f"{cp} t", line.vessel_type, float(cp), spd) for cp in caps]
calls = range(max(4, int(365 / 30)), int(365 / 3) + 1, 2)
rows = fo.frontier(line, dem_design, grid, calls, load_prod, u, peak, max_h)
if rows:
    fr = pd.DataFrame(rows)
    z_ = fr.pivot(index="capacity_t", columns="calls_year", values="fleet")
    feas = fr.pivot(index="capacity_t", columns="calls_year", values="feasible")
    zz = z_.where(feas)
    fig = go.Figure(go.Heatmap(z=zz.values, x=zz.columns, y=zz.index, colorscale=[[0, "#EAF3FB"], [1, lib.NAVY]], xgap=1, ygap=1,
                               colorbar=dict(title=dict(text="buques", font=dict(size=11)), thickness=10),
                               hovertemplate="%{y:,.0f} t · %{x} escalas/año<br>%{z} buques<extra></extra>"))
    best = fr[fr.get("optimal", False) == True]
    if not best.empty:
        b = best.iloc[0]
        fig.add_trace(go.Scatter(x=[b["calls_year"]], y=[b["capacity_t"]], mode="markers", marker=dict(size=14, symbol="circle-open",
                                 color=lib.RED, line=dict(width=2)), name="mínimo de buques", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=[design.calls_year], y=[design.capacity_t], mode="markers", marker=dict(size=12, symbol="x", color=lib.AMBER),
                             name="selección", hoverinfo="skip"))
    lib.style_fig(fig, 360)
    fig.update_layout(xaxis_title="escalas al año", yaxis_title="capacidad del buque (t)", margin=dict(l=70, r=40, t=40, b=40))
    st.plotly_chart(fig, width="stretch")
    st.markdown('<div class="gls-note">Celdas en blanco: no cumplen la capacidad (carga de diseño > ocupación máxima) o el intervalo máximo. '
                'Círculo: mínimo de buques y, a igualdad, menor capacidad total. Sin costes (B4) el criterio es la flota; '
                'con B4 será el coste del sistema.</div>', unsafe_allow_html=True)

# ------------------------------------------------------------ validación SimPy
st.subheader("Validación con la simulación (SimPy)")
if st.button("Simular un año con esta flota y calendario", disabled=not ok):
    from gls import operations
    from gls.orchestrator import run_demand, size_design

    base = f"{role}.{line.origin}.{line.origin_option}"
    ov = {f"ops.sched.{base}.headway_days": design.headway_days, f"ops.sched.{base}.fleet": design.fleet,
          f"ops.load.{base}.days": design.load_days, f"net.vessel.{line.vessel_type}.capacity_t": design.capacity_t,
          f"net.vessel.{line.vessel_type}.payload_t": design.cargo_per_call_t, f"net.vessel.{line.vessel_type}.speed_kn": spd}
    for k_ in list(ov):
        if k_.endswith(".days") and k_.startswith("ops.load."):
            pass
    reg_v = lib.registry_with(reg, ov)
    sc_o = load_scenario(sc)
    sc_o.simulation.n_sims = 200
    d = run_demand(sc_o, reg_v)
    des = size_design(reg_v, d, alt, q)
    o = operations.run(reg_v, plan, des, d, year=year)
    ccal = pd.DataFrame(o.calibration)
    if ccal.empty:
        lib.bullet_list(o.notes)
    else:
        cl = ccal[ccal["line"] == role].mean(numeric_only=True)
        jj = [islands.index(i) for i in line.islands]
        mm = st.columns(5)
        mm[0].metric("Zarpes simulados", lib.fmt(cl["departures"]))
        mm[1].metric("Rotación simulada", f"{lib.fmt(cl['rotation'], 1)} d", f"espera en origen {lib.fmt(cl['wait_origin'], 1)} d", delta_color="off", delta_arrow="off")
        mm[2].metric("Extremo a extremo medio", f"{lib.fmt(np.nanmean(o.fields['e2e_days'].values[:, jj]), 1)} d",
                     f"máximo {lib.fmt(np.nanmean(o.extras['e2e_max_days'][:, jj]), 1)} d", delta_color="off", delta_arrow="off")
        mm[3].metric("Carga que espera al zarpe siguiente", f"{lib.fmt(cl['backlog_t'])} t")
        mm[4].metric("Intervalos > autonomía", f"{np.nanmean(o.fields['p_gap_gt_autonomy'].values):.0%}".replace(".", ","))
        st.markdown(f'<div class="gls-note">200 simulaciones de demanda del año {year}. Las otras líneas siguen con su calendario del registro.</div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------ transbordo
offshore = {n for n in tb.nodes["id"] if tb.node(n)["kind"] == "fondeo"}
tp = fo.transshipment_profile(line, dem_design, design.calls_year, reg.get("net.unit.t_per_container"),
                              reg.get("net.barge.gabarras_actuales.capacity_containers"),
                              {n: reg.get(f"ops.barge.{n}.cycle_hours") for n in offshore if f"ops.barge.{n}.cycle_hours" in reg},
                              {n: reg.get(f"net.barge.gabarras_actuales.{n}.count") for n in offshore if f"net.barge.gabarras_actuales.{n}.count" in reg},
                              offshore) if not math.isnan(design.calls_year) else []
if tp:
    st.subheader("El coste del transbordo en gabarra")
    anch = sum(r["vessel_days_year"] for r in tp)
    trips = sum(r["barge_trips_per_call"] for r in tp) * design.calls_year
    conts = sum(r["containers_per_call"] for r in tp) * design.calls_year
    m = st.columns(4)
    m[0].metric("Días de buque fondeado al año", lib.fmt(anch), f"{anch / design.vessel_days_used:.0%} del tiempo de la flota".replace(".", ","),
                delta_color="off", delta_arrow="off")
    m[1].metric("Viajes de gabarra al año", lib.fmt(trips), f"{lib.fmt(sum(r['barge_hours_per_call'] for r in tp) * design.calls_year)} h de gabarra",
                delta_color="off", delta_arrow="off")
    m[2].metric("Contenedores con doble manipulación", lib.fmt(conts), "buque → gabarra → muelle", delta_color="off", delta_arrow="off")
    m[3].metric("Horas/día de gabarra (peor isla)", lib.fmt(max(r["hours_per_day_needed"] for r in tp), 1), "con una gabarra por isla",
                delta_color="off", delta_arrow="off")
    lib.grid(lib.table(pd.DataFrame([{"Fondeo": lib.NODE_SHORT.get(r["node"], r["node"]), "t/escala": r["t_per_call"],
                                      "contenedores/escala": r["containers_per_call"], "viajes de gabarra/escala": r["barge_trips_per_call"],
                                      "horas de gabarra/escala": r["barge_hours_per_call"], "horas/día necesarias": r["hours_per_day_needed"],
                                      "días de descarga": r["discharge_days"], "estancia total (d)": r["stay_days"],
                                      "días de buque/año": r["vessel_days_year"]} for r in tp]),
                       {"t/escala": 0, "contenedores/escala": 0, "viajes de gabarra/escala": 1, "horas de gabarra/escala": 1,
                        "horas/día necesarias": 1, "días de descarga": 2, "estancia total (d)": 2, "días de buque/año": 0}))
    lib.label("¿Y si se descargara directamente en muelle?")
    c = st.columns([2, 2, 3])
    mult = c[0].slider("Ritmo de descarga frente al actual (×)", 1.0, 5.0, 2.0, 0.25,
                       help="Supuesto de prueba: atraque directo con grúa o rampa. El dato real depende de la obra (pendiente).")
    keep_dwell = c[1].checkbox("Mantener la espera por vacíos", True)
    alt_line = copy.deepcopy(line)
    for s_ in alt_line.patterns[0].stops:
        if s_.node in offshore and s_.islands:
            s_.prod_t_per_day *= mult
            if not keep_dwell:
                s_.dwell_days = s_.return_call_days = 0.0
    d_alt = fo.evaluate(alt_line, dem_design, fo.VesselSpec("x", design.vessel, line.vessel_type, design.capacity_t, spd),
                        design.calls_year, load_prod, u, peak, max_h)
    st.markdown(f'<div class="gls-status">Rotación <b>{lib.fmt(design.rotation_days, 1)} → {lib.fmt(d_alt.rotation_days, 1)} d</b> '
                f'&nbsp;·&nbsp; buques <b>{lib.fmt(design.fleet)} → {lib.fmt(d_alt.fleet)}</b> &nbsp;·&nbsp; días de buque al año '
                f'<b>{lib.fmt(design.vessel_days_used)} → {lib.fmt(d_alt.vessel_days_used)}</b></div>', unsafe_allow_html=True)
    st.markdown('<div class="gls-note">Además del tiempo de buque, el transbordo añade una manipulación por contenedor, exposición al oleaje '
                '(fondeo de Tijeretas), riesgo de daño y dependencia de una sola gabarra por isla. Los costes se valorarán en B4.</div>',
                unsafe_allow_html=True)
