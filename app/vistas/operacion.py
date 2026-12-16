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
from gls.operations.reception import WINDOW_ID, load_rule, uses_rule

lib.header("B3 · Operación",
           "Flota y buque de cada línea, valores operativos de cada puerto y simulación del año, para la solución definida en B2.")
tb = lib.tables()
NAN = float("nan")
LINE_LABEL = lib.LINE_NAME
CV_ID = {"principal": "ops.sptmf.r12.payload_cv", "ruta3": "ops.sptmf.r3.payload_cv"}       # feeders: la de las rutas 1-2 (supuesto)
DEF_VESSEL = {"principal": "fusion_actual", "ruta3": "isabella_actual"}
DEF_MAXH = {"ruta3": "ops.contour.ruta3.max_headway_days"}      # Ruta 3: su propio intervalo máximo (hoy 18 d, itinerario SPTMF)


def line_islands(ln) -> str:
    isl = [lib.ISLAND_LABEL.get(i, i) for i in ln.islands]
    return isl[0] if len(isl) == 1 else ", ".join(isl[:-1]) + " y " + isl[-1]

sol = lib.solution()
lib.solution_banner(sol)
key_cfg = tuple(sorted(sol["cfg"].items()))
ns = "b3:" + "|".join(f"{k}={v}" for k, v in key_cfg)         # las claves de los widgets dependen de la solución

# ============================================================== 1 · demanda
lib.step(1, "Demanda con la que se dimensiona y se simula")
c = st.columns([2, 3, 1])
scs = lib.scenarios()
sc = lib.sticky(c[0].selectbox, "Escenario de demanda", "b3:sc", options=scs, index=scs.index(sol["sc"]) if sol["sc"] in scs else 0,
                format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
year = lib.sticky(c[1].slider, "Año", "b3:year", min_value=2025, max_value=2061, value=2025,
                  help="Año de demanda con el que se dimensiona la flota y se simula la operación")
q = lib.sticky(c[2].selectbox, "Percentil", "b3:q", options=[50, 75, 90], index=0, format_func=lambda v: f"P{v}")

s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                "dem.vis.noise_sd": 0.079}.items())))
islands = s["islands"]
iy = s["years"].index(year)
dem_base = dict(zip(islands, s["island"][:, 0, :].mean(axis=0)))
dem_y = dict(zip(islands, np.percentile(s["island"][:, iy, :], q, axis=0)))
reg0 = lib.registry_with(load_scenario(sc).resolved_registry(), sol["tests"])
plan, lines0, notes = lib.plan_and_lines(reg0, sol["cfg"], sol["family"], dem_base, dem_y)
lines0 = [ln for ln in lines0 if ln.role in LINE_LABEL]
feeder_lines = [ln for ln in lines0 if ln.source_hub]
if not lines0:
    st.markdown('<div class="gls-note">Esta solución no tiene líneas simulables.</div>',
                unsafe_allow_html=True)
    st.stop()
offshore = {n for n in tb.nodes["id"] if tb.node(n)["kind"] == "fondeo"}
t_cont = reg0.get("net.unit.t_per_container")
g = lambda pid, d=NAN: reg0.get(pid) if pid in reg0 and reg0.param(pid).base is not None else d


def num(col, label, key, value, lo, hi, step, **kw):
    """number_input que recuerda su valor; un valor desconocido (NaN) se muestra vacío."""
    v = None if value is None or (isinstance(value, float) and math.isnan(value)) else float(value)
    out = lib.sticky(col.number_input, label, f"{ns}:{key}", min_value=lo, max_value=hi, value=v, step=step, **kw)
    return NAN if out is None else float(out)


exp1 = lib.section(2, "Flota y tipo de buque de cada línea", expanded=True)
exp2 = lib.section(3, "Valores operativos: Guayaquil y descarga en cada isla", expanded=True)
exp3 = lib.section(4, "Simulación del año de operación", expanded=True)
exp4 = lib.section(5, "Transbordo en gabarra")
exp5 = lib.section(6, "Tiempos reales de los buques (itinerarios SPTMF)")
exp6 = lib.section(7, "Detalle técnico")

