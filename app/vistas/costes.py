import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
import pandas as pd
import streamlit as st

import lib
from gls.config.paths import PROJECT_ROOT
from gls.config.sources.cost_structure import load as load_structure
from gls.costs.structure import active_items

lib.header("B4 · Costes", "CapEx y OpEx de la solución definida en B2, con la flota de B3. Lo que falta queda pendiente, nunca a cero.")
sol = lib.solution()
lib.solution_banner(sol)
key_cfg = tuple(sorted(sol["cfg"].items()))
fl = st.session_state.get("flota")
fleet_ok = bool(fl) and fl.get("key") == key_cfg
ov = tuple(sorted((fl["overrides"] if fleet_ok else sol.get("tests", {})).items()))
year = int(fl["year"]) if fleet_ok else int(lib.load_scenario(sol["sc"]).resolved_registry().get("ops.sim.eval_year"))
st.markdown('<div class="gls-note">' + ("Flota y calendario fijados en B3 o en «Configurar escenario»." if fleet_ok else
            "Sin flota fijada para esta solución: B3 usa el calendario del registro.") + "</div>", unsafe_allow_html=True)

with lib.section(1, "Estructura de costes que aplica a esta solución", expanded=True):
    cx, ox, notes = active_items(lib.tables(), sol["cfg"])
    sites = load_structure()["sites"].set_index("site")
    if len(cx):
        t = cx.assign(Emplazamiento=[sites.loc[s, "label"] if s in sites.index else "Sistema" for s in cx["site"]])
        piv = t.pivot_table(index=["categoria", "grupo"], columns="Emplazamiento", values="id", aggfunc="count", fill_value=0)
        st.markdown("**CapEx: partidas activas por emplazamiento**")
        lib.grid(piv.reset_index().rename(columns={"categoria": "Categoría", "grupo": "Grupo"}))
    else:
        st.markdown("Esta solución no tiene inversión: solo OpEx.")
    st.markdown(f"**OpEx:** {len(ox)} líneas en los tramos continente, marítimo e islas, más los overheads de cada sociedad "
                "y el margen del armador.")
    for n_ in notes:
        st.markdown(f"- {n_}")

cf = lib.cost_run(sol["sc"], key_cfg, sol["family"], year, 50, ov)
L = cf.lines
with lib.section(2, "Cobertura de datos"):
    if cf.stub:
        st.warning(" · ".join(cf.notes))
    else:
        n_ok, n_p = int((L["status"] == "ok").sum()), int((L["status"] == "pendiente").sum())
        st.markdown(lib.cards([lib.card("Líneas de coste", lib.fmt(len(L))), lib.card("Con coste", lib.fmt(n_ok)),
                               lib.card("Pendientes", lib.fmt(n_p))]), unsafe_allow_html=True)
        pend = pd.DataFrame([{"Dato que falta": k, "Para qué": v} for k, v in sorted(cf.pending.items())])
        lib.grid(pend, height=320)
        c = st.columns(2)
        for col, (f, lab) in zip(c, (("b4_costes_unitarios.xlsx", "Descargar la petición de costes unitarios"),
                                       ("b4_estructura_costes.xlsx", "Descargar la estructura de costes"))):
            p = PROJECT_ROOT / "docs" / f
            if p.exists():
                col.download_button(lab, p.read_bytes(), file_name=f)

