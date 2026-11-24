"""Resumen · visor del sistema: un año de operación animado de una o dos soluciones logísticas."""
import lib
import numpy as np
import streamlit as st

from gls.config.scenario import load_scenario

lib.header("Resumen · visor del sistema", "Un año de operación simulado, de PuertoGal a los patios de cada isla")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")

st.markdown("Elige una solución logística (y, si quieres, otra para compararla) y reprodúcela: los buques salen de Guayaquil "
            "según el calendario simulado, navegan por las derrotas del KML, descargan en fondeo o en muelle, las gabarras y los "
            "camiones trabajan durante la descarga y cada isla muestra los días que lleva sin recibir carga frente a su autonomía.")

c = st.columns([3, 3, 2, 1])
sol_a = c[0].selectbox("Solución", tb.preset_ids, format_func=lambda x: f"{x} · {alts.loc[x, 'label']}")
cmp_opts = ["—"] + [x for x in tb.preset_ids if x != sol_a]
sol_b = c[1].selectbox("Comparar con", cmp_opts, format_func=lambda x: "Sin comparación" if x == "—" else f"{x} · {alts.loc[x, 'label']}")
sc = c[2].selectbox("Escenario de demanda", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x))
reg0 = load_scenario(sc).resolved_registry()
year = int(c[3].number_input("Año", 2025, 2061, int(reg0.get("ops.sim.eval_year")), 1))

panels, problems = [], []
for sol in [sol_a] + ([sol_b] if sol_b != "—" else []):
    cfg = tb.preset(sol)
    family = alts.loc[sol, "family"]
    key_cfg = tuple(sorted(cfg.items()))
    run = lib.viewer_run(sc, key_cfg, family, year)
    extra = {}
    if run["pending"]:
        with st.expander(f"{sol}: datos de diseño que faltan para animar ({len(run['pending'])}) · rellénalos",
                         expanded=not run["trace"]):
            cols = st.columns(3)
            for k_, (pid, why) in enumerate(sorted(run["pending"].items())):
                v_ = cols[k_ % 3].number_input(lib.pending_label(pid, why), min_value=0.0, value=None, step=10.0, key=f"vis:{sol}:{pid}", help=pid)
                if v_:
                    extra[pid] = v_
        if extra:
            run = lib.viewer_run(sc, key_cfg, family, year, tuple(sorted(extra.items())))
    plan = run["plan"]
    if plan.status == "inviable":
        problems.append(f"{sol}: combinación no viable.")
        continue
    if not run["trace"]:
        simpy = [n for n in run["notes"] if "SimPy" in n]
        problems.append(f"{sol}: " + (simpy[0] if simpy else "faltan datos de diseño para simularla (arriba)."))
    animated = {x["line"] for x in run["trace"]}
    fleets = ", ".join(f"{lib.LINE_NAME.get(l['role'], l['role'])}: {lib.fmt(l['fleet'])} buques cada {lib.fmt(l['headway_days'], 1)} d"
                       if l["role"] in animated else f"{lib.LINE_NAME.get(l['role'], l['role'])}: sin animar (faltan datos de diseño)"
                       for l in run["lines"])
    sub = (f"{lib.STATUS_LABEL[plan.status]}" + (f" · {fleets}" if fleets else "")
           + (" · islas servidas por feeder sin animar (B3 aún no simula feeders)" if any("Feeders" in n for n in run["notes"]) else ""))
    panels.append(lib.viewer_panel(run, f"{sol} · {alts.loc[sol, 'label']}", sub))

for p_ in problems:
    st.markdown(f'<div class="gls-note" style="color:{lib.RED}">{p_}</div>', unsafe_allow_html=True)
if panels:
    autonomy = float(reg0.get("ops.res.autonomy.perishable"))
    tpc = float(reg0.get("net.unit.t_per_container"))
    st.iframe(lib.viewer_html(panels, year, autonomy, tpc), height=(1010 if len(panels) == 1 else 930))