# ============================================================== 3 · valores operativos (alimentan la flota)
L = {}
with exp2:
    st.markdown("El tiempo del buque en cada puerto sale de las **productividades**: en Guayaquil, carga por escala ÷ productividad de "
                "carga (más la descarga del retorno si se conoce); en cada isla, carga de la isla ÷ ritmo de descarga, que es el menor "
                "entre lo que mueve la gabarra y lo que retiran los camiones, por las horas de trabajo. Valores por defecto: operación actual "
                "(itinerarios SPTMF y lámina ALG); vacío = dato pendiente.")
    lib.label("Carga en Guayaquil: orden de estiba y días que tarda cada línea")
    st.markdown('<div class="gls-note">El buque carga lo que se ha acumulado desde el zarpe anterior: días de carga = carga por escala ÷ '
                "productividad de carga de la terminal elegida en B2. El orden es el de la lámina de ALG (pesada al fondo, después la media "
                "y general, el reefer al final) y cada grupo ocupa el tiempo que le toca por su peso en la demanda.</div>", unsafe_allow_html=True)
    seq_box = st.container()          # se rellena cuando se conoce la carga por escala de cada línea (sección 2)
    for line0 in lines0:
        role = line0.role
        base_id = f"{role}.{line0.origin}.{line0.origin_option}"
        lib.label(f"{LINE_LABEL[role]} · {line_islands(line0)} · sale de {lib.node_name(line0.origin)}")
        stops = [st_ for st_ in line0.patterns[0].stops if st_.islands]
        cols = st.columns(len(stops) + 1)
        with cols[0]:
            where = "Hub de Baltra · carga del feeder" if line0.source_hub else f"Guayaquil · {lib.NODE_SHORT.get(line0.origin, line0.origin)}"
            st.markdown(f'<div style="font-weight:700;color:{lib.NAVY};border-bottom:2px solid {lib.NAVY};padding-bottom:3px;'
                        f'margin-bottom:2px">{where}</div>'
                        f'<div class="gls-note" style="margin-bottom:6px">Depende de: {lib.option_label(line0.origin_option)}</div>',
                        unsafe_allow_html=True)
            load_prod = num(cols[0], "Productividad de carga (t/día)", f"{role}:lp", g(f"ops.loadprod.{base_id}.t_per_day"), 0.0, 50000.0, 10.0)
            if line0.source_hub:
                unload_prod, reception = NAN, 0.0
            else:
                unload_prod = num(cols[0], "Productividad de descarga del retorno (t/día)", f"{role}:up", NAN, 0.0, 50000.0, 10.0,
                                  help="Vacíos y carga de retorno, en toneladas equivalentes. Vacío: no se suma (hoy va dentro de los días "
                                       "de carga calibrados).")
                if uses_rule(line0.origin):         # terminal nueva: días por tipo de carga, en «Recepción por tipo de carga»
                    reception = g(WINDOW_ID)
                    st.markdown(f'<div class="gls-note">Recepción: {lib.fmt(reception)} días por escala, por tipo de carga '
                                "(abajo, en «Recepción por tipo de carga»).</div>", unsafe_allow_html=True)
                else:
                    reception = num(cols[0], "Ventana de recepción de carga (d)", f"{role}:rec", g(f"ops.reception.{base_id}.days"), 0.0, 40.0, 0.25)
        prods, rates = {}, {}
        ops_ov = {} if uses_rule(line0.origin) else {f"ops.reception.{base_id}.days": reception}
        for col, s_ in zip(cols[1:], stops):
            isl = s_.islands[0]
            ttl = (f"Hub de Baltra · descarga de {len(s_.islands)} islas" if len(s_.islands) > 1
                   else f"{lib.ISLAND_LABEL.get(isl, isl)} · {lib.NODE_SHORT.get(s_.node, s_.node)}")
            col.markdown(f'<div style="font-weight:700;color:{lib.NAVY};border-bottom:2px solid {lib.ISLAND_COLOR.get(isl, lib.GREY) if len(s_.islands) == 1 else lib.TEAL};'
                         f'padding-bottom:3px;margin-bottom:2px">{ttl}</div>'
                         f'<div class="gls-note" style="margin-bottom:6px">Depende de: {lib.option_label(s_.option, s_.node)}</div>',
                         unsafe_allow_html=True)
            k = f"{role}:{s_.node}"
            if s_.node in offshore and f"ops.barge.{s_.node}.cycle_hours" in reg0:
                fleet_opt = sol["cfg"].get("flota_transbordo", "gabarras_actuales")
                nb = num(col, "Gabarras", k + "nb", g(f"net.barge.{fleet_opt}.{s_.node}.count", g(f"net.barge.gabarras_actuales.{s_.node}.count", 1)), 0.0, 10.0, 1.0)
                cpt = num(col, "Contenedores por viaje de gabarra", k + "cpt", g(f"net.barge.{fleet_opt}.capacity_containers",
                                                                                g("net.barge.gabarras_actuales.capacity_containers", 2)), 1.0, 20.0, 1.0)
                cyc = num(col, "Ciclo de la gabarra (min)", k + "cyc", round(g(f"ops.barge.{s_.node}.cycle_hours") * 60), 10.0, 600.0, 5.0)
                ntr = num(col, "Camiones", k + "ntr", g(f"ops.truck.{isl}.count"), 0.0, 50.0, 1.0, help="Vacío = sin dato: el camión no limita")
                ctr = num(col, "Ciclo del camión, ida y vuelta (min)", k + "ctr", g(f"ops.truck.{isl}.cycle_minutes"), 0.0, 600.0, 5.0,
                          help="Vacío = sin dato")
                hrs = num(col, "Horas de trabajo al día", k + "hrs", g(f"ops.work_hours.{s_.node}.hours_per_day", 12), 1.0, 24.0, 0.5)
                r_ = fo.discharge_rate(nb, cpt, t_cont, cyc, ntr if ntr else NAN, ctr if ctr else NAN, hrs)
                prods[s_.node] = r_["t_per_day"]
                rates[s_.node] = {**r_, "barges": nb, "hours": hrs, "cycle_min": cyc, "containers_per_trip": cpt}
                col.markdown(f'<div class="gls-status" style="font-size:.85rem"><b>{lib.fmt(r_["t_per_day"])} t/día</b> · '
                             f'{lib.fmt(r_["t_per_h"], 1)} t/h<br><span class="gls-note">Limita: {r_["bottleneck"]}</span></div>',
                             unsafe_allow_html=True)
            else:
                prods[s_.node] = num(col, "Ritmo de descarga (t/día)", k + "pr", s_.prod_t_per_day, 0.0, 20000.0, 5.0,
                                     help="Barcaza local, atraque directo o rampa: ritmo global de la escala")
            dw = num(col, "Permanencia tras la descarga (d)", k + "dw", s_.dwell_days, 0.0, 20.0, 0.25, help="Espera por vacíos en la isla")
            rc = num(col, "Escala de retorno por vacíos (d)", k + "rc", s_.return_call_days, 0.0, 20.0, 0.25)
            ops_ov[f"ops.prod.{role}.{s_.node}.{s_.option}.t_per_day"] = prods[s_.node]
            ops_ov[f"ops.dwell.{role}.{s_.node}.{s_.option}.days"] = 0.0 if math.isnan(dw) else dw
            ops_ov[f"ops.return_call.{role}.{s_.node}.{s_.option}.days"] = 0.0 if math.isnan(rc) else rc
        line = copy.deepcopy(line0)
        for s_ in line.patterns[0].stops:
            if s_.node in prods:
                s_.prod_t_per_day = prods[s_.node]
                s_.dwell_days = ops_ov[f"ops.dwell.{role}.{s_.node}.{s_.option}.days"]
                s_.return_call_days = ops_ov[f"ops.return_call.{role}.{s_.node}.{s_.option}.days"]
        L[role] = {"line0": line0, "line": line, "base_id": base_id, "prods": prods, "ops_ov": ops_ov, "rates": rates,
                   "load_prod": load_prod, "unload_prod": unload_prod}