with lib.section(3, "CapEx y OpEx (media de las simulaciones)"):
    if cf.stub or not len(L):
        st.markdown("Sin cálculo.")
    else:
        yrs = cf.years
        yy = st.select_slider("Año de OpEx", yrs[1:], value=yrs[min(5, len(yrs) - 1)], key="b4:year")
        rows = []
        for i, r in L.iterrows():
            v = cf.values[:, :, i]
            rows.append({"Tipo": "CapEx" if r["kind"] == "capex" else "OpEx", "Tramo": r["tramo"], "Partida": r["partida"],
                         "Línea": r["label"], "Emplazamiento": r["site"], "Actor": r["actor"], "Naturaleza": r["naturaleza"],
                         "Estado": r["status"],
                         "Importe (USD)": float(np.mean(v[:, cf.years.index(yy)])) if r["kind"] == "opex" else
                         float(np.mean(np.sum(v, axis=1))) if not np.isnan(v).all() else np.nan})
        df = pd.DataFrame(rows)
        st.markdown(f"**OpEx {yy} por tramo y partida** ({lib.usd_real()}; una celda vacía significa que falta algún dato)")
        op = df[df["Tipo"] == "OpEx"].pivot_table(index="Partida", columns="Tramo", values="Importe (USD)", aggfunc=lambda s: s.sum(min_count=len(s)))
        lib.grid(lib.table(op.reset_index(), {c: 0 for c in op.columns}))
        st.markdown("**CapEx del horizonte (inicial + reposición) por categoría y tramo**")
        cp = df[df["Tipo"] == "CapEx"]
        if len(cp):
            cpv = cp.pivot_table(index="Partida", columns="Tramo", values="Importe (USD)", aggfunc=lambda s: s.sum(min_count=len(s)))
            lib.grid(lib.table(cpv.reset_index(), {c: 0 for c in cpv.columns}))
        with st.expander("Todas las líneas"):
            lib.grid(lib.table(df, {"Importe (USD)": 0}), height=420)

with lib.section(4, "Calendario de inversión (parte con dato, media de las simulaciones)"):
    if cf.stub or not len(L):
        st.markdown("Sin cálculo.")
    else:
        import plotly.graph_objects as go
        capm = ((L["kind"] == "capex") & (L["status"] == "ok")).to_numpy()
        init = (L["replacement"] == "").to_numpy()
        ys = cf.years
        a = np.nanmean(np.sum(np.nan_to_num(cf.values[:, :, capm & init]), axis=2), axis=0) / 1e6
        b = np.nanmean(np.sum(np.nan_to_num(cf.values[:, :, capm & ~init]), axis=2), axis=0) / 1e6
        fig = go.Figure([go.Bar(x=ys, y=a, name="Inversión inicial", marker_color=lib.NAVY),
                         go.Bar(x=ys, y=b, name="Reposición", marker_color="#D9B65E")])
        fig.update_layout(barmode="stack", height=320, margin=dict(l=10, r=10, t=10, b=10), yaxis_title=f"M {lib.usd_real()}",
                          legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, width="stretch")
        st.markdown('<div class="gls-note">' + " ".join(n for n in cf.notes if n.startswith(("CapEx inicial repartido", "Obra de"))) +
                    " Solo se dibujan las líneas con coste unitario y cantidad.</div>", unsafe_allow_html=True)

with lib.section(5, "Resumen de los seis escenarios predeterminados"):
    import gestion
    tb_ = lib.tables()
    y_sum = st.select_slider("Año de OpEx", cf.years[1:] if cf.years else [2030], value=2030 if 2030 in cf.years else None, key="b4:ysum")
    rows = []
    for a_ in tb_.menu_ids:
        c_ = lib.cost_run(sol["sc"], tuple(sorted(tb_.preset(a_).items())), tb_.preset_family(a_), year, 50, ())
        k_ = gestion.cost_summary(c_, y_sum)
        rows.append({"Escenario": tb_.preset_label(a_), "Líneas con dato": f'{k_["n_ok"]} de {k_["n"]}',
                     "CapEx inicial (M USD)": k_["capex"] / 1e6, "CapEx con dato (M USD)": k_["capex_known"] / 1e6,
                     f"OpEx {y_sum} (M USD)": k_["opex"] / 1e6, f"OpEx {y_sum} con dato (M USD)": k_["opex_known"] / 1e6})
    lib.grid(lib.table(pd.DataFrame(rows), {"CapEx inicial (M USD)": 1, "CapEx con dato (M USD)": 1,
                                            f"OpEx {y_sum} (M USD)": 2, f"OpEx {y_sum} con dato (M USD)": 2}))
    st.markdown('<div class="gls-note">Lente de sistema (sin transferencias entre actores). Las columnas «con dato» suman solo las '
                "líneas completas: sirven para ver el avance, no para comparar escenarios. El total aparece cuando no falta nada.</div>",
                unsafe_allow_html=True)
