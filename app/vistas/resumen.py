"""Resumen · visor del sistema: un año de operación animado de la solución definida en B2 y B3 (y, si se quiere, de otra)."""
import lib
import numpy as np
import streamlit as st

from gls.config.scenario import load_scenario

lib.header("Simulador", "Un año de operación de la solución definida, de PuertoGal a los patios de cada isla")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
advanced = st.session_state.get("modo") == "Avanzado"

sol = lib.solution()
lib.solution_banner(sol)
key_cfg = tuple(sorted(sol["cfg"].items()))
flota = st.session_state.get("flota")
fleet_ok = bool(flota) and flota["key"] == key_cfg
st.markdown('<div class="gls-note">' + (
    (f"Flota y valores operativos definidos en B3 (año {flota['year']}: "
     + (", ".join(lib.LINE_NAME.get(x, x) for x in flota["lines"]) or "ninguna línea completa todavía") + ")."
     if fleet_ok else
     "Aún no has definido la flota en B3 para esta solución: se usan los valores del registro (calendario actual)."))
    + " Para cambiar la solución, vuelve a B2; para la flota, a B3.</div>", unsafe_allow_html=True)

c = st.columns([3, 2, 1])
cmp_opts = ["—"] + list(tb.menu_ids)
sol_b = lib.sticky(c[0].selectbox, "Comparar con", "vis:cmp", options=cmp_opts,
                   format_func=lambda x: "Sin comparación" if x == "—" else tb.preset_label(x))
scs = lib.scenarios()
sc = lib.sticky(c[1].selectbox, "Escenario de demanda", "vis:sc", options=scs,
                index=scs.index(flota["sc"] if fleet_ok else sol["sc"]) if (flota["sc"] if fleet_ok else sol["sc"]) in scs else 0,
                format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
reg0 = load_scenario(sc).resolved_registry()
year = int(lib.sticky(c[2].number_input, "Año", "vis:year", min_value=2025, max_value=2061,
                      value=int(flota["year"]) if fleet_ok else int(reg0.get("ops.sim.eval_year")), step=1))

runs = [("Solución definida", sol["cfg"], sol["family"], {**sol["tests"], **(flota["overrides"] if fleet_ok else {})}, sol["name"])]
if sol_b != "—":
    runs.append((sol_b, tb.preset(sol_b), alts.loc[sol_b, "family"], {}, tb.preset_label(sol_b)))

panels, problems = [], []
for tag, cfg, family, extra0, title in runs:
    kc = tuple(sorted(cfg.items()))
    run = lib.viewer_run(sc, kc, family, year, tuple(sorted(extra0.items())))
    extra = dict(extra0)
    if run["pending"] and advanced:
        with st.expander(f"{title}: datos de diseño que faltan para animar ({len(run['pending'])})", expanded=not run["trace"]):
            st.markdown('<div class="gls-note">Lo normal es definirlos en B3 (flota y valores operativos); aquí puedes probar valores sueltos.</div>',
                        unsafe_allow_html=True)
            cols = st.columns(3)
            for k_, (pid, why) in enumerate(sorted(run["pending"].items())):
                v_ = cols[k_ % 3].number_input(lib.pending_label(pid, why), min_value=0.0, value=None, step=10.0, key=f"vis:{tag}:{pid}", help=pid)
                if v_:
                    extra[pid] = v_
        if extra != extra0:
            run = lib.viewer_run(sc, kc, family, year, tuple(sorted(extra.items())))
    plan = run["plan"]
    if plan.status == "inviable":
        problems.append(f"{title}: combinación no viable.")
        continue
    if not run["trace"]:
        simpy = [n for n in run["notes"] if "SimPy" in n]
        problems.append(f"{title}: " + ((simpy[0] if simpy else "faltan datos de diseño para simularla (define la flota en B3).") if advanced
                                        else "la animación de esta combinación se muestra en la siguiente versión del modelo."))
    animated = {x["line"] for x in run["trace"]}
    fleets = ", ".join(f"{lib.LINE_NAME.get(l['role'], l['role'])}: {lib.fmt(l['fleet'])} buques cada {lib.fmt(l['headway_days'], 1)} d"
                       if l["role"] in animated else f"{lib.LINE_NAME.get(l['role'], l['role'])}: sin animar" + (" (faltan datos de diseño)" if advanced else "")
                       for l in run["lines"])
    sub = (f"{lib.STATUS_LABEL[plan.status]}" + (f" · {fleets}" if fleets else "")
           + (" · islas servidas por feeder sin animar (B3 aún no simula feeders)" if any("Feeders" in n for n in run["notes"]) else ""))
    panels.append(lib.viewer_panel(run, title, sub))

for p_ in problems:
    st.markdown(f'<div class="gls-note" style="color:{lib.RED}">{p_}</div>', unsafe_allow_html=True)
if panels:
    st.iframe(lib.viewer_html(panels, year, float(reg0.get("ops.res.autonomy.perishable")), float(reg0.get("net.unit.t_per_container"))),
              height=(1240 if len(panels) == 1 else 1160))