# ============================================================== 2 · flota y tipo de buque
cat = lib.catalog()
t_teu = reg0.get("net.unit.t_per_teu")
cat["capacity_t"] = cat["capacity_t"].where(cat["capacity_t"].notna(), cat["capacity_teu"] * t_teu)
specs = [fo.VesselSpec(r_.id, r_.label, r_.type, float(r_.capacity_t), float(r_.speed_kn), float(r_.capacity_teu),
                       float(r_.draft_m) if str(r_.draft_m) not in ("", "nan") else NAN, float(r_.loa_m) if str(r_.loa_m) not in ("", "nan") else NAN)
         for r_ in cat.itertuples()]


def pool_for(line) -> tuple[list, list[str]]:
    """Buques candidatos de la línea: de su tipo y que caben (calado y eslora) en los puertos de su ruta."""
    nodes = [line.origin] + [s_.node for p_ in line.patterns for s_ in p_.stops]
    limits = {n: (g(f"net.node.{n}.draft_m"), g(f"net.node.{n}.max_loa_m")) for n in nodes}
    same = [v for v in specs if v.type == line.vessel_type]
    ok_ = [v for v in same if not fo.port_fit(v, nodes, limits)]
    out_ = [f"{v.label}: " + "; ".join(fo.port_fit(v, nodes, limits)) for v in same if fo.port_fit(v, nodes, limits)]
    return ok_, out_
CURRENT = {"principal": ["fusion_actual", "isla_de_la_plata"], "ruta3": ["isabella_actual", "paola"]}   # ALG, 24/11/2026
MODES = {"actual": "Flota actual (buques y calendario de hoy)", "espera": "Mínima espera: el modelo elige escalas y buques", "buque": "Fijo el buque → escalas mínimas",
         "escalas": "Fijo las escalas → el modelo elige el buque"}

