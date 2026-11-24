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
           "Cómo funciona la cadena día a día: cuántos buques, cada cuánto zarpan y cuánto tarda la carga. "
           "Abre cada sección para ver el detalle.")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
NAN = float("nan")

# ============================================================== definición común
st.subheader("Definición")
c = st.columns([3, 2, 2, 1])
alt = c[0].selectbox("Alternativa", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
sc = c[1].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
year = c[2].slider("Año simulado", 2025, 2061, 2025, help="Año de demanda de la simulación de la operación")
n = c[3].selectbox("Simulaciones", [100, 250, 500, 1000], index=1)
r = lib.ops_run(sc, alt, year, n)
simulated = not r["calibration"].empty

# ============================================================== 1. resultado
with st.expander("1 · Resultado de la operación", expanded=True):
    if not simulated:
        st.markdown(f'<div class="gls-status">Alternativa {alt} · <span class="tag" style="color:{lib.AMBER}">sin simular</span>: '
                    'faltan datos de diseño (ver sección 6). Puedes dimensionarla en la sección 3 rellenándolos.</div>',
                    unsafe_allow_html=True)
    else:
        islands = r["islands"]
        served = [j for j, i in enumerate(islands) if np.isfinite(r["e2e"][:, j]).any()]
        cal = r["calibration"].groupby("line").mean(numeric_only=True)
        m = st.columns(5)
        p = cal.loc["principal"] if "principal" in cal.index else None
        if p is not None:
            m[0].metric("Zarpes al año · ruta 1-2", lib.fmt(p["departures"], 0), f"cada {lib.fmt(p['headway'], 1)} días", delta_color="off", delta_arrow="off")
            m[1].metric("Rotación del buque", f"{lib.fmt(p['rotation'], 1)} d", f"espera en Guayaquil {lib.fmt(p['wait_origin'], 1)} d", delta_color="off", delta_arrow="off")
        m[2].metric("Extremo a extremo medio", f"{lib.fmt(np.nanmean(r['e2e'][:, served]), 1)} d",
                    f"máximo {lib.fmt(np.nanmean(np.nanmax(r['e2e_max'][:, served], axis=1)), 1)} d", delta_color="off", delta_arrow="off")
        m[3].metric("Carga dentro del plazo", f"{np.nanmean(r['comp']):.0%}".replace(".", ","), f"contorno {lib.fmt(r['contour'], 0)} d", delta_color="off", delta_arrow="off")
        m[4].metric("Intervalos > autonomía", f"{np.nanmean(r['pgap']):.0%}".replace(".", ","), f"perecederos {lib.fmt(r['autonomy'], 0)} d", delta_color="off", delta_arrow="off")
        lib.label("Plazo de extremo a extremo por isla")
        rows = []
        for j in served:
            e, emax = r["e2e"][:, j], r["e2e_max"][:, j]
            rows.append({"Isla": lib.ISLAND_LABEL[islands[j]], "medio P10": np.nanpercentile(e, 10), "medio P50": np.nanpercentile(e, 50),
                         "medio P90": np.nanpercentile(e, 90), "máximo P50": np.nanpercentile(emax, 50), "máximo P90": np.nanpercentile(emax, 90),
                         "escalas/mes": np.nanmean(r["freq"][:, j]), "ocupación del fondeo": np.nanmean(r["occ"][:, j])})
        df = pd.DataFrame(rows)
        fig = go.Figure()
        for _, x in df.iterrows():
            isl = next(k for k, v in lib.ISLAND_LABEL.items() if v == x["Isla"])
            fig.add_trace(go.Scatter(x=[x["medio P10"], x["medio P90"]], y=[x["Isla"]] * 2, mode="lines",
                                     line=dict(color=lib.ISLAND_COLOR[isl], width=6), showlegend=False, hoverinfo="skip", opacity=0.35))
            fig.add_trace(go.Scatter(x=[x["medio P50"]], y=[x["Isla"]], mode="markers", marker=dict(size=12, color=lib.ISLAND_COLOR[isl],
                                     line=dict(color="white", width=2)), showlegend=False,
                                     hovertemplate=f"{x['Isla']}<br>medio P50 {x['medio P50']:.1f} d<extra></extra>"))
            fig.add_trace(go.Scatter(x=[x["máximo P50"]], y=[x["Isla"]], mode="markers", marker=dict(size=11, symbol="line-ns-open",
                                     color=lib.NAVY, line=dict(width=2)), showlegend=False,
                                     hovertemplate=f"{x['Isla']}<br>máximo P50 {x['máximo P50']:.1f} d<extra></extra>"))
        if np.isfinite(r["contour"]):
            fig.add_vline(x=r["contour"], line=dict(color=lib.RED, width=1, dash="dot"))
            fig.add_annotation(x=r["contour"], y=1, yref="paper", text=f"contorno {r['contour']:.0f} d", showarrow=False, xanchor="left",
                               xshift=4, font=dict(size=10, color=lib.RED))
        lib.style_fig(fig, 260)
        fig.update_layout(xaxis_title="días desde la entrega en Guayaquil", margin=dict(l=110, r=40, t=30, b=40))
        fig.update_yaxes(showgrid=False, tickformat="")
        fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", tickformat=",.0f")
        st.plotly_chart(fig, width="stretch")
        st.markdown('<div class="gls-note">Punto: extremo a extremo medio (P50 entre simulaciones; banda P10–P90). Marca vertical: plazo máximo '
                    '(carga recibida el primer día de la ventana y descargada la última).</div>', unsafe_allow_html=True)
        lib.grid(lib.table(df, {"medio P10": 1, "medio P50": 1, "medio P90": 1, "máximo P50": 1, "máximo P90": 1, "escalas/mes": 2,
                                "ocupación del fondeo": 2}))



# ============================================================== 2. flota en el tiempo
with st.expander("2 · Flota en el tiempo (diagrama de cada buque)"):
    if not simulated:
        st.markdown('<div class="gls-note">Sin simulación para esta alternativa.</div>', unsafe_allow_html=True)
    else:
        tr = r["trace"]
        if tr.empty:
            st.markdown('<div class="gls-note">Sin traza.</div>', unsafe_allow_html=True)
        else:
            win = st.slider("Ventana (días del año simulado)", 0, 365, (0, 120))
            t = tr[(tr["end"] >= win[0]) & (tr["start"] <= win[1])].copy()
            t["start"] = t["start"].clip(lower=win[0])
            t["end"] = t["end"].clip(upper=win[1])
            t["buque"] = t["line"].map({"principal": "Ruta 1-2", "ruta3": "Ruta 3"}) + " · buque " + (t["vessel"] + 1).astype(str)
            stage_col = {"Espera en Guayaquil": "#C9D3DE", "Carga en Guayaquil": lib.NAVY, "Navegación y retorno": "#9CC3E6",
                         "Escala de retorno (vacíos)": "#F2C38F"}
            fig = go.Figure()
            order = sorted(t["buque"].unique(), reverse=True)
            for stage in ["Navegación y retorno", "Espera en Guayaquil", "Carga en Guayaquil", "Escala de retorno (vacíos)"] + sorted(s for s in t["stage"].unique() if s.startswith("Escala")):
                x = t[t["stage"] == stage]
                if x.empty:
                    continue
                node = stage.replace("Escala ", "")
                isl = tb.node(node)["island"] if node in set(tb.nodes["id"]) else ""
                col = stage_col.get(stage, lib.ISLAND_COLOR.get(isl, lib.GREY))
                label = stage if not stage.startswith("Escala") else f"Escala {lib.NODE_SHORT.get(node, node)}"
                fig.add_trace(go.Bar(y=x["buque"], x=x["end"] - x["start"], base=x["start"], orientation="h", name=label,
                                     marker=dict(color=col, line=dict(color="white", width=1)),
                                     customdata=np.c_[x["start"], x["end"]],
                                     hovertemplate=f"{label}<br>días %{{customdata[0]:.1f}} – %{{customdata[1]:.1f}}<extra>%{{y}}</extra>"))
            lib.style_fig(fig, 80 + 46 * len(order))
            fig.update_layout(barmode="overlay", bargap=0.35, xaxis_title="día del año simulado", margin=dict(l=150, r=30, t=50, b=40))
            fig.update_yaxes(categoryorder="array", categoryarray=order, showgrid=False, tickformat="")
            fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", range=list(win))
            st.plotly_chart(fig, width="stretch")
            st.markdown('<div class="gls-note">Simulación 0. La barra de navegación cubre todo el viaje; encima, las escalas. '
                        'El tramo gris es la espera en Guayaquil hasta el embarque.</div>', unsafe_allow_html=True)


# ============================================================== 3. dimensionamiento
with st.expander("3 · Dimensionamiento de flota y calendario"):
    st.markdown("Fija **el buque tipo** o **las escalas**; el modelo calcula la otra variable, la rotación sin esperas y el número de buques.")
    c = st.columns([2, 1, 1])
    dyear = c[0].slider("Año de diseño", 2025, 2061, 2045, key="dyear")
    q = c[1].selectbox("Percentil de diseño", [50, 75, 90], index=2, format_func=lambda v: f"P{v}")
    role = c[2].selectbox("Línea", ["principal", "ruta3"], format_func=lambda x: {"principal": "Ruta 1-2", "ruta3": "Ruta 3"}[x])
    s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                    "dem.vis.noise_sd": 0.079}.items())))
    islands = s["islands"]
    iy = s["years"].index(dyear)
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
    design = None
    if line is None:
        st.markdown('<div class="gls-note">Esta alternativa no tiene esa línea (o se sirve con feeders desde el hub, aún no modelados).</div>',
                    unsafe_allow_html=True)
    else:
        load_prod = reg.get(lp_id) if lp_id in reg else NAN

        # ------------------------------------------------------------ criterios
        lib.label("Criterios de servicio y de diseño")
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

        lib.label("Variable que fija el usuario")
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
        lib.label("Resultado")
        ok = design.feasible_capacity and design.feasible_service and not math.isnan(design.fleet)
        colr = lib.GREEN if ok else lib.RED
        st.markdown(f'<div class="gls-status">Buque tipo <b>{design.vessel}</b> &nbsp;·&nbsp; demanda de diseño {dyear} P{q}: '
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
        lib.label("Exploración: buques necesarios según capacidad y escalas")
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
            best = fr[fr["optimal"]] if "optimal" in fr.columns else fr.iloc[0:0]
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
        lib.label("Validación con la simulación (SimPy)")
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
            o = operations.run(reg_v, plan, des, d, year=dyear)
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
                st.markdown(f'<div class="gls-note">200 simulaciones de demanda del año {dyear}. Las otras líneas siguen con su calendario del registro.</div>',
                            unsafe_allow_html=True)

# ============================================================== 4. transbordo
with st.expander("4 · Transbordo en gabarra: lo que cuesta descargar en fondeo"):
    if line is None or design is None:
        st.markdown('<div class="gls-note">Define primero la flota en la sección 3.</div>', unsafe_allow_html=True)
    else:
        # ------------------------------------------------------------ transbordo
        offshore = {n for n in tb.nodes["id"] if tb.node(n)["kind"] == "fondeo"}
        tp = fo.transshipment_profile(line, dem_design, design.calls_year, reg.get("net.unit.t_per_container"),
                                      reg.get("net.barge.gabarras_actuales.capacity_containers"),
                                      {n: reg.get(f"ops.barge.{n}.cycle_hours") for n in offshore if f"ops.barge.{n}.cycle_hours" in reg},
                                      {n: reg.get(f"net.barge.gabarras_actuales.{n}.count") for n in offshore if f"net.barge.gabarras_actuales.{n}.count" in reg},
                                      offshore) if not math.isnan(design.calls_year) else []
        if tp:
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

# ============================================================== 5. calibración
with st.expander("5 · Calibración con los itinerarios SPTMF"):
    if not simulated:
        st.markdown('<div class="gls-note">Sin simulación para esta alternativa.</div>', unsafe_allow_html=True)
    else:
        st.markdown("Comparación del modelo con los itinerarios SPTMF (noviembre–diciembre de 2026) y la serie de escalas 2024–2025.")
        ct = r["cal_targets"]
        if not ct.empty:
            ct["línea"] = ct["línea"].map({"principal": "Ruta 1-2", "ruta3": "Ruta 3"})
            ct["indicador"] = ct["indicador"].str.replace(r"^Ruta (1-2|3): ", "", regex=True).str.capitalize()
            ct = ct.assign(**{"desviación": [f"{v:+.0%}".replace(".", ",") for v in ct["desviación"]]})
            lib.grid(lib.table(ct, {"observado": 2, "modelo": 2}))
        lib.label("Detalle por línea (media de las simulaciones)")
        LAB = {"departures": "Zarpes al año", "headway": "Intervalo entre zarpes (d)", "rotation": "Rotación del buque (d)",
               "wait_origin": "Espera en Guayaquil hasta el embarque (d)", "t_per_call": "Carga por escala (t)",
               "cv_t_per_call": "Variabilidad de la carga por escala (CV)", "backlog_t": "Carga que espera al zarpe siguiente (t)",
               "queue_days": "Cola en el fondeo (d)"}
        show = r["calibration"].groupby("line").mean(numeric_only=True).drop(columns=["sim"]).T.reset_index()
        show["index"] = [LAB.get(x, "Estancia en " + lib.NODE_SHORT.get(x.replace("stay_", ""), x) + " (d)" if x.startswith("stay_") else x)
                         for x in show["index"]]
        show.columns = ["Indicador"] + [{"principal": "Ruta 1-2", "ruta3": "Ruta 3"}.get(c, c) for c in show.columns[1:]]
        lib.grid(lib.table(show, {c: 2 for c in show.columns[1:]}))


# ============================================================== 6. detalle técnico
with st.expander("6 · Detalle técnico: líneas simuladas, notas y datos pendientes"):
    lib.grid(pd.DataFrame([{"Línea": {"principal": "Ruta 1-2", "ruta3": "Ruta 3"}.get(l["role"], l["role"]), "Buque": l["type"],
                            "Intervalo (d)": l["headway_days"], "Origen del intervalo": l["headway_source"], "Flota": l["fleet"],
                            "Carga (d)": l["load_days"], "Recepción (d)": l["reception_days"],
                            "Escalas": " · ".join(" → ".join(lib.NODE_SHORT.get(s, s) for s in p["stops"]) for p in l["patterns"])}
                           for l in r["lines"]]).pipe(lib.table, {"Intervalo (d)": 1, "Flota": 0, "Carga (d)": 2, "Recepción (d)": 2}))
    if r["notes"]:
        lib.label("Notas")
        lib.bullet_list(r["notes"])

    if r["pending"]:
        lib.label("Datos que faltan para simular esta alternativa")
        lib.grid(pd.DataFrame([{"Dato": k, "Para qué": v} for k, v in r["pending"].items()]))