with exp1:
    st.markdown("La velocidad sale del buque elegido (catálogo de buques tipo); los días en Guayaquil y en las islas, de las "
                "productividades de la sección 3, que dependen de la terminal y del tipo de descarga elegidos en B2. "
                "Cada línea se dimensiona en paralelo. El objetivo por defecto es que el buque **espere lo menos posible**: "
                "rotación = días en Guayaquil (carga y descarga) + navegación + días en las islas + regreso; con el buque fijado, el modelo "
                "elige las escalas al año con menos buques y, a igualdad, menos días de buque parado esperando en Guayaquil.")
    c = st.columns(3)
    u = num(c[0], "Ocupación máxima del buque", "u", reg0.get("ops.design.max_load_factor"), 0.5, 1.0, 0.05)
    z = num(c[1], "Margen de punta (z)", "z", reg0.get("ops.design.peak_z"), 0.0, 3.0, 0.1, help="1,28 = escala P90")
    umin = num(c[2], "Ocupación media mínima por escala (mínima espera)", "umin", g("ops.design.min_load_factor", 0.5), 0.0, 1.0, 0.05,
               help="Criterio de diseño por validar con ALG: evita bajar la espera a base de escalas casi vacías. 0 = sin límite.")
    if feeder_lines:
        stops_f = " → ".join(lib.NODE_SHORT.get(x.node, x.node) for x in feeder_lines[0].patterns[0].stops)
        st.markdown('<div class="gls-note">Con hub en Baltra el buque principal descarga todas las islas en el hub y <b>un feeder</b> reparte '
                    f"por todas en un recorrido triangular: Hub Baltra → {stops_f} → Hub Baltra (orden de menor distancia). Santa Cruz va por "
                    "el cruce del canal. El feeder se dimensiona como una línea: buque, escalas y buques; su carga es la que deja el buque "
                    "principal en el hub.</div>", unsafe_allow_html=True)
    roles = list(L)
    cols = []
    for k0 in range(0, len(roles), 2):
        cols += list(st.columns(2))
    for col, (role, d) in zip(cols, L.items()):
        line = d["line"]
        with col:
            colr = lib.LINE_COLOR.get(role, lib.TEAL)
            st.markdown(f'<div style="font-weight:700;color:{colr};border-bottom:2px solid {colr};'
                        f'padding-bottom:3px;margin-bottom:6px;margin-top:10px">{LINE_LABEL[role]} · {line_islands(line)}</div>', unsafe_allow_html=True)
            modes = list(MODES) if not line.source_hub else ["escalas", "espera", "buque"]
            mode = lib.sticky(st.radio, "Cómo se dimensiona", f"{ns}:{role}:mode", options=modes, format_func=MODES.get)
            cc = st.columns(2)
            max_h = num(cc[0], "Intervalo máximo entre escalas (d)", f"{role}:maxh",
                        g(DEF_MAXH[role], 18.0) if role in DEF_MAXH else reg0.get("ops.contour.max_headway_days"),
                        3.0, 60.0, 0.5, help="Requisito de servicio (lo fija el cliente). Ruta 3: hoy 18 días.")
            cv = num(cc[1], "Variabilidad de la carga por escala", f"{role}:cv", reg0.get(CV_ID.get(role, "ops.sptmf.r12.payload_cv")), 0.0, 1.0, 0.01,
                     help="Feeders: la de las rutas 1-2 (supuesto)" if line.source_hub else None)
            peak = 1 + z * cv
            pool, excluded = pool_for(line)
            if excluded:
                st.markdown('<div class="gls-note">No caben en los puertos de esta ruta: ' + "; ".join(excluded) + "</div>",
                            unsafe_allow_html=True)
            if mode == "actual":
                fleet_now = [v for v in specs if v.id in CURRENT[role]] if line.origin_option == "G0" else []
                hw = g(f"ops.sched.{d['base_id']}.headway_days")
                if not fleet_now:
                    st.markdown('<div class="gls-note">Esta solución cambia la terminal de origen: la flota actual no aplica. '
                                "Elige otro modo.</div>", unsafe_allow_html=True)
                    design = fo.evaluate(line, dem_y, specs[0], NAN, d["load_prod"], u, peak, max_h, d["unload_prod"])
                    vessel = specs[0]
                else:
                    cc = st.columns(2)
                    hw = num(cc[0], "Un zarpe cada (d)", f"{role}:hw", hw, 2.0, 60.0, 0.5, help="Calendario actual (itinerario SPTMF)")
                    caps = [v.capacity_t for v in fleet_now if not math.isnan(v.capacity_t)]
                    unknown = [v.label.split(" (")[0] for v in fleet_now if math.isnan(v.capacity_t)]
                    cc[1].markdown(f'<div class="gls-note" style="padding-top:28px">Buques: <b>{" · ".join(v.label.split(" (")[0] for v in fleet_now)}</b>'
                                   + (f"<br>Capacidad pendiente: {', '.join(unknown)}" if unknown else "") + "</div>", unsafe_allow_html=True)
                    v0 = fleet_now[0]
                    vessel = fo.VesselSpec(v0.id, " + ".join(v.label.split(" (")[0] for v in fleet_now), v0.type,
                                           min(caps) if caps and not unknown else NAN, v0.speed_kn)
                    design = fo.evaluate_fleet(line, dem_y, vessel, 365 / hw, float(len(fleet_now)), d["load_prod"], u, peak, max_h,
                                               d["unload_prod"])
            elif mode in ("espera", "buque"):
                opts = [v.id for v in pool] + ["__nuevo__"]
                dflt = opts.index(DEF_VESSEL[role]) if DEF_VESSEL.get(role) in opts else len(opts) - 1
                pick = lib.sticky(st.selectbox, "Buque tipo", f"{ns}:{role}:vessel", options=opts, index=dflt,
                                  format_func=lambda i: "Nuevo buque tipo…" if i == "__nuevo__" else
                                  next(f"{v.label} · " + (f"{lib.fmt(v.capacity_t)} t" if not math.isnan(v.capacity_t) else "capacidad pendiente")
                                       for v in pool if v.id == i))
                if pick == "__nuevo__":
                    cc = st.columns(2)
                    name = cc[0].text_input("Nombre", "RoRo 100 TEU", key=f"{ns}:{role}:nname")
                    vtype = cc[1].selectbox("Tipo", ["roro", "lolo", "multiproposito", "ruta3"], key=f"{ns}:{role}:ntype")
                    cc = st.columns(3)
                    teu = num(cc[0], "Capacidad (TEU)", f"{role}:nteu", NAN, 0.0, 3000.0, 10.0)
                    cap_t = num(cc[1], "o capacidad (t)", f"{role}:ncap", NAN, 0.0, 20000.0, 100.0)
                    spd = num(cc[2], "Velocidad (nudos)", f"{role}:nspd", NAN, 0.0, 25.0, 0.5)
                    cap = cap_t if not math.isnan(cap_t) else teu * t_teu
                    vessel = fo.VesselSpec("nuevo", name, vtype, cap, spd, teu)
                    if st.button("Guardar en el catálogo de buques tipo", disabled=math.isnan(cap) or math.isnan(spd), key=f"{ns}:{role}:save"):
                        lib.save_vessel({"id": name.lower().replace(" ", "_"), "label": name, "type": vtype,
                                         "capacity_teu": None if math.isnan(teu) else teu, "capacity_t": None if math.isnan(cap_t) else cap_t,
                                         "speed_kn": spd, "source": f"Usuario del dashboard ({date.today():%d/%m/%Y})", "status": "supuesto", "notes": ""})
                        st.rerun()
                else:
                    vessel = next(v for v in pool if v.id == pick)
                    if math.isnan(vessel.capacity_t):
                        cap = num(st, f"Capacidad por escala de {vessel.label.split(' (')[0]} (t) · dato pendiente", f"{role}:cap:{pick}",
                                  NAN, 0.0, 20000.0, 10.0)
                        vessel = fo.VesselSpec(vessel.id, vessel.label, vessel.type, cap, vessel.speed_kn, vessel.capacity_teu)
                if mode == "espera":
                    design = fo.solve_min_wait(line, dem_y, vessel, d["load_prod"], u, peak, max_h, d["unload_prod"], min_load_factor=umin)
                else:
                    design = fo.solve_for_vessel(line, dem_y, vessel, d["load_prod"], u, peak, max_h, d["unload_prod"])
            else:
                cc = st.columns(2)
                n_calls = num(cc[0], "Escalas al año", f"{role}:calls", float(math.ceil(365 / max_h - 1e-9)), 4.0, 400.0, 1.0,
                              help="Por defecto, las mínimas que cumplen el intervalo máximo")
                spd = num(cc[1], "Velocidad del buque (nudos)", f"{role}:spd", line.speed_kn, 0.0, 25.0, 0.5)
                # el menor buque candidato de su tipo que cubre la capacidad necesaria y cabe en sus puertos (si no hay, a medida)
                need, d2 = fo.solve_for_calls(line, dem_y, n_calls, [fo.VesselSpec(v.id, v.label, v.type, v.capacity_t, spd, v.capacity_teu)
                                                                      for v in pool], d["load_prod"], u, peak, max_h, d["unload_prod"])
                vessel = fo.VesselSpec("requerido", f"Buque de {lib.fmt(need)} t", line.vessel_type, need, spd, need / t_teu)
                design = d2 if d2 is not None else fo.evaluate(line, dem_y, vessel, n_calls, d["load_prod"], u, peak, max_h, d["unload_prod"])
                if d2 is not None:
                    v0 = next(v for v in pool if v.label == d2.vessel)
                    vessel = fo.VesselSpec(v0.id, v0.label, v0.type, v0.capacity_t, spd, v0.capacity_teu)
                st.markdown(f'<div class="gls-note">Capacidad necesaria por escala: {lib.fmt(need)} t (≈ {lib.fmt(need / t_teu)} TEU).</div>',
                            unsafe_allow_html=True)
            d.update(design=design, vessel=vessel, peak=peak, max_h=max_h, mode=mode,
                     ok=design.feasible_capacity and design.feasible_service and not math.isnan(design.fleet))
            if mode == "actual" and d["ok"] and math.isnan(design.capacity_t):
                st.markdown('<div class="gls-note">Sin capacidad conocida de todos los buques: no se comprueba si la carga cabe.</div>',
                            unsafe_allow_html=True)
            if not d["ok"]:
                miss = []
                if math.isnan(vessel.speed_kn):
                    miss.append("velocidad del buque")
                if math.isnan(d["load_prod"]):
                    miss.append("productividad de carga en el puerto de salida (sección 3)")
                prev_ = line.origin
                for st_ in line.patterns[0].stops:
                    if math.isnan(st_.nm_from_prev):
                        miss.append(f"distancia {lib.NODE_SHORT.get(prev_, prev_)} – {lib.NODE_SHORT.get(st_.node, st_.node)} (registro)")
                    if st_.islands and math.isnan(st_.prod_t_per_day):
                        miss.append(f"ritmo de descarga en {lib.NODE_SHORT.get(st_.node, st_.node)} (sección 3)")
                    prev_ = st_.node
                if math.isnan(line.patterns[0].nm_return):
                    miss.append(f"distancia {lib.NODE_SHORT.get(prev_, prev_)} – {lib.NODE_SHORT.get(line.origin, line.origin)} (registro)")
                why = ("falta la capacidad por escala del buque (dato pendiente: introdúcela arriba)" if math.isnan(design.capacity_t) and mode != "actual" else
                       "falta " + "; ".join(miss) if math.isnan(design.rotation_days) and miss else
                       "no se puede calcular la rotación" if math.isnan(design.rotation_days) else
                       {"capacidad": "la carga por escala no cabe en el buque", "servicio": "el intervalo entre escalas supera el máximo"}.get(
                           design.binding, design.binding) or "faltan datos")
                st.markdown(f'<div class="gls-note" style="color:{lib.RED}">No cumple: {why}.</div>', unsafe_allow_html=True)

    lib.label(f"Resultado en paralelo · demanda {year} P{q}")
    rows = {"Buque tipo": lambda x: x.vessel, "Capacidad por escala (t)": lambda x: x.capacity_t, "Carga media por escala (t)": lambda x: x.cargo_per_call_t,
            "Ocupación media": lambda x: x.load_factor_mean, "Escalas al año": lambda x: x.calls_year, "Un zarpe cada (d)": lambda x: x.headway_days,
            "Días en el puerto de salida (carga y descarga)": lambda x: x.load_days, "Navegación, ida y vuelta (d)": lambda x: x.sea_days,
            "Días en las islas (descarga y vacíos)": lambda x: x.stop_days, "Rotación (d)": lambda x: x.rotation_days,
            "Buques necesarios": lambda x: x.fleet, "Espera en el puerto de salida por viaje (d)": lambda x: x.wait_origin_days,
            "Días de buque parado al año": lambda x: x.idle_days_year, "Uso de la flota": lambda x: x.fleet_utilization}
    tab = pd.DataFrame({"Indicador": list(rows)} | {LINE_LABEL[r]: [f(d["design"]) for f in rows.values()] for r, d in L.items()})
    for r in L:
        tab[LINE_LABEL[r]] = [lib.fmt(v, 2) if k in ("Ocupación media", "Uso de la flota") else
                              (lib.fmt(v, 1) if isinstance(v, float) and k.endswith("(d)") or k.startswith("Días") else
                               (lib.fmt(v) if isinstance(v, (int, float)) else v)) for k, v in zip(tab["Indicador"], tab[LINE_LABEL[r]])]
    lib.grid(tab)
    lib.label(f"Buques necesarios según el año (demanda P{q}; con la flota actual, el hueco indica que deja de bastar)")
    fig = go.Figure()
    for role, d in L.items():
        if not d["ok"]:
            continue
        de, v_ = d["design"], d["vessel"]
        vv = fo.VesselSpec("v", de.vessel, d["line"].vessel_type, de.capacity_t, v_.speed_kn)
        yrs, fl = [], []
        for k_, y_ in enumerate(s["years"]):
            dy = dict(zip(islands, np.percentile(s["island"][:, k_, :], q, axis=0)))
            if d["mode"] == "actual":
                d_ = fo.evaluate_fleet(d["line"], dy, d["vessel"], de.calls_year, de.fleet, d["load_prod"], u, d["peak"], d["max_h"], d["unload_prod"])
                d_.fleet = de.fleet if (d_.feasible_capacity and d_.feasible_service) else NAN
            elif d["mode"] == "escalas":
                d_ = fo.evaluate(d["line"], dy, vv, de.calls_year, d["load_prod"], u, d["peak"], d["max_h"], d["unload_prod"])
            else:
                if d["mode"] == "espera":
                    d_ = fo.solve_min_wait(d["line"], dy, vv, d["load_prod"], u, d["peak"], d["max_h"], d["unload_prod"], min_load_factor=umin)
                else:
                    d_ = fo.solve_for_vessel(d["line"], dy, vv, d["load_prod"], u, d["peak"], d["max_h"], d["unload_prod"])
            yrs.append(y_)
            fl.append(d_.fleet)
        fig.add_trace(go.Scatter(x=yrs, y=fl, mode="lines", line=dict(shape="hv", color=lib.LINE_COLOR.get(role, lib.TEAL), width=2.5),
                                 name=LINE_LABEL[role], hovertemplate="%{x}: %{y} buques<extra>" + LINE_LABEL[role] + "</extra>"))
    lib.style_fig(fig, 260)
    fig.update_layout(yaxis_title="buques", margin=dict(l=60, r=30, t=20, b=40))
    fig.update_yaxes(dtick=1, rangemode="tozero")
    fig.add_vline(x=year, line=dict(color="#D6D0C6", dash="dot"))
    st.plotly_chart(fig, width="stretch")

# ============================================================== 3 · secuencia de carga (con la carga por escala de cada línea)
cat_y = s["cat"][iy] if np.ndim(s["cat"]) == 2 else s["cat"]
cat_share = dict(zip(s["cats"], np.asarray(cat_y) / np.nansum(cat_y)))
with seq_box:
    for role, d in L.items():
        de = d["design"]
        days_load = de.cargo_per_call_t / d["load_prod"] if d["load_prod"] == d["load_prod"] and d["load_prod"] else float("nan")
        st.markdown(f'<div style="font-weight:700;color:{lib.LINE_COLOR.get(role, lib.TEAL)};margin-top:10px">{LINE_LABEL[role]}</div>', unsafe_allow_html=True)
        if days_load == days_load:
            st.markdown(lib.loading_html(cat_share, days_load, de.cargo_per_call_t, d["load_prod"]), unsafe_allow_html=True)
        else:
            st.markdown('<div class="gls-note">Falta la productividad de carga de esta terminal: no se puede calcular el tiempo de carga.</div>',
                        unsafe_allow_html=True)
    recv_ov = {}
    if any(uses_rule(ln.origin) for ln in lines0):
        lib.label("Recepción por tipo de carga en la terminal nueva de PuertoGal")
        st.markdown('<div class="gls-note">La terminal recibe la carga de cada escala durante la ventana y el buque zarpa al cierre del '
                    "último día. Cada tipo de carga entra en sus días: la pesada primero (va al fondo del buque), después la media y "
                    "general y la refrigerada justo antes del zarpe. De aquí salen la espera de la carga en el patio, la carga que se "
                    "acumula en el patio y la superficie de patio.</div>", unsafe_allow_html=True)
        rc = st.columns(7)
        recv_ov[WINDOW_ID] = num(rc[0], "Días de recepción", "recv:w", g(WINDOW_ID), 1.0, 30.0, 1.0, format="%.0f")
        for k_, (grp, lab) in enumerate((("pesada", "Pesada"), ("media", "Media"), ("reefer", "Refrigerada"))):
            for m_, (end, word) in enumerate((("first_day", "desde el día"), ("last_day", "hasta el día"))):
                pid = f"ops.recv.{grp}.{end}"
                recv_ov[pid] = num(rc[1 + 2 * k_ + m_], f"{lab}: {word}", f"recv:{grp}:{end}", g(pid), 1.0, 30.0, 1.0, format="%.0f")
        lib.label("Consolidación de la carga suelta en contenedores")
        cc = st.columns(4)
        recv_ov["ops.consol.t_per_hour"] = num(cc[0], "Toneladas por hora y cuadrilla", "consol:th", g("ops.consol.t_per_hour"), 1.0, 500.0, 1.0)
        recv_ov["ops.consol.hours_per_day"] = num(cc[1], "Horas al día", "consol:h", g("ops.consol.hours_per_day"), 1.0, 24.0, 1.0)
        recv_ov["ops.consol.crews"] = num(cc[2], "Cuadrillas de hoy", "consol:n", g("ops.consol.crews"), 0.0, 50.0, 1.0)
        recv_ov["ops.consol.auto"] = 1.0 if lib.sticky(cc[3].toggle, "El modelo pone las cuadrillas que hacen falta", f"{ns}:consol:auto",
                                                       value=bool(g("ops.consol.auto", 1.0))) else 0.0
        rule_ = load_rule(lib.registry_with(reg0, {k_: v for k_, v in recv_ov.items() if v == v}))
        if rule_.ok:
            st.markdown(lib.loading_html(cat_share, rule=rule_), unsafe_allow_html=True)
            st.markdown('<div class="gls-note">' + " · ".join(
                f"{gr.label}: espera media en patio {lib.fmt(rule_.wait_days(gr), 1)} d" for gr in rule_.groups) +
                f" · media de la escala {lib.fmt(rule_.mean_wait(cat_share), 1)} d</div>", unsafe_allow_html=True)
        else:
            lib.bullet_list(list(rule_.pending.values()))

# ============================================================== 4 · simulación
sim_ov = {}
for role, d in L.items():
    if not d["ok"]:
        continue
    de, v_, b = d["design"], d["vessel"], d["base_id"]
    vt = role if d["line"].source_hub else d["line"].vessel_type        # cada feeder con su buque
    sim_ov.update(d["ops_ov"])
    sim_ov.update(recv_ov)
    sim_ov.update({f"ops.sched.{b}.headway_days": de.headway_days, f"ops.sched.{b}.fleet": de.fleet, f"ops.load.{b}.days": de.load_days,
                   f"ops.loadprod.{b}.t_per_day": d["load_prod"],
                   f"net.vessel.{vt}.capacity_t": de.capacity_t, f"net.vessel.{vt}.payload_t": de.cargo_per_call_t,
                   f"net.vessel.{vt}.speed_kn": v_.speed_kn})
sim_ov = {k: float(v) for k, v in {**sol["tests"], **sim_ov}.items() if not (isinstance(v, float) and math.isnan(v))}
st.session_state["flota"] = {"key": key_cfg, "sc": sc, "year": year, "q": q, "overrides": sim_ov,
                             "lines": [r for r, d in L.items() if d["ok"]],
                             "designs": {LINE_LABEL[r]: {"modo": MODES[d["mode"]], **d["design"].as_dict()} for r, d in L.items()}}
import gestion  # noqa: E402

with exp1:
    gestion.save_box("b3")

with exp3:
    if not any(d["ok"] for d in L.values()):
        st.markdown('<div class="gls-note">Define en la sección 2 una flota que cumpla para simular.</div>', unsafe_allow_html=True)
        r = None
    else:
        n_s = lib.sticky(st.select_slider, "Simulaciones de demanda", "b3:nsim", options=[50, 100, 250, 500], value=100)
        r = lib.ops_sim(sc, key_cfg, sol["family"], year, n_s, tuple(sorted(sim_ov.items())))
        if r["calibration"].empty:
            lib.bullet_list(r["notes"][:3])
        else:
            cal = r["calibration"].groupby("line").mean(numeric_only=True)
            rows = [{"Línea": LINE_LABEL.get(ln, ln), "Zarpes al año": x["departures"], "Un zarpe cada (d)": x["headway"],
                     "Ciclo del buque con espera (d)": x["rotation"], "Espera en Guayaquil (d)": x["wait_origin"],
                     "Carga que se queda en tierra por zarpe (t)": x["backlog_t"]} for ln, x in cal.iterrows()]
            lib.grid(lib.table(pd.DataFrame(rows), {"Zarpes al año": 0, "Un zarpe cada (d)": 1, "Ciclo del buque con espera (d)": 1,
                                                    "Espera en Guayaquil (d)": 1, "Carga que se queda en tierra por zarpe (t)": 0}))
            jj = [i for i, x in enumerate(r["islands"]) if np.isfinite(r["e2e"][:, i]).any()]
            lib.grid(lib.table(pd.DataFrame([{"Isla": lib.ISLAND_LABEL[r["islands"][j]], "Días medios de la carga hasta el patio": np.nanmean(r["e2e"][:, j]),
                                              "Días máximos": np.nanmean(r["e2e_max"][:, j]), "Escalas al mes": np.nanmean(r["freq"][:, j]),
                                              "Ocupación del fondeo o muelle": np.nanmean(r["occ"][:, j])} for j in jj]),
                               {"Días medios de la carga hasta el patio": 1, "Días máximos": 1, "Escalas al mes": 2, "Ocupación del fondeo o muelle": 2}))
            ct = lib.consolidation_table(r.get("consolidation"), LINE_LABEL.get)
            if not ct.empty:
                lib.grid(lib.table(ct.dropna(axis=1, how="all"), {"Carga que llega (t/día)": 0, "Carga por escala (t)": 0, "Ritmo necesario (t/día)": 0,
                                                                  "Cuadrillas": 1, "Capacidad (t/día)": 0, "Retraso del zarpe (d)": 1}))
            rt = lib.reception_table(r.get("reception"), LINE_LABEL.get)
            if not rt.empty:
                lib.grid(lib.table(rt, {"Espera media en patio (d)": 1, "t por escala": 0, "t en patio en la punta": 0}))
            st.markdown(f'<div class="gls-note">Carga dentro del plazo ({lib.fmt(r["contour"])} d): {np.nanmean(r["comp"]):.0%}. '
                        f'Intervalos entre llegadas por encima de la autonomía de perecederos ({lib.fmt(r["autonomy"])} d): {np.nanmean(r["pgap"]):.0%}. '
                        'Días de la carga: desde que se entrega en Guayaquil hasta que llega al patio de destino.</div>'.replace(".0%", "%"),
                        unsafe_allow_html=True)
            t_g, t_m = st.tabs(["Flota en el tiempo", "Recorrido de un contenedor (mapa)"])
            with t_g:
                tr = r["trace"]
                win = st.slider("Ventana (días del año simulado)", 0, 365, (0, 120))
                t_ = tr[(tr["end"] >= win[0]) & (tr["start"] <= win[1])].copy()
                t_["start"] = t_["start"].clip(lower=win[0])
                t_["end"] = t_["end"].clip(upper=win[1])
                t_["buque"] = t_["line"].map(LINE_LABEL) + " · buque " + (t_["vessel"] + 1).astype(str)
                stage_col = {"Espera en Guayaquil": "#D6D0C6", "Carga en Guayaquil": lib.NAVY, "Navegación y retorno": "#A9C6CC",
                             "Espera en el hub": "#D6D0C6", "Carga en el hub": lib.TEAL,
                             "Escala de retorno (vacíos)": "#E2C9A6"}
                fig = go.Figure()
                order = sorted(t_["buque"].unique(), reverse=True)
                for stage in ["Navegación y retorno", "Espera en Guayaquil", "Carga en Guayaquil", "Espera en el hub", "Carga en el hub",
                              "Escala de retorno (vacíos)"] + sorted(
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
                fig.update_xaxes(showgrid=True, gridcolor="#F1EDE6", range=list(win))
                st.plotly_chart(fig, width="stretch")
                st.markdown('<div class="gls-note">Una simulación. La barra azul claro es el viaje completo; encima, las escalas. '
                            'Gris: espera en Guayaquil hasta el embarque; azul marino: carga.</div>', unsafe_allow_html=True)
            with t_m:
                ok_roles = [ro for ro in L if L[ro]["ok"] and not L[ro]["line"].source_hub]
                ro = st.radio("Línea", ok_roles, horizontal=True, format_func=LINE_LABEL.get, key="b3:jline")
                d = L[ro]
                de = d["design"]
                cargo_call = {i: dem_y.get(i, 0) / de.calls_year for s_ in d["line"].patterns[0].stops for i in s_.islands}
                routes, feeders = {}, {}
                for k, path in plan.routes.items():
                    isl_k = k.split("|")[0]
                    if k.startswith("retorno") or ("|" in k and not k.endswith("|multiescala")):
                        continue
                    routes[isl_k] = [tb.ends(l, plan.origin, plan.origin_r3) for l in path
                                     if tb.link(l)["mode"] not in ("maritimo_principal", "maritimo_ruta3")]
                for fr, fd in L.items():
                    if fd["line"].source_hub and fd["ok"]:
                        fde = fd["design"]
                        for st_f in fd["line"].patterns[0].stops:
                            for isl_f in st_f.islands:
                                t_f = dem_y.get(isl_f, 0) / fde.calls_year
                                feeders[isl_f] = {"wait": fde.headway_days / 2, "speed": fd["vessel"].speed_kn,
                                                  "load": fde.cargo_per_call_t / fd["load_prod"] if fd["load_prod"] else 0.0,
                                                  "dis": t_f / st_f.prod_t_per_day if st_f.prod_t_per_day else 0.0}
                actors, T = lib.journey_timeline(d["line"], cargo_call, d["prods"], de.load_days, d["vessel"].speed_kn, reg0,
                                                 routes=routes, feeders=feeders)
                view = st.radio("Vista", ["ruta", "guayaquil", "san_cristobal", "santa_cruz", "isabela", "floreana"], horizontal=True,
                                format_func=lambda v_: {"ruta": "Ruta completa", "guayaquil": "Guayaquil", "san_cristobal": "San Cristóbal",
                                                        "santa_cruz": "Santa Cruz", "isabela": "Isabela", "floreana": "Floreana"}[v_])
                st.plotly_chart(lib.journey_figure(actors, T, view), width="stretch")
                st.markdown('<div class="gls-note">Un viaje tipo con la flota y los valores operativos definidos: el contenedor sale de PuertoGal, '
                            'se embarca en Guayaquil, llega en el buque, pasa a la gabarra, va en camión al centro de desconsolidación y vuelve '
                            'vacío al buque (logística inversa).</div>', unsafe_allow_html=True)

# ============================================================== 5 · transbordo
with exp4:
    rows, tot_h, tot_trips, tot_cont, tot_vd, tot_used = [], 0.0, 0.0, 0.0, 0.0, 0.0
    for role, d in L.items():
        if not d["ok"]:
            continue
        de = d["design"]
        tot_used += de.vessel_days_used
        for s_ in d["line"].patterns[0].stops:
            if s_.node not in d["rates"]:
                continue
            rr = d["rates"][s_.node]
            t_call = sum(dem_y.get(i, 0) for i in s_.islands) / de.calls_year
            cont = t_call / t_cont
            trips = cont / rr["containers_per_trip"]
            hours_call = trips * rr["cycle_min"] / 60
            dis = t_call / s_.prod_t_per_day
            stay = dis + s_.dwell_days + s_.return_call_days
            rows.append({"Línea": LINE_LABEL[role], "Isla": lib.ISLAND_LABEL.get(s_.islands[0]), "Contenedores por escala": cont,
                         "Viajes de gabarra por escala": trips, "Horas de gabarra por escala": hours_call,
                         "Horas de gabarra al año": hours_call * de.calls_year, "Días de descarga por escala": dis,
                         "Días de buque fondeado al año": stay * de.calls_year})
            tot_h += hours_call * de.calls_year
            tot_trips += trips * de.calls_year
            tot_cont += cont * de.calls_year
            tot_vd += stay * de.calls_year
    if not rows:
        st.markdown('<div class="gls-note">Esta solución no descarga en fondeo con gabarras de las que haya datos.</div>', unsafe_allow_html=True)
    else:
        m = st.columns(4)
        m[0].metric("Horas de operación de gabarras al año", lib.fmt(tot_h), f"{lib.fmt(tot_trips)} viajes", delta_color="off", delta_arrow="off")
        m[1].metric("Días de buque fondeado al año", lib.fmt(tot_vd), f"{tot_vd / tot_used:.0%} del tiempo de la flota".replace(".", ",") if tot_used else "—",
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
    lib.grid(pd.DataFrame([{"Línea": LINE_LABEL.get(ln.role, ln.role), "Buque": ln.vessel_type, "Sale de": lib.node_name(ln.origin),
                            "Escalas": " · ".join(" → ".join(lib.NODE_SHORT.get(st_.node, st_.node) for st_ in p_.stops) for p_ in ln.patterns)}
                           for ln in lines0]))
    if r is not None and r["notes"]:
        lib.label("Notas de la simulación")
        lib.bullet_list(r["notes"])
    pend = {k: v for ln in lines0 for k, v in ln.pending.items()}
    if pend:
        lib.label("Datos que faltan en el registro para estas líneas")
        lib.grid(pd.DataFrame([{"Dato": lib.pending_label(k, v), "Id del registro": k} for k, v in pend.items()]))
